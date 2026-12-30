# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('batch3', ROOT / 'tools/oneplus13/check-batch3.py')
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)


class Batch3(unittest.TestCase):
    def test_radio_config_required(self):
        for missing in check.REQUIRED:
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                check.config_check('\n'.join(x for x in check.REQUIRED if x != missing))

    def test_wcn_board_ap_is_not_inherited_from_another_radio(self):
        source = (check.PATCHES / '02-wcn7860.patch').read_text()
        board = source.split('.hw_rev = ATH12K_HW_WCN7860_HW20,')[1].split('.acpi_guid')[0]
        self.assertIn('BIT(NL80211_IFTYPE_AP)', board)
        self.assertIn('BIT(NL80211_IFTYPE_STATION)', board)
        self.assertIn('.supports_suspend = true', board)

    def test_preroll_is_ambiguous_after_vb2(self):
        for pts in (-1, -500000, -999999):
            raw = pts & 0xffffffff
            self.assertEqual(raw - pts, 2**32)
            sec, usec = divmod(raw, 1000000)
            self.assertEqual(sec * 1000000 + usec, raw)
            self.assertGreater(sec, 0)

    def test_full_width_panel_roi_alignment(self):
        # Stock WQHD profile, vertical half-open bounds. This is an offline
        # feasibility check, never an instruction to program a panel window.
        for y in range(3168):
            lo = y // 22 * 22
            hi = (y + 22) // 22 * 22
            self.assertTrue(0 <= lo <= y < hi <= 3168)
            self.assertEqual(hi - lo, 22)
            self.assertEqual(1440 * (hi - lo), 2 * 720 * 22)

    def test_odm_ssc_wiring(self):
        config = ROOT / 'out/port74/stock17/odm/sensor/config'
        if not config.exists():
            self.skipTest('Local stock ODM extract unavailable')
        listed = (config / 'json_list').read_text().splitlines()
        for suffix, key, address, irq in [('alsps', 'alsps_platform', 0x39, 95),
                                          ('cct_rear', 'cct_rear_platform', 0x59, 12)]:
            name = f'pakala_mtp_{suffix}.json'
            self.assertIn(name, listed)
            record = json.loads((config / name).read_text())
            self.assertIn('618', record['config']['soc_id'])
            attrs = record[key]['.config']
            for attr, value in [('bus_instance', 2), ('slave_config', address),
                                ('dri_irq_num', irq), ('max_bus_speed_khz', 400)]:
                self.assertEqual(int(attrs[attr]['data']), value)
            self.assertEqual(attrs['vdd_rail']['data'], '/pmic/client/sensor_vdd')
            self.assertEqual(attrs['vddio_rail']['data'], '/pmic/client/sensor_vddio')
        self.assertIn('pakala_mtp_alsps_hw_tcs3720.json', listed)

    def test_prepared_sources(self):
        work = ROOT / 'out/oneplus13-7.4'
        if not (work / 'current').exists():
            self.skipTest('Linux 7.4 component build unavailable')
        build = work / (work / 'current').read_text().strip()
        check.run(build / 'linux-7.4', build / 'obj/.config')
