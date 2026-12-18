"""Real TCP/HTTP integration checks and 1-vs-4 pthread download measurements."""
import argparse
import asyncio
from contextlib import AsyncExitStack, suppress
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import statistics
import struct
import time
from urllib.parse import unquote_to_bytes, urlsplit

PART = 65536
PAYLOAD = hashlib.shake_256(b'ttorrent pthread comparison v1').digest(24 * PART + 12345)
SIZES = (9 * PART + 333, len(PAYLOAD) - 9 * PART - 333)

def encode(value):
    if isinstance(value, int): return f'i{value}e'.encode()
    if isinstance(value, bytes): return str(len(value)).encode() + b':' + value
    if isinstance(value, list): return b'l' + b''.join(map(encode, value)) + b'e'
    return b'd' + b''.join(encode(k) + encode(value[k]) for k in sorted(value)) + b'e'

def frame(kind, body=b''): return struct.pack('!IB', len(body) + 1, kind) + body

async def measure(client, output, workers, delay, scenario='normal'):
    output.mkdir(parents=True, exist_ok=False)
    parts = [PAYLOAD[i:i + PART] for i in range(0, len(PAYLOAD), PART)]
    info = {b'name': b'data', b'piece length': PART,
            b'files': [{b'path': [name], b'length': length} for name, length in zip((b'alpha.bin', b'beta.bin'), SIZES)],
            b'pieces': b''.join(hashlib.sha1(part).digest() for part in parts)}
    identity = b'\x13BitTorrent protocol' + bytes(8) + hashlib.sha1(encode(info)).digest()
    state = dict(active=0, peak_io=0, native_threads=0, unavailable=0, duplicates=0,
                 dropped=False, corrupted=False, requests=[], events=[], thread_ids=set())
    seen = set()
    errors = []
    writers = set()
    ports = []
    started = time.monotonic()

    async def seed(reader, writer, source):
        writers.add(writer)
        available = {i for i in range(len(parts)) if scenario != 'split' or i % 4 == source}
        try:
            assert (await reader.readexactly(68))[:48] == identity
            field = bytearray((len(parts) + 7) // 8)
            for i in available: field[i // 8] |= 128 >> (i % 8)
            writer.write(identity + f'-MT0001-{source:012d}'.encode() + frame(5, bytes(field)))
            await writer.drain()
            while True:
                length, = struct.unpack('!I', await reader.readexactly(4))
                if not length: continue
                body = await reader.readexactly(length)
                if body[0] == 2:
                    writer.write(frame(1)); await writer.drain()
                elif body[0] == 6:
                    index, begin, count = struct.unpack('!III', body[1:])
                    if index not in available: state['unavailable'] += 1
                    assert index in available and 0 < count <= 16384
                    block = parts[index][begin:begin + count]
                    assert len(block) == count
                    key = (index, begin, count)
                    if key in seen: state['duplicates'] += 1
                    seen.add(key)
                    state['requests'].append(index)
                    state['active'] += 1
                    state['peak_io'] = max(state['peak_io'], state['active'])
                    try: await asyncio.sleep(delay)
                    finally: state['active'] -= 1
                    if scenario == 'corrupt' and source == 0 and not state['corrupted']:
                        block = bytes([block[0] ^ 1]) + block[1:]
                        state['corrupted'] = True
                    writer.write(frame(7, struct.pack('!II', index, begin) + block))
                    await writer.drain()
                    if scenario == 'disconnect' and source == 0 and not state['dropped']:
                        state['dropped'] = True
                        writer.close(); return
        except (asyncio.IncompleteReadError, ConnectionError, BrokenPipeError): pass
        except Exception as error: errors.append(repr(error))
        finally:
            writers.discard(writer)
            writer.close()

    async def tracker(reader, writer):
        try:
            request = await reader.readuntil(b'\r\n\r\n')
            fields = dict(item.split('=', 1) for item in urlsplit(request.split(b' ', 2)[1].decode()).query.split('&'))
            assert unquote_to_bytes(fields['info_hash']) == identity[28:48]
            compact = b''.join(socket.inet_aton('127.0.0.1') + struct.pack('!H', port) for port in ports)
            body = encode({b'interval': 1800, b'peers': compact})
            # Deliberately split the HTTP header/body over multiple TCP writes.
            response = b'HTTP/1.0 200 OK\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body
            writer.write(response[:17]); await writer.drain(); await asyncio.sleep(.002)
            writer.write(response[17:]); await writer.drain()
        except Exception as error: errors.append(repr(error))
        finally: writer.close()

    async def run_process(attempt, interrupt=False):
        log = output / f'client-{attempt}.log'
        process = await asyncio.create_subprocess_exec(str(client), '--threads', str(workers), 'test.torrent',
            cwd=output, env={**os.environ, 'TTORRENT_PROGRESS': '1'},
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        requested_before = len(state['requests'])
        verified = set()
        interrupted = False
        async def collect():
            nonlocal interrupted
            with log.open('wb') as stream:
                async for line in process.stdout:
                    stream.write(line)
                    if line.startswith(b'BT_WORKER '): state['thread_ids'].add(int(line.split()[2]))
                    if line.startswith(b'BT_VERIFIED '):
                        verified.add(int(line.split()[1]))
                        if interrupt and len(verified) >= 4 and not interrupted:
                            interrupted = True; process.send_signal(signal.SIGTERM)
            return await process.wait()
        async def inspect_threads():
            while process.returncode is None:
                try:
                    text = Path(f'/proc/{process.pid}/status').read_text()
                    match = re.search(r'^Threads:\s+(\d+)', text, re.M)
                    if match: state['native_threads'] = max(state['native_threads'], int(match[1]))
                except FileNotFoundError: pass
                await asyncio.sleep(.005)
        reader = asyncio.create_task(collect())
        sampler = asyncio.create_task(inspect_threads())
        try: rc = await asyncio.wait_for(reader, 22)
        finally:
            if process.returncode is None:
                process.kill(); await process.wait()
            sampler.cancel(); await asyncio.gather(sampler, return_exceptions=True)
        expected = 130 if interrupt else 0
        assert rc == expected, (scenario, rc, log.read_text(errors='replace')[-3000:])
        return verified, state['requests'][requested_before:]

    async with AsyncExitStack() as stack:
        for source in range(4):
            async def handler(reader, writer, index=source): await seed(reader, writer, index)
            server = await asyncio.start_server(handler, '127.0.0.1', 0)
            await stack.enter_async_context(server)
            ports.append(server.sockets[0].getsockname()[1])
        server = await asyncio.start_server(tracker, '127.0.0.1', 0)
        await stack.enter_async_context(server)
        (output / 'test.torrent').write_bytes(encode({b'announce': f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}/announce'.encode(), b'info': info}))
        if scenario == 'resume':
            saved, _ = await run_process(1, interrupt=True)
            _, restarted_requests = await run_process(2)
            assert not saved.intersection(restarted_requests), 'A verified saved piece was downloaded again'
        else:
            await run_process(1)
        if scenario == 'checkpoint':
            with (output / 'data' / 'alpha.bin').open('r+b') as file:
                file.seek(123); file.write(b'wrong')
            _, repaired_requests = await run_process(2)
            assert repaired_requests and set(repaired_requests) == {0}, repaired_requests
        for writer in list(writers): writer.close()
    actual = b''.join((output / 'data' / name).read_bytes() for name in ('alpha.bin', 'beta.bin'))
    assert actual == PAYLOAD and not errors, (scenario, errors)
    assert state['unavailable'] == 0
    if scenario in ('normal', 'split'): assert state['duplicates'] == 0
    if workers == 4:
        assert len(state['thread_ids']) >= 4, state
        assert state['native_threads'] >= 5, state
        assert state['peak_io'] >= 2, state
    result = dict(scenario=scenario, workers=workers, seconds=round(time.monotonic() - started, 6),
                  bytes=len(PAYLOAD), mib_s=0, native_peak_threads=state['native_threads'],
                  distinct_pthread_ids=len(state['thread_ids']), peak_parallel_io=state['peak_io'],
                  duplicate_requests=state['duplicates'], unavailable_requests=state['unavailable'],
                  sha256=hashlib.sha256(actual).hexdigest())
    result['mib_s'] = round(len(PAYLOAD) / 1048576 / result['seconds'], 4)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result

async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--client', type=Path, default=Path(__file__).resolve().parents[1] / 'vendor/basic/ttorrent')
    parser.add_argument('--output', type=Path, required=True, help='A new results directory')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--delay', type=float, default=.025)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    rows = []
    for repeat in range(args.repeats):
        for workers in (1, 4):
            result = await measure(args.client.resolve(), args.output / f'pair-{repeat+1}-{workers}', workers, args.delay)
            rows.append(result); print(json.dumps(result), flush=True)
    if args.verify:
        for scenario in ('split', 'disconnect', 'corrupt', 'resume', 'checkpoint'):
            result = await measure(args.client.resolve(), args.output / scenario, 4, .015, scenario)
            rows.append(result); print(json.dumps(result), flush=True)
    with (args.output / 'measurements.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys()); writer.writeheader(); writer.writerows(rows)
    serial = [row['seconds'] for row in rows if row['scenario'] == 'normal' and row['workers'] == 1]
    parallel = [row['seconds'] for row in rows if row['scenario'] == 'normal' and row['workers'] == 4]
    summary = dict(pairs=args.repeats, payload_bytes=len(PAYLOAD), delay_s=args.delay,
                   one_worker_mean_s=statistics.mean(serial), four_workers_mean_s=statistics.mean(parallel),
                   speedup=statistics.mean(serial) / statistics.mean(parallel))
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary), flush=True)

if __name__ == '__main__': asyncio.run(main())
