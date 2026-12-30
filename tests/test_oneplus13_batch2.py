# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools/oneplus13'
BOARD = ROOT / 'devices/oneplus13'


class Batch2(unittest.TestCase):
    def test_host_fault_injection(self):
        runpy.run_path(str(TOOLS / 'check-batch2.py'))['run']()

    def test_touch_wake_policy(self):
        src = (BOARD / 'kernel/synaptics-dodge/dodge-s3910-spi.c').read_text()
        probe = src.split('static int dodge_probe(')[1]
        self.assertLess(probe.index('device_init_wakeup(dev, true)'),
                        probe.index('device_set_wakeup_enable(dev, false)'))
        self.assertIn('input_set_capability(t->input, EV_KEY, KEY_WAKEUP)', src)
        self.assertIn('wakeup-source;', (BOARD / 'sm8750-oneplus-dodge-touch.dtsi').read_text())

    def test_motor_is_offline(self):
        tree = (BOARD / 'kernel-patches-7.4/combined.dtsi').read_text()
        node = tree.split('hv-haptics@f000 {')[1].split('};')[0]
        self.assertIn('#define DODGE_HAPTICS_STATUS "disabled"', tree)
        self.assertEqual(tree.count('status = DODGE_HAPTICS_STATUS;'), 2)
        self.assertIn('status = DODGE_HAPTICS_STATUS;', node)
        self.assertIn('qcom,vmax-microvolt = <2400000>;', node)
        self.assertIn('nvmem = <&hap_cfg_sdam>;', node)
        self.assertIn('read-only;', tree.split('nvram@9d00 {')[1].split('};')[0])
        patch = (BOARD / 'kernel-patches-7.4/30-qcom-spmi-haptics.patch').read_text()
        self.assertNotIn('nvmem_device_write', patch)
        self.assertNotIn('nvmem_cell_write', patch)
        self.assertNotIn('0xf200', node)

    def test_nfc_autoload(self):
        self.assertFalse((BOARD / 'nfc/oneplus13-nfc.service').exists())
        self.assertNotIn('oneplus13-nfc.service', (TOOLS / 'package-source-local.py').read_text())
        nfc = (BOARD / 'kernel-patches-7.4/combined.dtsi').read_text().split('nfc@28 {')[1].split('};')[0]
        self.assertIn('wakeup-source;', nfc)
        self.assertNotIn('174', nfc)
