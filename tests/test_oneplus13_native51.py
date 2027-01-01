# SPDX-License-Identifier: GPL-2.0-only
"""The MXC control must change only the sleep floor, using real driver C."""
import importlib
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/oneplus13'))
check = importlib.import_module('check-mxc-sleep-control')


class Native51Tests(unittest.TestCase):
    def test_actual_aggregate_callback(self):
        archive = ROOT / 'out/oneplus13-74-check/linux-7.4.tar.xz'
        if not archive.is_file():
            self.skipTest('Linux 7.4 archive absent')
        relative = 'drivers/pmdomain/qcom/rpmhpd.c'
        with tarfile.open(archive) as stream:
            source = stream.extractfile('linux-7.4/' + relative).read()
        with tempfile.TemporaryDirectory(prefix='native51-') as directory:
            root = Path(directory)
            target = root / relative
            target.parent.mkdir(parents=True)
            target.write_bytes(source)
            for name in ('04-platform.patch', '73-mxc-sleep-control.patch'):
                subprocess.run(['git', 'apply', '--unsafe-paths', '--include=' + relative,
                                str(ROOT / 'devices/oneplus13/kernel-patches-7.4' / name)],
                               cwd=root, check=True, capture_output=True,
                               env={**os.environ, 'GIT_CEILING_DIRECTORIES': str(root.parent)})
            self.assertIn('PASS MXC', check.run(target.read_text()))
