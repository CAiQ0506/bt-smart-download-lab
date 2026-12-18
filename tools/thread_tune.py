"""Tune native download worker counts using complete, verified multi-file torrents.

The public info dictionary is retained. Only the announce URL is replaced for
controlled TCP Peer trials; this is not a claim about public Internet speed.
"""
import argparse
import asyncio
from contextlib import AsyncExitStack
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import re
import resource
import shutil
import socket
import statistics
import struct
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib.parse import unquote_to_bytes, urlsplit

from torrent_dataset import Dataset, encode

def packet(kind, body=b''):
    return struct.pack('!IB', len(body) + 1, kind) + body

async def measure(dataset, payload, file_hashes, args, root, repeat, workers):
    result_dir = root / 'trials' / f'round-{repeat:02d}-threads-{workers:02d}'
    result_dir.mkdir(parents=True, exist_ok=False)
    work_root = args.work_root.resolve()
    work_root.mkdir(exist_ok=True)
    temporary = TemporaryDirectory(prefix='run-', dir=work_root)
    directory = Path(temporary.name).resolve()
    assert directory.parent == work_root and directory.name.startswith('run-')
    header = b'\x13BitTorrent protocol' + bytes(8) + dataset.info_hash
    field = bytearray((dataset.piece_count + 7) // 8)
    for piece in range(dataset.piece_count): field[piece // 8] |= 128 >> (piece % 8)
    ports, writers, seen, verified, pthread_ids = [], set(), set(), set(), set()
    errors = []
    counters = dict(peer_bytes=0, native_bytes=0, duplicates=0, active_io=0,
                    peak_parallel_io=0, connected=0, rejected=0,
                    peak_rss_kib=0, peak_threads=0)
    start = None
    first_payload = None
    last_verified = None
    block_trace = (result_dir / 'blocks.csv').open('w', encoding='utf-8', newline='')
    trace = csv.writer(block_trace)
    trace.writerow(('seconds', 'peer', 'piece', 'offset', 'bytes'))

    async def seed(reader, writer, source):
        writers.add(writer)
        try:
            hello = await reader.readexactly(68)
            if hello[:48] != header: raise ValueError('Original torrent info_hash was not preserved')
            counters['connected'] += 1
            writer.write(header + f'-TU0001-{source:012d}'.encode() + packet(5, bytes(field)))
            await writer.drain()
            while True:
                length, = struct.unpack('!I', await reader.readexactly(4))
                if not length: continue
                body = await reader.readexactly(length)
                if body[0] == 2:
                    writer.write(packet(1)); await writer.drain()
                elif body[0] == 6:
                    piece, offset, size = struct.unpack('!III', body[1:])
                    piece_size = min(dataset.piece_bytes, dataset.total - piece * dataset.piece_bytes)
                    if not 0 <= piece < dataset.piece_count or not 0 < size <= 16384 or offset + size > piece_size:
                        raise ValueError('Invalid block request')
                    key = (piece, offset, size)
                    if key in seen: counters['duplicates'] += 1
                    seen.add(key)
                    counters['active_io'] += 1
                    counters['peak_parallel_io'] = max(counters['peak_parallel_io'], counters['active_io'])
                    try:
                        await asyncio.sleep(args.delay)
                        begin = piece * dataset.piece_bytes + offset
                        writer.write(packet(7, struct.pack('!II', piece, offset) + payload[begin:begin + size]))
                        await writer.drain()
                    finally: counters['active_io'] -= 1
                    counters['peer_bytes'] += size
                    trace.writerow((round(time.monotonic() - start, 6), source, piece, offset, size))
        except (asyncio.IncompleteReadError, ConnectionError, BrokenPipeError): pass
        except Exception as error: errors.append(repr(error))
        finally:
            writers.discard(writer)
            writer.close()

    async def tracker(reader, writer):
        try:
            request = await reader.readuntil(b'\r\n\r\n')
            query = dict(item.split('=', 1) for item in urlsplit(request.split(b' ', 2)[1].decode()).query.split('&'))
            if unquote_to_bytes(query['info_hash']) != dataset.info_hash: raise ValueError('Tracker info_hash mismatch')
            compact = b''.join(socket.inet_aton('127.0.0.1') + struct.pack('!H', port) for port in ports)
            body = encode({b'interval': 1800, b'peers': compact})
            writer.write(b'HTTP/1.0 200 OK\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)
            await writer.drain()
        except Exception as error: errors.append(repr(error))
        finally: writer.close()

    process = None
    sampler = None
    try:
        async with AsyncExitStack() as stack:
            for source in range(args.peers):
                async def handler(reader, writer, index=source): await seed(reader, writer, index)
                server = await asyncio.start_server(handler, '127.0.0.1', 0)
                await stack.enter_async_context(server)
                ports.append(server.sockets[0].getsockname()[1])
            announce = await asyncio.start_server(tracker, '127.0.0.1', 0)
            await stack.enter_async_context(announce)
            url = f'http://127.0.0.1:{announce.sockets[0].getsockname()[1]}/announce'
            (directory / 'trial.torrent').write_bytes(dataset.local_torrent(url))
            command = [str(args.client), '--threads', str(workers), 'trial.torrent']
            (result_dir / 'command.json').write_text(json.dumps(command, ensure_ascii=False))
            before_cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
            start = time.monotonic()
            process = await asyncio.create_subprocess_exec(*command, cwd=directory,
                env={**os.environ, 'TTORRENT_PROGRESS': '1'},
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)

            async def sample():
                while process.returncode is None:
                    try:
                        status = Path(f'/proc/{process.pid}/status').read_text()
                        rss = re.search(r'^VmHWM:\s+(\d+)', status, re.M)
                        count = re.search(r'^Threads:\s+(\d+)', status, re.M)
                        if rss: counters['peak_rss_kib'] = max(counters['peak_rss_kib'], int(rss[1]))
                        if count: counters['peak_threads'] = max(counters['peak_threads'], int(count[1]))
                    except FileNotFoundError: pass
                    await asyncio.sleep(.02)

            async def collect():
                nonlocal first_payload, last_verified
                with (result_dir / 'client-events.log').open('wb') as log:
                    async for line in process.stdout:
                        if line.startswith(b'BT_'):
                            if not line.startswith(b'BT_WORKER_BYTES '): log.write(line)
                        if line.startswith(b'BT_WORKER '): pthread_ids.add(int(line.split()[2]))
                        elif line.startswith(b'BT_RECEIVED '):
                            counters['native_bytes'] += int(line.split()[3])
                            if first_payload is None: first_payload = time.monotonic() - start
                        elif line.startswith(b'BT_VERIFIED '):
                            verified.add(int(line.split()[1])); last_verified = time.monotonic() - start
                        elif line.startswith(b'BT_REJECTED '): counters['rejected'] += 1
                        elif b'error' in line.lower() or b'Incomplete threaded' in line:
                            log.write(line)
                return await process.wait()

            sampler = asyncio.create_task(sample())
            rc = await asyncio.wait_for(collect(), args.timeout)
            elapsed = time.monotonic() - start
            after_cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
            cpu = after_cpu.ru_utime + after_cpu.ru_stime - before_cpu.ru_utime - before_cpu.ru_stime
            if rc or errors or len(verified) != dataset.piece_count:
                raise RuntimeError(dict(returncode=rc, errors=errors, verified=len(verified)))
            if len(pthread_ids) != workers or counters['peak_threads'] != workers + 1:
                raise RuntimeError(('Requested/native worker count differs', workers, len(pthread_ids), counters))
            if counters['duplicates'] or counters['rejected'] or counters['native_bytes'] != dataset.total:
                raise RuntimeError(('Non-identical workload', counters))
            for row, expected in zip(dataset.rows, file_hashes, strict=True):
                output = dataset.file_path(directory, row)
                if output.stat().st_size != row['bytes'] or hashlib.sha256(output.read_bytes()).hexdigest() != expected['sha256']:
                    raise RuntimeError(('Output content mismatch', row['path']))
            if args.keep_download and repeat == 1 and workers == args.threads[0]:
                retained = root / 'downloaded-files'
                retained.mkdir(exist_ok=False)
                shutil.copytree(directory / dataset.name, retained / dataset.name)
            result = dict(repeat=repeat, workers=workers, seconds=round(elapsed, 6),
                          goodput_mib_s=round(dataset.total / 1048576 / elapsed, 6),
                          cpu_seconds=round(cpu, 6), cpu_cores=round(cpu / elapsed, 6),
                          peak_rss_mib=round(counters['peak_rss_kib'] / 1024, 3),
                          native_peak_threads=counters['peak_threads'], distinct_pthread_ids=len(pthread_ids),
                          peak_parallel_io=counters['peak_parallel_io'],
                          first_payload_s=round(first_payload, 6), last_verified_s=round(last_verified, 6),
                          verified_pieces=len(verified), matched_files=len(file_hashes),
                          duplicate_requests=counters['duplicates'], payload_bytes=counters['native_bytes'],
                          success=True)
            (result_dir / 'result.json').write_text(json.dumps(result, indent=2))
            return result
    finally:
        if process is not None and process.returncode is None:
            process.kill(); await process.wait()
        if sampler:
            sampler.cancel(); await asyncio.gather(sampler, return_exceptions=True)
        for writer in list(writers): writer.close()
        block_trace.close()
        # Only this program's newly generated trial directory is removed.
        if directory.parent != work_root or not directory.name.startswith('run-'):
            raise RuntimeError('Refusing cleanup outside the trial workspace')
        temporary.cleanup()

def summarize(rows, args, dataset):
    groups = []
    for workers in args.threads:
        selected = [row for row in rows if row['workers'] == workers]
        speeds = [row['goodput_mib_s'] for row in selected]
        times = [row['seconds'] for row in selected]
        groups.append(dict(workers=workers, runs=len(selected), median_s=statistics.median(times),
                           mean_s=statistics.mean(times), sd_s=statistics.stdev(times) if len(times)>1 else 0,
                           median_mib_s=statistics.median(speeds), mean_mib_s=statistics.mean(speeds),
                           sd_mib_s=statistics.stdev(speeds) if len(speeds)>1 else 0,
                           mean_cpu_cores=statistics.mean(row['cpu_cores'] for row in selected),
                           mean_peak_rss_mib=statistics.mean(row['peak_rss_mib'] for row in selected),
                           max_peak_rss_mib=max(row['peak_rss_mib'] for row in selected)))
    fastest = max(groups, key=lambda row: row['median_mib_s'])
    near_best = [row for row in groups if row['median_mib_s'] >= fastest['median_mib_s'] * args.near_best]
    recommended = min(near_best, key=lambda row: row['workers'])
    return dict(info_hash=dataset.info_hash.hex(), file_count=len(dataset.rows), total_bytes=dataset.total,
                pieces=dataset.piece_count, peer_count=args.peers, peer_block_delay_s=args.delay,
                repetitions=args.repeats, tested_threads=args.threads, fastest_workers=fastest['workers'],
                recommended_workers=recommended['workers'], recommendation_threshold=args.near_best,
                recommendation_rule='smallest worker count reaching the configured fraction of maximum median goodput',
                boundary_fastest=fastest['workers']==max(args.threads), groups=groups)

async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--torrent', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True, help='Parent of the original torrent root folder')
    parser.add_argument('--output', type=Path, required=True, help='A new measurement directory')
    parser.add_argument('--work-root', type=Path, default=Path.home() / '.cache/ttorrent-thread-tuning', help='Actual download filesystem; keep fixed across all trials')
    parser.add_argument('--keep-download', action='store_true', help='Retain a verified copy of the first selected worker count download')
    parser.add_argument('--client', type=Path, default=Path(__file__).resolve().parents[1] / 'vendor/basic/ttorrent')
    parser.add_argument('--threads', nargs='+', type=int, default=[1,2,3,4,6,8,12,16])
    parser.add_argument('--repeats', type=int, default=5)
    parser.add_argument('--peers', type=int, default=16)
    parser.add_argument('--delay', type=float, default=.001)
    parser.add_argument('--timeout', type=float, default=160)
    parser.add_argument('--near-best', type=float, default=.95)
    args = parser.parse_args()
    if not args.threads or any(not 1 <= n <= 16 for n in args.threads) or args.peers < max(args.threads):
        parser.error('Use 1..16 workers and at least as many fixed Peers as the largest worker count')
    if args.repeats < 1 or not .5 <= args.near_best <= 1: parser.error('Invalid repetition count or near-best threshold')
    args.threads = sorted(set(args.threads)); args.client = args.client.resolve()
    dataset = Dataset(args.torrent)
    payload, file_hashes = dataset.verify(args.source)
    root = args.output.resolve(); root.mkdir(parents=True, exist_ok=False)
    args.work_root.mkdir(parents=True, exist_ok=True)
    manifest = dict(info_hash=dataset.info_hash.hex(), torrent_sha256=hashlib.sha256(dataset.raw).hexdigest(),
                    client_sha256=hashlib.sha256(args.client.read_bytes()).hexdigest(),
                    files=len(dataset.rows), bytes=dataset.total, piece_bytes=dataset.piece_bytes,
                    pieces=dataset.piece_count, payload_sha256=hashlib.sha256(payload).hexdigest(),
                    threads=args.threads, peers=args.peers, delay_s=args.delay, repetitions=args.repeats,
                    random_order_seed=20261217, gui_pacing=False, source_loaded_in_memory=True,
                    download_work_root=str(args.work_root.resolve()),
                    download_filesystem=subprocess.check_output(['df', '-T', str(args.work_root.resolve())], text=True),
                    platform=platform.platform(), logical_cpus=os.cpu_count(), files_sha256=file_hashes)
    (root / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'SOURCE VERIFIED: {len(file_hashes)} files; {dataset.piece_count} SHA-1 pieces; {dataset.total} bytes', flush=True)
    generator = random.Random(20261217)
    rows = []
    for repeat in range(1, args.repeats + 1):
        order = args.threads.copy(); generator.shuffle(order)
        for workers in order:
            result = await measure(dataset, payload, file_hashes, args, root, repeat, workers)
            rows.append(result)
            with (root / 'measurements.csv').open('w', newline='', encoding='utf-8') as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0].keys()); writer.writeheader(); writer.writerows(rows)
            print(json.dumps(result), flush=True)
    summary = summarize(rows, args, dataset)
    (root / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary), flush=True)

if __name__ == '__main__': asyncio.run(main())
