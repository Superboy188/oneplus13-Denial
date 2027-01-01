# SPDX-License-Identifier: GPL-2.0-only
"""Regression for premature pm_test returns and incorrect WAKE# polarity."""
import copy
import importlib
from pathlib import Path
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/oneplus13'))
pm = importlib.import_module('ram-s2idle-check')


class Native44Tests(unittest.TestCase):
    def test_platform_requires_full_five_seconds(self):
        for stage in ('devices', 'platform'):
            for seconds, expected in ((1.506, False), (4.99, False), (5.0, True), (6.5, True)):
                with self.subTest(stage=stage, seconds=seconds):
                    self.assertEqual(pm.completed_dwell(dict(stage=stage, elapsed_monotonic=seconds)), expected)

    def test_rtc_requires_deadline_sleep_and_alarm_source(self):
        result = dict(stage='none', requested_seconds=8, elapsed_boottime=8.4,
                      suspended_seconds=6.9, wake_actions='pm8xxx_rtc_alarm')
        self.assertTrue(pm.completed_dwell(result, 1))
        for changes, irq in (({}, 0), ({'wake_actions': '0000:00:00.0:wakeup'}, 1),
                             ({'elapsed_boottime': 1.45}, 1), ({'suspended_seconds': 3.1}, 1),
                             ({'wake_actions': None}, 1)):
            with self.subTest(changes=changes, irq=irq):
                self.assertFalse(pm.completed_dwell(dict(result, **changes), irq))

    def test_compiled_board_rejects_high_polarity_wrong_gpio_and_pull(self):
        from stock import Fdt
        check = importlib.import_module('check-wlan-dtb').inspect
        build = ROOT / 'out/oneplus13-7.4'
        if not (build / 'current').is_file():
            self.skipTest('compiled board unavailable')
        dtb = build / (build / 'current').read_text().strip() / 'obj/arch/arm64/boot/dts/qcom/sm8750-oneplus-dodge-combined.dtb'
        if not dtb.is_file():
            self.skipTest('compiled board unavailable')
        original = Fdt(dtb.read_bytes())
        check(original.blob, combined=True)
        port = '/soc@0/pcie@1c00000/pcie@0'
        for pin, polarity in ((104, 0), (103, 1)):
            tree = copy.deepcopy(original)
            phandle, _, _ = struct.unpack('>III', tree.nodes[port]['wake-gpios'])
            tree.nodes[port]['wake-gpios'] = struct.pack('>III', phandle, pin, polarity)
            with self.assertRaisesRegex(ValueError, 'reset/wake'):
                check(tree.to_blob(), combined=True)
        tree = copy.deepcopy(original)
        wake, = [v for k, v in tree.nodes.items() if 'dodge-pcie0-state/' in k and v.get('pins') == b'gpio104\0']
        del wake['bias-pull-up']
        wake['bias-pull-down'] = b''
        with self.assertRaisesRegex(ValueError, 'electrical'):
            check(tree.to_blob(), combined=True)

    def test_actual_pci_core_polarity_and_error_cleanup(self):
        archive = ROOT / 'out/oneplus13-74-check/linux-7.4.tar.xz'
        if not archive.is_file():
            self.skipTest('verified upstream archive unavailable')
        with tarfile.open(archive) as tar:
            text = tar.extractfile('linux-7.4/drivers/pci/of.c').read().decode()
        function = importlib.import_module('check-display').extract_function(text, 'static void pci_configure_wake_irq(')
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / 'wake'
            code = (ROOT / 'tests/pcie_wake.c').read_text().replace('/* ACTUAL FUNCTION */', function)
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined',
                            '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', exe],
                           input=code, text=True, check=True)
            subprocess.run([exe], check=True, timeout=10)
