# SPDX-License-Identifier: GPL-2.0-only
"""Use synthetic registry files only. Never open a device or mount a filesystem."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / 'packaging/sensors/native'
CACHE = ROOT / 'out/port74'
LIB = CACHE / 'native14/libssc.tar.gz'
PROXY = CACHE / 'native18/iio-sensor-proxy_3.9.orig.tar.bz2'
RPC = CACHE / 'native11/upstream.tar.gz'


class ReadonlyRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        base = Path(tmp.name)
        cls.helper = base / 'stage'
        (base / 'registry.inc').write_text('"DIR", "alsps_test", "camera", "missing",\n')
        wrapper = base / 'test.c'
        wrapper.write_text('''#define OFFLINE_TEST
#include "prepare.c"
int main(void) {
    int root = directory(AT_FDCWD, "../input");
    stage(root);
    return close(root);
}
''')
        for src, dst in [(wrapper, cls.helper), (NATIVE / 'prepare.c', base / 'prepare')]:
            subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', '-O2', '-I', base,
                            '-I', NATIVE, src, '-o', dst], check=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.out = self.base / 'output'
        self.out.mkdir()
        self.meta = self.base / 'input/sensors/registry'
        self.groups = self.meta / 'registry'
        self.groups.mkdir(parents=True)
        self.index = self.meta / 'parsed_file_list.csv'
        self.index.write_bytes(b'serial\nalsps_test\r\n../serial\nmissing\nDIR\ncamera\rserial\n')
        (self.meta / 'sns_reg_version').write_text('version=2')
        (self.groups / 'DIR').write_bytes(b'')
        (self.groups / 'serial').write_text('private-marker')
        (self.groups / 'camera').write_text('{}')
        self.als = self.groups / 'alsps_test'
        self.als.write_text('{"bias":1}')

    def stage(self, success, *, reuse=False):
        if not reuse:
            shutil.rmtree(self.out)
            self.out.mkdir()
        proc = subprocess.run([self.helper], cwd=self.out, capture_output=True, timeout=3)
        self.assertEqual(proc.returncode == 0, success, proc.stderr)
        self.assertNotIn(b'private-marker', proc.stderr + proc.stdout)
        for path in self.out.rglob('*'):
            self.assertFalse(path.is_symlink())
            if path.is_file():
                self.assertNotIn('serial', path.name.lower())
                self.assertNotIn(b'private-marker', path.read_bytes())
                self.assertEqual(path.stat().st_mode & 0o777, 0o400)

    def test_filtered_index_read_only_and_no_reuse(self):
        before = {f: (f.stat().st_mtime_ns, f.read_bytes())
                  for f in self.meta.rglob('*') if f.is_file()}
        self.stage(True)
        dst = self.out / 'sensors'
        self.assertEqual((dst / self.index.name).read_bytes(), b'alsps_test\nDIR\n')
        self.assertEqual((dst / 'registry/alsps_test').read_bytes(), self.als.read_bytes())
        self.stage(False, reuse=True)
        self.assertEqual(before, {f: (f.stat().st_mtime_ns, f.read_bytes())
                                  for f in self.meta.rglob('*') if f.is_file()})

    def test_unsafe_optional_group_is_absent_from_view_and_index(self):
        self.index.write_bytes(b'camera\nalsps_test\nDIR\n')
        camera = self.groups / 'camera'
        for data in (b'private-marker\0', b'{"Serial":"private-marker"}', b'\\u0073erial'):
            camera.write_bytes(data)
            self.stage(True)
            self.assertFalse((self.out / 'sensors/registry/camera').exists())
            self.assertEqual((self.out / 'sensors' / self.index.name).read_bytes(), b'alsps_test\nDIR\n')
        camera.unlink()
        camera.symlink_to('alsps_test')
        self.stage(False)

    def test_no_aliases_or_missing_calibration(self):
        self.als.unlink()
        self.stage(False)
        self.als.symlink_to('serial')
        self.stage(False)
        self.als.unlink()
        os.link(self.groups / 'serial', self.als)
        self.stage(False)
        self.als.unlink()
        os.mkfifo(self.als)
        self.stage(False)

    def test_reject_unsafe_text(self):
        for data in (b'SeRiAl', b'IMEI', b'IMSI', b'UUID', b'\\u0073erial',
                     b'a\0b', b'x' * 65537):
            with self.subTest(data=data[:10]):
                self.als.write_bytes(data)
                self.stage(False)

    def test_refuse_directory_and_index_links(self):
        self.index.unlink()
        self.index.symlink_to('registry/serial')
        self.stage(False)
        self.groups.rename(self.meta / 'other')
        self.groups.symlink_to('other')
        self.stage(False)

    def test_mount_contract(self):
        src = (NATIVE / 'prepare.c').read_text()
        for item in ['MS_RDONLY | MS_NODEV | MS_NOSUID | MS_NOEXEC',
                     'MS_PRIVATE | MS_REC', 'MS_REMOUNT | FLAGS', 'mode=0700,noswap',
                     'mount(source, "source", "ext4", FLAGS, "noload")',
                     'mounted.st_dev != st.st_rdev', 'PR_CAPBSET_DROP', 'SYS_capset',
                     'PR_SET_NO_NEW_PRIVS', 'close_range(3, ~0U, 0)']:
            self.assertIn(item, src)
        self.assertNotIn('BLKROSET', src)
        sequence = ['open(PERSIST, O_RDONLY', 'BLKROGET', 'mount(source,', 'stage(root)',
                    'umount("source")', 'serve();']
        offsets = [src.index(item) for item in sequence]
        self.assertEqual(offsets, sorted(offsets))

    def test_generated_data_excludes_private_groups_and_values(self):
        subprocess.run(['python3', '-B', NATIVE / 'data.py', self.out], check=True)
        names = (self.out / 'registry.inc').read_text().splitlines()
        self.assertEqual(sorted(set(names)), names)
        self.assertIn('"DIR",', names)
        self.assertIn('"devinfo.cct_rear_name",', names)
        self.assertNotRegex(''.join(names).lower(), 'serial|imsi|imei|uuid|/')
        config = self.out / 'config/sensors'
        self.assertFalse((config / 'registry').exists())
        self.assertFalse((config / 'sns_reg_version').exists())
        for path in (config / 'config/json.lst', config / 'odm-config/json_list',
                     config / 'sns_reg.conf'):
            self.assertTrue(path.is_file())

    @unittest.skipUnless(RPC.is_file(), 'local hexagonrpc source required')
    def test_index_patch_after_readonly_series(self):
        source = subprocess.check_output(
            ['python3', '-B', ROOT / 'tools/oneplus13/prepare-hexagonrpc-readonly.py',
             RPC, self.base / 'src'], text=True).strip()
        subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '-p1', '-s'], cwd=source,
                       input=(NATIVE / 'registry-index.patch').read_bytes(), check=True)
        builder = (Path(source) / 'hexagonrpcd/rpcd_builder.c').read_text()
        self.assertIn('hfs_map("parsed_file_list.csv", sns_reg_index)', builder)
        self.assertNotIn('"serial"', builder)

    @unittest.skipUnless(LIB.is_file() and PROXY.is_file(), 'local SSC and proxy sources required')
    def test_shutdown_pair(self):
        src = self.base / 'src'
        subprocess.run(['python3', '-B', NATIVE / 'shutdown.py', src, LIB, PROXY], check=True)
        proxy = src / 'iio-sensor-proxy/src'
        main = (proxy / 'iio-sensor-proxy.c').read_text()
        self.assertIn('g_cancellable_cancel (data->discovery)', main)
        self.assertLess(main.index('g_unix_signal_add (SIGTERM'), main.index('g_cancellable_push_current'))
        for sensor in ['accel', 'compass', 'proximity', 'light']:
            text = (proxy / f'drv-ssc-{sensor}.c').read_text()
            self.assertIn('_new_sync (g_cancellable_get_current ()', text)
            self.assertRegex(text, r'_open_sync \([^,]+, g_cancellable_get_current \(\)')
        lib = src / 'libssc/src'
        self.assertIn('g_cancellable_source_new', (lib / 'libssc-sensor.c').read_text())
        self.assertIn('g_main_loop_run', (lib / 'libssc-common.c').read_text())
