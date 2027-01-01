# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the standard init download without mounting or accessing devices."""
import importlib.util
import hashlib
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer, SimpleHTTPRequestHandler
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools/oneplus13'
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location('serve_rootfs', TOOLS / 'serve-rootfs.py')
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)
INIT = (ROOT / 'devices/oneplus13/standard/init').read_text()
START = INIT.index('fetch_ram_rootfs()')
FETCH = INIT[START:INIT.index('\n}', START) + 2]
PAYLOAD = bytes(range(256)) * 4096


class RamTransfer(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / 'source'
        self.source.write_bytes(PAYLOAD)
        self.dest = Path(temp.name) / 'download'

    def serve(self, handler):
        http = HTTPServer(('127.0.0.1', 0), handler)
        thread = threading.Thread(target=http.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(http.shutdown)
        self.port = http.server_port

    def request(self, method, path, status):
        conn = HTTPConnection('127.0.0.1', self.port, timeout=3)
        try:
            conn.request(method, path)
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            return response.getheader('Content-Length'), response.read()
        finally:
            conn.close()

    def fetch(self, path, success, prelude=''):
        url = f'http://127.0.0.1:{self.port}/{path}'
        # Avoid GNU wget retrying a truncated response during host tests.
        script = FETCH + """
sleep() { echo unexpected-retry >&2; exit 99; }
wget() { command wget -t 1 "$@"; }
""" + prelude + '\nfetch_ram_rootfs "$1" "$2"'
        self.dest.write_bytes(b'stale')
        result = subprocess.run(['sh', '-c', script, 'init', url, self.dest],
                                env=dict(os.environ, no_proxy='127.0.0.1'),
                                capture_output=True, timeout=8)
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        self.assertFalse(self.dest.with_suffix('.headers').exists())
        if success:
            self.assertEqual(self.dest.read_bytes(), PAYLOAD)
        else:
            self.assertFalse(self.dest.exists())

    def test_full_and_legacy_routes(self):
        stats = {'bytes': 0, 'parts': []}
        with patch.object(server, 'CHUNK', 700000):
            self.serve(server.handler(self.source, stats))
            self.assertEqual(self.request('HEAD', '/rootfs.squashfs', 200),
                             (str(len(PAYLOAD)), b''))
            self.fetch('rootfs.squashfs', True)
            self.assertEqual(stats, {'bytes': len(PAYLOAD), 'parts': [0, 1]})
            path = '/oneplus13-rootfs.parts/part'
            self.assertEqual(self.request('GET', path + '0001', 200)[1], PAYLOAD[700000:])
            self.assertEqual(stats['parts'], [0, 1, 1])
            for invalid in ['/', '/source', '/rootfs.squashfs?x', path + '0002',
                            '/oneplus13-rootfsXparts/part0000']:
                self.request('GET', invalid, 404)
            self.fetch('missing', False)

    def test_plain_static_http_needs_no_project_server(self):
        directory = self.source.parent

        class Static(SimpleHTTPRequestHandler):
            def __init__(self, *args):
                super().__init__(*args, directory=directory)

            def log_message(self, *args):
                pass

        self.source.rename(directory / 'rootfs.squashfs')
        self.serve(Static)
        self.fetch('rootfs.squashfs', True)

    def test_paired_image_rejects_equal_length_damage_and_bad_digest(self):
        code = INIT[INIT.index('verify_ram_rootfs()'):START]
        code = code.replace('/ram-rootfs.sha256', './digest') + '\nverify_ram_rootfs "$1"'
        digest = hashlib.sha256(PAYLOAD).hexdigest() + '\n'
        damaged = bytes([PAYLOAD[0] ^ 1]) + PAYLOAD[1:]
        for expected, data, ok in [(digest, PAYLOAD, True), (digest, damaged, False),
                                   ('', PAYLOAD, False), (digest + '\n', PAYLOAD, False)]:
            self.dest.write_bytes(data)
            (self.dest.parent / 'digest').write_text(expected)
            result = subprocess.run(['sh', '-c', code, 'init', self.dest], cwd=self.dest.parent)
            self.assertEqual(result.returncode == 0, ok)

    def test_replaced_source(self):
        self.serve(server.handler(self.source))
        other = self.source.with_name('replacement')
        other.write_bytes(PAYLOAD[::-1])
        other.replace(self.source)
        self.request('GET', '/rootfs.squashfs', 409)

    def test_wait_for_host(self):
        self.serve(server.handler(self.source))
        self.fetch('rootfs.squashfs', True, """
sleep() { test "$1" = 2 || exit 98; ready=1; }
wget() { test "$ready" = 1 && command wget -t 1 "$@"; }
""")

    def test_reject_incomplete_or_ambiguous_transfers(self):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(206 if self.path == '/partial' else 200)
                data = PAYLOAD[:100] if self.path == '/small' else PAYLOAD
                if self.path != '/unknown':
                    self.send_header('Content-Length', str(len(data)))
                if self.path == '/duplicate':
                    self.send_header('content-length', str(len(data)))
                self.end_headers()
                if self.path != '/empty':
                    self.wfile.write(data[:-1] if self.path == '/short' else data)

        self.serve(Handler)
        for path in ['short', 'unknown', 'empty', 'small', 'partial', 'duplicate']:
            with self.subTest(path=path):
                self.fetch(path, False)

    def test_wget_success_with_wrong_local_size(self):
        self.port = 1
        self.fetch('unused', False, """
wget() { printf '  HTTP/1.0 200 OK\\n  Content-Length: 1048576\\n' >&2; echo short; }
""")

    def test_rescue_before_mount_and_preserve_readonly_check(self):
        start = INIT.index('    fetch_ram_rootfs "http')
        verify = INIT.index('    verify_ram_storage || rescue_shell')
        self.assertIn('||\n        rescue_shell', INIT[start:verify])
        self.assertLess(verify, INIT.index('mount -t squashfs'))
