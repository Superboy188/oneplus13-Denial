# SPDX-License-Identifier: GPL-2.0-only
import copy
import importlib
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/oneplus13'))
check=importlib.import_module('check-s2idle-routing')
from stock import Fdt
class Native45Tests(unittest.TestCase):
    def test_frozen_and_stock_wake_routes(self):
        for name in ('artifacts/sm8750-oneplus-dodge-combined.dtb','audit/stock-merged.dtb'):
            path=ROOT/'out/port74/native44'/name
            if not path.is_file():self.skipTest('frozen #44 evidence absent')
            self.assertEqual(check.inspect(path.read_bytes())['gic_intid'],778)
    def test_reject_wrong_parent_pin_polarity_mapping_and_state(self):
        path=ROOT/'out/port74/native44/artifacts/sm8750-oneplus-dodge-combined.dtb'
        if not path.is_file():self.skipTest('frozen #44 evidence absent')
        original=Fdt(path.read_bytes())
        for kind in ('pin','polarity','mapping','state','parent'):
            t=copy.deepcopy(original)
            b=t.nodes['/soc@0/spmi@c400000'];p=t.nodes['/soc@0/interrupt-controller@b220000']
            def mutate(node,key,index,value):
                data=bytearray(node[key]);data[index*4:index*4+4]=value.to_bytes(4,'big');node[key]=bytes(data)
            if kind=='pin':mutate(b,'interrupts-extended',1,2)
            if kind=='polarity':mutate(b,'interrupts-extended',2,8)
            if kind=='parent':mutate(b,'interrupts-extended',0,1)
            if kind=='mapping':mutate(p,'qcom,pdc-ranges',1,744)
            if kind=='state':mutate(t.nodes['/cpus/domain-idle-states/domain-sleep-0'],'arm,psci-suspend-param',0,0x40000000)
            with self.subTest(kind=kind),self.assertRaises((ValueError,AssertionError)):check.inspect(t.to_blob())
    def test_actual_pdc_decoder(self):
        build=ROOT/'out/oneplus13-7.4'
        if not (build/'current').is_file():self.skipTest('managed source absent')
        check.check(build/(build/'current').read_text().strip()/'linux-7.4')

    def test_saved_mask_review_rejects_partial_or_disabled_cpu(self):
        review=importlib.import_module('review-s2idle45').review
        rows=chr(10).join(f'cpu={i} entries=1 exits=1 state=0x200c354 frozen=1 enabled=00000002,00000000,00000000,00000000,00000000,00000000,00000000,00000000' for i in range(8))
        self.assertTrue(review(rows)['all_cpu_boundary_masks_valid'])
        self.assertFalse(review(rows.replace('cpu=7','cpu=6'))['all_cpu_boundary_masks_valid'])
        self.assertFalse(review(rows.replace('00000002','00000000',1))['all_cpu_boundary_masks_valid'])
        self.assertFalse(review(rows.replace('exits=1','exits=0',1))['all_cpu_boundary_masks_valid'])
        self.assertFalse(review(rows)['hardware_collapse_proven'])

    def test_psci_trace_format_requires_s2idle_yes(self):
        review=importlib.import_module('review-s2idle45').review
        line='psci_domain_idle_enter: cpu_id=7 state=0x200c354 is_s2idle=yes'
        self.assertTrue(review(line)['system_psci_state_seen'])
        self.assertFalse(review(line.replace('yes','no'))['system_psci_state_seen'])
