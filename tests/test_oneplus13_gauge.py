# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VIEW = runpy.run_path(str(ROOT / 'devices/oneplus13/arch/battery-details.py'))


class GaugeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.d = Path(temp.name)
        for k, v in {'capacity': '97', 'status': 'Discharging', 'voltage_now': '4120000',
                     'temp': '294', 'current_now': '-415000'}.items():
            (self.d / k).write_text(v)

    def pack(self, cycles, soh):
        (self.d / 'cycle_count').write_text(str(cycles))
        (self.d / 'state_of_health').write_text(str(soh))
        return VIEW['read_pack'](self.d)

    def test_do_not_infer_health_or_multiply_cycles(self):
        data = self.pack(376, 91)
        self.assertEqual((data['cycles'], data['soh_percent']), (376, 91))
        self.assertEqual(VIEW['display'](data)[1:6], ['91%', '376 次', '29.4 °C', '4.120 V', '-415 mA'])

    def test_design_capacity_does_not_mask_or_replace_firmware_soh(self):
        (self.d / 'charge_full_design').write_text('6000000')
        (self.d / 'charge_full').write_text('2481000')
        self.assertEqual(VIEW['display'](self.pack(553, 97))[1:3], ['97%', '553 次'])
        (self.d / 'state_of_health').unlink()
        self.assertEqual(VIEW['display'](VIEW['read_pack'](self.d))[1], '—')

    def test_missing_and_invalid(self):
        for count, health in ((-1, -1), (65535, 0), ('', 'NaN'), ('bad', 101)):
            data = self.pack(count, health)
            self.assertIsNone(data['cycles'])
            self.assertIsNone(data['soh_percent'])
        self.assertEqual(self.pack(0, 100)['cycles'], 0)
        self.assertEqual(self.pack(5, 93)['cycles'], 5)
        (self.d / 'cycle_count').unlink()
        self.assertIsNone(VIEW['read_pack'](self.d)['cycles'])
