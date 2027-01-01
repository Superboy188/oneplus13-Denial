# SPDX-License-Identifier: GPL-2.0-only
"""Wake-route audits must distinguish bootloader shadows from live devices."""
import copy
import importlib
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/oneplus13'))
from stock import Fdt
check=importlib.import_module('check-s2idle-routing')

class Native49Tests(unittest.TestCase):
    def fixture(self):
        p=ROOT/'out/port74/native48/artifacts/sm8750-oneplus-dodge-combined.dtb'
        if not p.is_file():self.skipTest('native48 DT evidence absent')
        return Fdt(p.read_bytes())

    def test_disabled_ancestor_excludes_enabled_shadow_rtc(self):
        t=self.fixture()
        rtc=next(n for n in t.nodes.values() if b'qcom,pmk8350-rtc' in n.get('compatible',b''))
        t.nodes['/shadow']={'status':b'disabled\0'}
        t.nodes['/shadow/bus']={'status':b'ok\0'}
        t.nodes['/shadow/bus/rtc']=copy.deepcopy(rtc)
        self.assertEqual(check.inspect(t.to_blob())['gic_intid'],778)
        t.nodes['/shadow']['status']=b'okay\0'
        with self.assertRaises(ValueError):check.inspect(t.to_blob())

    def test_disabled_real_rtc_does_not_pass_audit(self):
        t=self.fixture()
        path=next(p for p,n in t.nodes.items() if b'qcom,pmk8350-rtc' in n.get('compatible',b''))
        t.nodes[path]['status']=b'disabled\0'
        with self.assertRaises(ValueError):check.inspect(t.to_blob())
