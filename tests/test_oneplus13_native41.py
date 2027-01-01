# SPDX-License-Identifier: GPL-2.0-only
"""Fault injection against the patched genpd code and compiled PM inventories."""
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
check_genpd = importlib.import_module('check-genpd-sync').check
inventory = importlib.import_module('pm-callback-inventory')


class Native41Tests(unittest.TestCase):
    def test_genpd_provider_failures_unwind_and_gate_register_access(self):
        archive = ROOT / 'out/oneplus13-74-check/linux-7.4.tar.xz'
        if not archive.is_file():
            self.skipTest('verified upstream 7.4 archive unavailable')
        path = 'drivers/pmdomain/core.c'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / path
            source.parent.mkdir(parents=True)
            with tarfile.open(archive) as tar:
                source.write_bytes(tar.extractfile('linux-7.4/' + path).read())
            subprocess.run(['git', 'apply', str(ROOT / 'devices/oneplus13/'
                            'kernel-patches-7.4/66-genpd-sync-power-on-errors.patch')],
                           cwd=root, check=True, capture_output=True,
                           env={**os.environ, 'GIT_CEILING_DIRECTORIES': str(root.parent)})
            check_genpd(root)

    def test_bam_sleep_clock_and_pm_failures(self):
        archive = ROOT / 'out/oneplus13-74-check/linux-7.4.tar.xz'
        if not archive.is_file():
            self.skipTest('verified upstream 7.4 archive unavailable')
        path = 'drivers/dma/qcom/bam_dma.c'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / path
            source.parent.mkdir(parents=True)
            with tarfile.open(archive) as tar:
                source.write_bytes(tar.extractfile('linux-7.4/' + path).read())
            subprocess.run(['git', 'apply', str(ROOT / 'devices/oneplus13/'
                            'kernel-patches-7.4/68-bam-dma-sleep-errors.patch')],
                           cwd=root, check=True, capture_output=True,
                           env={**os.environ, 'GIT_CEILING_DIRECTORIES': str(root.parent)})
            importlib.import_module('check-bam-pm').check(root)

    def test_inventory_rejects_same_size_non_pm_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'linux-7.4/drivers/example.c'
            obj = root / 'obj/drivers/example.o'
            source.parent.mkdir(parents=True)
            obj.parent.mkdir(parents=True)
            source.write_text('''
#define __maybe_unused __attribute__((unused))
struct dev_pm_ops { void (*prepare)(void), (*complete)(void), (*suspend)(void),
 (*resume)(void), (*freeze)(void), (*thaw)(void), (*poweroff)(void), (*restore)(void),
 (*suspend_late)(void), (*rest[14])(void); };
struct unrelated_ops { void (*fn[23])(void); };
extern void real_suspend_late(void), fake_property_read(void);
const struct dev_pm_ops __maybe_unused actual_pm = {.suspend_late=real_suspend_late};
const struct unrelated_ops fake_ops = {.fn[8]=fake_property_read};
''')
            subprocess.run(['aarch64-linux-gnu-gcc', '-c', source, '-o', obj], check=True)
            raw = inventory.tables(obj)
            self.assertEqual({r['table'] for r in raw}, {'actual_pm', 'fake_ops'})
            collected = inventory.collect(root)['tables']
            self.assertEqual(len(collected), 1)
            self.assertEqual(collected[0]['table'], 'actual_pm')
            self.assertEqual(collected[0]['callbacks'], {'suspend_late': 'real_suspend_late'})


if __name__ == '__main__':
    unittest.main()
