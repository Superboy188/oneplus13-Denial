# SPDX-License-Identifier: GPL-2.0-only
"""Check the distribution patch series without installing sensor services."""
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SENSORS = ROOT / 'packaging/sensors'
SERIES = SENSORS / 'native'
CACHE = ROOT / 'out/port74'
ARCHIVES = {'libssc': CACHE / 'native14/libssc.tar.gz',
            'hexagonrpc': CACHE / 'native11/upstream.tar.gz'}


class NativeSensors(unittest.TestCase):
    def test_only_generic_changes_in_package_series(self):
        expected = {'libssc': ['src/libssc-sensor.c', 'tests/general.c'],
                    'hexagonrpc': ['tools/sscregistrygen.c']}
        for name, targets in expected.items():
            with self.subTest(name=name):
                folder = SERIES / name
                files = (folder / 'series').read_text().splitlines()
                self.assertCountEqual(files, [f.name for f in folder.glob('*.patch')])
                self.assertEqual(targets, [line[6:] for f in files
                                           for line in (folder / f).read_text().splitlines()
                                           if line.startswith('+++ b/')])

    @unittest.skipUnless(all(p.is_file() for p in ARCHIVES.values()), 'offline sources required')
    def test_series_apply_to_clean_releases(self):
        recipes = {s['name']: s for s in json.loads((SENSORS / 'sources.json').read_text())['sources']}
        for name, archive in ARCHIVES.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                recipe = recipes[name]
                with archive.open('rb') as stream:
                    self.assertEqual(hashlib.file_digest(stream, 'sha256').hexdigest(),
                                     recipe['sha256'])
                    stream.seek(0)
                    with tarfile.open(fileobj=stream) as tar:
                        tar.extractall(tmp, filter='data')
                src = Path(tmp) / recipe['directory']
                folder = SERIES / name
                for diff in (folder / 'series').read_text().splitlines():
                    subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '-p1', '-s'],
                                   cwd=src, input=(folder / diff).read_bytes(), check=True)
                if name == 'libssc':
                    self.assertIn('g_param_spec_boolean (SSC_SENSOR_AVAILABLE',
                                  (src / 'src/libssc-sensor.c').read_text())
                else:
                    self.assertIn('O_EXCL', (src / 'tools/sscregistrygen.c').read_text())

    @unittest.skipUnless(ARCHIVES['hexagonrpc'].is_file(), 'offline source required')
    def test_readonly_rpc_experiment(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = ROOT / 'tools/oneplus13/prepare-hexagonrpc-readonly.py'
            output = Path(tmp) / 'source'
            src = Path(subprocess.check_output(
                ['python3', script, ARCHIVES['hexagonrpc'], output], text=True).strip())
            rpc = src / 'hexagonrpcd'
            sources = '\n'.join(f.read_text() for f in rpc.rglob('*') if f.suffix in ('.c', '.h'))
            for feature in ['ODM_SENSORS_CONFIG', 'SNS_REG_VERSION', 'APPS_STD_FOPEN_WITH_ENV_FD_SC']:
                self.assertIn(feature, sources)
            for feature in ['sns_registry_get_property', 'pcbVersion', 'phone_ramfs',
                            'O_WRONLY', 'O_RDWR | O_CREAT', 'O_TRUNC', 'apps_std_fwrite']:
                self.assertNotIn(feature, sources)
            meson = (src / 'tests/meson.build').read_text()
            self.assertEqual(meson.count("test('"), 9)
