# SPDX-License-Identifier: GPL-2.0-only
"""A partial hardware log must retain gaps and distinct reset causes."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('pmic_pon_decode', ROOT / 'tools/oneplus13/pmic-pon-decode.py')
PON = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PON)


class Native50Tests(unittest.TestCase):
    def banks(self, first_index=0):
        banks = [bytearray(128), bytearray(128)]
        finish = (first_index + 58 * 4) % 234
        banks[0][5:8] = bytes([1, finish % 117 + 0x4b, finish // 117])
        return banks

    def put(self, banks, first, data):
        for offset, value in enumerate(data):
            bank, index = divmod((first + offset) % 234, 117)
            banks[bank][index + 11] = value

    def test_split_entry_across_bank_boundary(self):
        banks = self.banks(116)
        self.put(banks, 116, [4, 6, 0, 0x84])
        result = PON.decode(banks)
        self.assertTrue(result['capture_complete'])
        self.assertEqual(result['entries'][0]['reset_trigger'], 'PS_HOLD')

    def test_split_entry_across_ring_end(self):
        banks = self.banks(233)
        self.put(banks, 233, [4, 7, 0, 7])
        self.assertEqual(PON.decode(banks)['entries'][0]['reset_type'], 'HARD_RESET')

    def test_missing_bytes_remain_unknown(self):
        banks = self.banks(52)
        self.put(banks, 52, [4, 6, 0, 0x84])
        result = PON.decode([bank[:64] for bank in banks])
        self.assertEqual(result['entries'][0]['bytes'], [4, None, None, None])
        self.assertNotIn('reset_trigger', result['entries'][0])
        self.assertFalse(result['capture_complete'])

    def test_pmic_watchdog_and_pshold_are_distinct(self):
        banks = self.banks()
        self.put(banks, 0, [4, 6, 0, 0x83, 4, 6, 0, 0x84, 4, 7, 0, 7])
        entries = PON.decode(banks)['entries']
        self.assertEqual(entries[0]['reset_trigger'], 'PMIC_WATCHDOG_S2')
        self.assertEqual(entries[1]['reset_trigger'], 'PS_HOLD')
        self.assertEqual(entries[2]['reset_type'], 'HARD_RESET')

    def test_invalid_metadata_is_rejected(self):
        for values in ([1, 0x40, 0], [1, 0xc0, 0], [1, 0x60, 2], [2, 0x60, 0]):
            with self.subTest(values=values):
                banks = self.banks()
                banks[0][5:8] = bytes(values)
                with self.assertRaises(ValueError):
                    PON.decode(banks)

    def test_transport_diagnostics_are_rejected(self):
        banks = self.banks()
        banks[0].extend(b'64+0 records in')
        with self.assertRaises(ValueError):
            PON.decode(banks)
