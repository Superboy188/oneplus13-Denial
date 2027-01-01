# SPDX-License-Identifier: GPL-2.0-only
"""Exercise actual LLCC register writes and reject the unfixed island table."""
import importlib
from pathlib import Path
import sys
import tarfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/oneplus13'))
check = importlib.import_module('check-llcc-island')


class Native54Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        archive = ROOT / 'out/oneplus13-74-check/linux-7.4.tar.xz'
        if not archive.is_file():
            raise unittest.SkipTest('Linux 7.4 archive absent')
        with tarfile.open(archive) as stream:
            cls.source, cls.ids = [stream.extractfile('linux-7.4/' + p).read().decode() for p in (
                'drivers/soc/qcom/llcc-qcom.c', 'include/linux/soc/qcom/llcc-qcom.h')]
        start = cls.source.index('.usecase_id = LLCC_ISLAND1,', cls.source.index('sm8750_data[]'))
        end = cls.source.index('},', start)
        cls.fixed = cls.source[:start] + cls.source[start:end].replace('.bonus_ways', '.res_ways') + cls.source[end:]

    def test_actual_c_4_and_8_banks_and_all_write_failures(self):
        output = check.run(self.fixed, self.ids)
        self.assertIn('banks=4', output)
        self.assertIn('banks=8', output)
        self.assertEqual(output.count('14 error exits'), 2)

    def test_unfixed_bonus_and_wrong_reservation_rejected(self):
        for source in (self.source, self.fixed.replace('.res_ways = 0x7fffffff,', '.res_ways = 0x7ffffffe,')):
            with self.assertRaises(ValueError):
                check.run(source, self.ids)
