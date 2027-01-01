# SPDX-License-Identifier: GPL-2.0-only
"""Apply the complete PCIe patch chain to pristine archive sources."""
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


class Native43Tests(unittest.TestCase):
    def test_sm8750_poweroff_order_failures_and_other_soc_isolation(self):
        archive = ROOT / 'out/oneplus13-74-check/linux-7.4.tar.xz'
        if not archive.is_file():
            self.skipTest('verified upstream 7.4 archive unavailable')
        series = ROOT / 'devices/oneplus13/kernel-patches-7.4'
        paths = ['drivers/pci/controller/dwc/pcie-qcom.c',
                 'drivers/pci/pci.h',
                 'drivers/pci/controller/dwc/pcie-designware-host.c',
                 'drivers/pmdomain/core.c']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with tarfile.open(archive) as tar:
                for path in paths:
                    target = root / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(tar.extractfile('linux-7.4/' + path).read())
            for patch in (series / 'series').read_text().splitlines():
                text = (series / patch).read_text()
                if not any('+++ b/' + path in text for path in paths):
                    continue
                subprocess.run(['git', 'apply', *['--include=' + p for p in paths],
                                str(series / patch)], cwd=root, check=True, capture_output=True,
                               env={**os.environ, 'GIT_CEILING_DIRECTORIES': str(root.parent)})
            importlib.import_module('check-pcie-poweroff').check(root)


if __name__ == '__main__':
    unittest.main()
