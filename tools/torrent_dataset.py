"""Read BitTorrent v1 datasets without changing the original info bytes."""
import hashlib
from pathlib import Path

def decode(data, start=0, spans=None, depth=0):
    if depth > 64 or start >= len(data): raise ValueError('Invalid bencode nesting')
    token = data[start]
    if token == ord('i'):
        end = data.index(b'e', start + 1)
        return int(data[start + 1:end]), end + 1
    if token in b'ld':
        pos = start + 1
        value = {} if token == ord('d') else []
        while pos < len(data) and data[pos] != ord('e'):
            if isinstance(value, dict):
                key, pos = decode(data, pos, depth=depth + 1)
                if not isinstance(key, bytes) or key in value: raise ValueError('Invalid dictionary key')
                before = pos
                item, pos = decode(data, pos, depth=depth + 1)
                value[key] = item
                if spans is not None: spans[key] = (before, pos)
            else:
                item, pos = decode(data, pos, depth=depth + 1)
                value.append(item)
        if pos >= len(data): raise ValueError('Unterminated container')
        return value, pos + 1
    colon = data.index(b':', start)
    count = int(data[start:colon])
    end = colon + 1 + count
    if count < 0 or end > len(data): raise ValueError('Invalid string length')
    return data[colon + 1:end], end

def encode(value):
    if isinstance(value, int): return f'i{value}e'.encode()
    if isinstance(value, bytes): return str(len(value)).encode() + b':' + value
    if isinstance(value, list): return b'l' + b''.join(map(encode, value)) + b'e'
    return b'd' + b''.join(encode(key) + encode(value[key]) for key in sorted(value)) + b'e'

def safe_component(value):
    result = value.decode('utf-8')
    if result in ('', '.', '..') or any(c in result for c in '/\\:\0'):
        raise ValueError('Unsafe torrent path component')
    return result

class Dataset:
    def __init__(self, torrent):
        self.torrent = Path(torrent).resolve()
        self.raw = self.torrent.read_bytes()
        spans = {}
        self.record, end = decode(self.raw, spans=spans)
        if end != len(self.raw): raise ValueError('Trailing torrent bytes')
        self.info = self.record[b'info']
        self.raw_info = self.raw[slice(*spans[b'info'])]
        self.info_hash = hashlib.sha1(self.raw_info).digest()
        self.name = safe_component(self.info[b'name'])
        self.rows = []
        for entry in self.info.get(b'files', [{b'path': [self.info[b'name']], b'length': self.info.get(b'length')}]):
            parts = [safe_component(p) for p in entry[b'path']]
            length = entry[b'length']
            if type(length) is not int or length < 0: raise ValueError('Invalid file length')
            self.rows.append(dict(parts=parts, bytes=length, path='/'.join(parts)))
        self.total = sum(row['bytes'] for row in self.rows)
        self.piece_bytes = self.info[b'piece length']
        self.hashes = self.info[b'pieces']
        self.piece_count = len(self.hashes) // 20
        if self.piece_bytes <= 0 or len(self.hashes) % 20 or self.piece_count != (self.total + self.piece_bytes - 1) // self.piece_bytes:
            raise ValueError('Invalid piece table')

    def file_path(self, parent, row):
        parent = Path(parent).resolve()
        root = parent / self.name if b'files' in self.info else parent
        target = root.joinpath(*row['parts']).resolve()
        if not target.is_relative_to(root.resolve()): raise ValueError('Path escapes dataset')
        return target

    def verify(self, parent):
        content = bytearray()
        files = []
        for row in self.rows:
            path = self.file_path(parent, row)
            data = path.read_bytes()
            if len(data) != row['bytes']: raise ValueError(f'Wrong length: {row["path"]}')
            content.extend(data)
            files.append(dict(path=row['path'], bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
        for index, start in enumerate(range(0, len(content), self.piece_bytes)):
            actual = hashlib.sha1(content[start:start + self.piece_bytes]).digest()
            if actual != self.hashes[index * 20:index * 20 + 20]: raise ValueError(f'Piece SHA-1 mismatch: {index}')
        return bytes(content), files

    def local_torrent(self, announce):
        # The info dictionary is copied byte-for-byte, retaining the public hash.
        return b'd8:announce' + encode(announce.encode()) + b'4:info' + self.raw_info + b'e'
