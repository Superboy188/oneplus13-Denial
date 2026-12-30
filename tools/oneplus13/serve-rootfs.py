#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Serve one verified SquashFS over USB; no directory or file browsing."""
import argparse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import sys
from common import sha256

CHUNK = 64*1024*1024


def _log(msg):
    ts = datetime.now().strftime('%H:%M:%S')
    print(f'[{ts}] {msg}', file=sys.stderr, flush=True)


def handler(image, stats=None, verbose=False):
    selected = image.stat()
    size = selected.st_size
    total_parts = (size + CHUNK - 1) // CHUNK
    served_parts = set()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            self.serve(True)

        def do_HEAD(self):
            self.serve(False)

        def serve(self, body):
            client = self.client_address[0]
            match = re.fullmatch(r'/oneplus13-rootfs\.parts/part([0-9]{4})', self.path)
            if self.path == '/rootfs.squashfs':
                offset, remaining = 0, size
                parts = range(total_parts)
                label = 'rootfs.squashfs'
            elif match and int(match[1])*CHUNK < size:
                part_idx = int(match[1])
                offset = part_idx*CHUNK
                remaining = min(CHUNK, size-offset)
                parts = (part_idx,)
                label = f'part{part_idx:04d}'
            else:
                if verbose:
                    _log(f'{client} {self.command} {self.path} -> 404')
                self.send_error(404)
                return
            if verbose:
                _log(f'{client} {self.command} {label} ({remaining / 1048576:.1f} MiB)')
            with image.open('rb') as source:
                current = os.fstat(source.fileno())
                if (not os.path.samestat(selected, current) or current.st_size != size
                        or current.st_mtime_ns != selected.st_mtime_ns):
                    self.send_error(409, 'Rootfs changed, restart server')
                    return
                self.transfer(source, offset, remaining, parts, label, body)

        def transfer(self, source, offset, remaining, parts, label, body):
            client = self.client_address[0]
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(remaining))
            self.end_headers()
            if not body:
                return
            try:
                source.seek(offset)
                while remaining:
                    data = source.read(min(65536, remaining))
                    if not data:
                        raise EOFError('Rootfs truncated')
                    self.wfile.write(data)
                    if stats is not None:
                        stats['bytes'] += len(data)
                    remaining -= len(data)
                # QEMU checks coverage in 64 MiB units, independent of request count.
                if stats is not None:
                    stats['parts'].extend(parts)
                if verbose:
                    served_parts.update(parts)
                    _log(f'{client} {label} done ({len(served_parts)}/{total_parts})')
            except (OSError, EOFError) as exc:
                if verbose:
                    _log(f'{client} {label} interrupted ({remaining} bytes left): {exc}')
                self.close_connection = True
    return Handler


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', required=True, type=Path)
    p.add_argument('--sha256', required=True)
    p.add_argument('--check-only', action='store_true')
    p.add_argument('--bind', default='172.16.13.2', help='Listen address on the build host')
    p.add_argument('--port', type=int, choices=(8000, 8013, 8014, 8015, 8016, 8017), default=8000)
    a = p.parse_args()
    image = a.image.resolve()
    if not 1048576 <= image.stat().st_size <= 3*1024**3 or sha256(image) != a.sha256:
        raise SystemExit('Rootfs size/hash does not match the selected desktop cmdline')
    print(json.dumps({'sha256': a.sha256, 'bytes': image.stat().st_size,
                      'parts': (image.stat().st_size+CHUNK-1)//CHUNK,
                      'bind': f'{a.bind}:{a.port}', 'phone_connections': 0}), flush=True)
    if not a.check_only:
        _log(f'Listening on http://{a.bind}:{a.port} — waiting for phone to fetch rootfs...')
        with ThreadingHTTPServer((a.bind, a.port), handler(image, verbose=True)) as server:
            server.serve_forever()
