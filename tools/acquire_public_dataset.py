"""Acquire every file in an Internet Archive torrent and verify every piece."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.parse import quote
from urllib.request import Request, urlopen
from torrent_dataset import Dataset

def download(url, path, expected=None, sha1=None):
    if path.is_file() and (expected is None or path.stat().st_size == expected):
        if sha1 is None or hashlib.sha1(path.read_bytes()).hexdigest() == sha1: return path.stat().st_size
    for attempt in range(3):
        temporary = path.with_name(path.name + '.download-part')
        try:
            request = Request(url, headers={'User-Agent': 'ttorrent-course-experiment/1.0', 'Accept-Encoding': 'identity'})
            digest = hashlib.sha1()
            count = 0
            path.parent.mkdir(parents=True, exist_ok=True)
            with urlopen(request, timeout=35) as response, temporary.open('wb') as output:
                while block := response.read(256 * 1024):
                    count += len(block); digest.update(block); output.write(block)
            if expected is not None and count != expected: raise ValueError('Wrong HTTP file length')
            if sha1 is not None and digest.hexdigest() != sha1: raise ValueError('Wrong HTTP file SHA-1')
            temporary.replace(path)
            return count
        except Exception:
            if attempt == 2: raise
            time.sleep(attempt + 1)

def linux_path(path):
    text = str(path.resolve()).replace('\\', '/')
    return '/mnt/' + text[0].lower() + text[2:] if len(text) > 1 and text[1] == ':' else text

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--identifier', default='songs_innocence_experience_librivox')
    parser.add_argument('--client', type=Path)
    parser.add_argument('--jobs', type=int, default=6)
    args = parser.parse_args()
    root = args.output.resolve(); root.mkdir(parents=True, exist_ok=True)
    name = args.identifier
    metadata_url = 'https://archive.org/metadata/' + quote(name)
    torrent_url = f'https://archive.org/download/{quote(name)}/{quote(name)}_archive.torrent'
    metadata_path, torrent = root / 'metadata.json', root / (name + '_archive.torrent')
    download(metadata_url, metadata_path)
    download(torrent_url, torrent)
    dataset = Dataset(torrent)
    report = dict(identifier=name, info_hash=dataset.info_hash.hex(), file_count=len(dataset.rows),
                  total_bytes=dataset.total, pieces=dataset.piece_count, piece_bytes=dataset.piece_bytes,
                  catalog_url='https://archive.org/details/' + name, torrent_url=torrent_url,
                  torrent_sha256=hashlib.sha256(dataset.raw).hexdigest())
    source = root / 'source'
    started = time.monotonic()
    if args.client:
        attempt_dir = root / 'public-tracker-attempt'
        attempt_dir.mkdir(exist_ok=True)
        shutil.copy2(torrent, attempt_dir / torrent.name)
        command = ['timeout', '25s', linux_path(args.client), '--threads', '8', torrent.name]
        if os.name == 'nt': command = ['wsl', '-d', 'Ubuntu', '--cd', linux_path(attempt_dir), '--', *command]
        with (root / 'public-tracker.log').open('wb') as log:
            result = subprocess.run(command, cwd=attempt_dir, stdout=log, stderr=subprocess.STDOUT, timeout=40)
        report['public_tracker_returncode'] = result.returncode
        if result.returncode == 0:
            dataset.verify(attempt_dir)
            source = attempt_dir
            report['acquisition_method'] = 'native_public_tcp_peers'
    if source.name == 'source':
        print('Acquiring complete torrent contents from its official HTTPS web seed', flush=True)
        entries = {file['name']: file for file in json.loads(metadata_path.read_text())['files']}
        completed_bytes = 0
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            tasks = {}
            for row in dataset.rows:
                metadata = entries[row['path']]
                assert int(metadata['size']) == row['bytes']
                url = f'https://archive.org/download/{quote(name)}/' + quote(row['path'], safe='/')
                task = pool.submit(download, url, dataset.file_path(source, row), row['bytes'], metadata.get('sha1'))
                tasks[task] = row
            for index, task in enumerate(as_completed(tasks), 1):
                completed_bytes += task.result()
                if index % 20 == 0 or index == len(tasks):
                    print(f'HTTP files {index}/{len(tasks)}; {completed_bytes / 1048576:.1f}/{dataset.total / 1048576:.1f} MiB verified', flush=True)
        report['acquisition_method'] = 'official_https_web_seed'
    content, files = dataset.verify(source)
    report.update(source_directory=str(source), elapsed_s=time.monotonic() - started,
                  verified_piece_count=dataset.piece_count, matched_file_count=len(files),
                  payload_sha256=hashlib.sha256(content).hexdigest(), files=files)
    (root / 'acquisition.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'files'}, ensure_ascii=False), flush=True)

if __name__ == '__main__': main()
