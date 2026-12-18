"""Validate uploaded v1 metadata and retain the original info byte span."""
import hashlib,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from torrent_dataset import Dataset
MAX_TORRENT_BYTES=8*1024*1024

def strict_bencode(data):
    def item(pos,depth=0):
        if depth>64 or pos>=len(data):raise ValueError('无效的种子编码层级')
        token=data[pos:pos+1]
        if token==b'i':
            end=data.find(b'e',pos+1);raw=data[pos+1:end]
            if end<0 or not re.fullmatch(rb'(0|-?[1-9][0-9]*)',raw):raise ValueError('无效的整数编码')
            return int(raw),end+1
        if token in (b'l',b'd'):
            pos+=1;out={} if token==b'd' else [];previous=None
            while pos<len(data) and data[pos:pos+1]!=b'e':
                value,pos=item(pos,depth+1)
                if isinstance(out,dict):
                    if not isinstance(value,bytes) or (previous is not None and value<=previous):
                        raise ValueError('字典键必须唯一且按字节排序')
                    previous=value;child,pos=item(pos,depth+1);out[value]=child
                else:out.append(value)
            if pos>=len(data):raise ValueError('种子编码未闭合')
            return out,pos+1
        colon=data.find(b':',pos)
        if colon<0 or not re.fullmatch(rb'(0|[1-9][0-9]*)',data[pos:colon]):raise ValueError('无效的字节串长度')
        count=int(data[pos:colon]);end=colon+1+count
        if end>len(data):raise ValueError('种子字节串被截断')
        return data[colon+1:end],end
    result,end=item(0)
    if end!=len(data) or not isinstance(result,dict):raise ValueError('种子必须是完整字典')
    info=result.get(b'info')
    if not isinstance(info,dict):raise ValueError('缺少 info 字典')
    if (b'length' in info)==(b'files' in info):raise ValueError('必须且只能包含 length 或 files')
    return result

def inspect_torrent(path):
    path=Path(path);raw=path.read_bytes()
    if not 0<len(raw)<=MAX_TORRENT_BYTES:raise ValueError('种子大小须在 1 字节至 8 MiB 之间')
    record=strict_bencode(raw)
    try:dataset=Dataset(path)
    except (KeyError,TypeError,UnicodeError,ValueError) as error:raise ValueError('无效或不支持的 v1 种子：'+str(error)) from None
    if not dataset.rows or len(dataset.rows)>100000:raise ValueError('文件数量不在支持范围')
    names=[r['path'] for r in dataset.rows]
    if len(set(names))!=len(names):raise ValueError('种子文件路径重复')
    trackers=[]
    if isinstance(record.get(b'announce'),bytes):trackers.append(record[b'announce'].decode('utf-8','replace'))
    for tier in record.get(b'announce-list',[]):
        if isinstance(tier,list):
            for url in tier:
                if isinstance(url,bytes):trackers.append(url.decode('utf-8','replace'))
    files=[];offset=0
    for index,row in enumerate(dataset.rows):
        files.append({'index':index,'path':row['path'],'bytes':row['bytes'],'offset':offset})
        offset+=row['bytes']
    return {'id':hashlib.sha256(raw).hexdigest()[:24],'name':dataset.name,
            'info_hash':dataset.info_hash.hex(),'total_bytes':dataset.total,'file_count':len(files),
            'piece_bytes':dataset.piece_bytes,'piece_count':dataset.piece_count,'files':files,
            'trackers':list(dict.fromkeys(trackers)),
            'native_http_tracker_supported':any(url.startswith('http://') for url in trackers),
            'format':'BitTorrent v1','raw_info_preserved':True}
