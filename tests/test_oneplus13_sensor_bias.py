# SPDX-License-Identifier: GPL-2.0-only
import importlib
import json
import os
from unittest.mock import patch
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools/oneplus13'))
import sensor_bias as bias


class SensorBiasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reviewed = importlib.import_module('reviewed-sensor-inputs').data_entries(bias.DATA)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        for name in bias.NAMES:
            path = self.base / name
            path.write_bytes(self.reviewed[bias.REGISTRY + name][0])
            path.chmod(0o600)
        self.name = bias.NAMES[0]
        self.path = self.base / self.name

    def test_only_two_files_no_shared_changes(self):
        doc = json.loads(self.path.read_bytes())
        doc[self.name]['x']['data'] = '-3.12e-4'
        data = json.dumps(doc).encode()
        self.path.write_bytes(data)
        (self.base / 'unrelated').write_bytes(b'not calibration')
        files = bias.private_biases(self.base, self.reviewed)
        self.assertEqual(set(files), {bias.REGISTRY + n for n in bias.NAMES})
        key = bias.REGISTRY + self.name
        self.assertEqual(files[key], (data, self.reviewed[key][1]))
        self.assertNotEqual(self.reviewed[key][0], data)

    def test_invalid_offsets_and_metadata(self):
        ref = self.path.read_bytes()
        doc = json.loads(ref)
        for value in ('NaN', 'inf', '1e80', '1e900', 'not-a-number', True, 3, None):
            doc[self.name]['x']['data'] = value
            with self.assertRaises(ValueError):
                bias.validate(self.name, json.dumps(doc).encode(), ref)
        doc = json.loads(ref)
        doc[self.name]['x']['type'] = 'str'
        for raw in (json.dumps(doc).encode(), b'{"x":1,"x":1}', b' '*4097, b'{}', b'[]',
                    b'{"unexpected":1,' + ref.lstrip()[1:]):
            with self.assertRaises(ValueError):
                bias.validate(self.name, raw, ref)

    def test_reject_public_symlink_and_missing(self):
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            bias.private_biases(self.base, self.reviewed)
        self.path.unlink()
        with self.assertRaises(FileNotFoundError):
            bias.private_biases(self.base, self.reviewed)
        self.path.symlink_to(self.base / bias.NAMES[1])
        with self.assertRaises(OSError):
            bias.private_biases(self.base, self.reviewed)

    def test_persist_reads_only_biases_and_rejects_symlinks(self):
        target = self.base / 'sensors/registry/registry'
        target.mkdir(parents=True)
        for name in bias.NAMES:
            (self.base / name).rename(target / name)
        (target / 'serial').symlink_to('missing')
        with self.assertRaises(ValueError):
            bias.persist_biases(self.base, self.reviewed)
        with patch.object(os, 'fstatvfs') as fs:
            fs.return_value.f_flag = os.ST_RDONLY | os.ST_NOSUID | os.ST_NOEXEC
            with self.assertRaises(ValueError):
                bias.persist_biases(self.base, self.reviewed)
            fs.return_value.f_flag |= os.ST_NODEV
            checked = bias.persist_biases(self.base, self.reviewed)
            self.assertEqual(set(checked), {bias.REGISTRY + name for name in bias.NAMES})
            target.rename(self.base / 'real')
            target.symlink_to(self.base / 'real')
            with self.assertRaises(OSError):
                bias.persist_biases(self.base, self.reviewed)
