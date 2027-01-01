# SPDX-License-Identifier: GPL-2.0-only
"""Reject swapped USB rails; exercise actual regulator loads and ordering."""
import importlib
from pathlib import Path
import sys
import tarfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/oneplus13'))
from stock import Fdt
check = importlib.import_module('check-usb-supply-names')


class Native52Tests(unittest.TestCase):
    def fixture(self):
        source = ROOT / 'out/port74/native51/artifacts/sm8750-oneplus-dodge-combined.dtb'
        if not source.is_file():
            self.skipTest('native51 DT evidence absent')
        tree = Fdt(source.read_bytes())
        for supply, (name, _, _) in check.RAILS.items():
            rail, = [n for n in tree.nodes.values() if n.get('regulator-name') == name.encode() + b'\0']
            tree.nodes[check.PHY][supply + '-supply'] = rail['phandle']
        return tree

    def test_aligned_dt(self):
        self.assertEqual(check.inspect(self.fixture().to_blob()),
                         {k: v[0] for k, v in check.RAILS.items()})

    def test_swapped_and_aliased_rails_rejected(self):
        for alias in (False, True):
            tree = self.fixture()
            n = tree.nodes[check.PHY]
            a, b = n['vdda-phy-supply'], n['vdda-pll-supply']
            n['vdda-phy-supply'], n['vdda-pll-supply'] = b, b if alias else a
            with self.assertRaises(ValueError):
                check.inspect(tree.to_blob())

    def test_load_permission_and_voltage_rejected(self):
        for prop in ('regulator-allow-set-load', 'regulator-max-microvolt'):
            tree = self.fixture()
            n, = [n for n in tree.nodes.values() if n.get('regulator-name') == b'vreg_l2d_0p88\0']
            if prop == 'regulator-allow-set-load':
                del n[prop]
            else:
                n[prop] = (1200000).to_bytes(4, 'big')
            with self.assertRaises(ValueError):
                check.inspect(tree.to_blob())

    def test_actual_regulator_functions(self):
        archive = ROOT / 'out/oneplus13-74-check/linux-7.4.tar.xz'
        if not archive.is_file():
            self.skipTest('Linux 7.4 archive absent')
        with tarfile.open(archive) as stream:
            sources = [stream.extractfile('linux-7.4/' + p).read().decode() for p in (
                'drivers/phy/qualcomm/phy-qcom-qmp-combo.c',
                'drivers/regulator/qcom-rpmh-regulator.c', 'drivers/regulator/core.c')]
        self.assertIn('PASS USB actual C', check.run(*sources))
