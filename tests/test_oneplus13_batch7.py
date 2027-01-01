# SPDX-License-Identifier: MIT
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest

from tools.oneplus13 import replay_fusionlight as light

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / 'packaging/sensors/native'


class ListenerReady(unittest.TestCase):
    def test_init_notification(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'notify'
            subprocess.run(['cc', '-Wall', '-Werror', '-I', NATIVE / 'hexagonrpc/readiness',
                            '-xc', '-', '-o', exe], input='#include "notify-ready.h"\n'
                           'int main(void) { return notify_ready() != 0; }', text=True, check=True)

            def notify(path=None):
                env = {} if path is None else {'NOTIFY_SOCKET': path}
                return subprocess.run([exe], env=env).returncode

            self.assertEqual(notify(), 0)
            for path in ('', '@', 'relative', '/' + 'x' * 108, tmp + '/missing'):
                self.assertNotEqual(notify(path), 0)
            for path in (tmp + '/ready', '@op13-ready-' + str(os.getpid())):
                with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
                    s.bind(path.replace('@', '\0', 1) if path.startswith('@') else path)
                    s.settimeout(1)
                    self.assertEqual(notify(path), 0)
                    self.assertEqual(s.recv(256).splitlines()[0], b'READY=1')


class OpticalReplay(unittest.TestCase):
    def test_auxiliary_bands(self):
        # 100 lux: the first two regions hit the exponential ceiling.
        for main, adjusted in [(4, 24.405041928), (10, 30.405041928), (30, 52.5),
                               (60, 77.5), (95, 107)]:
            self.assertAlmostEqual(light.auxiliary_lux(main, 100), adjusted, places=6)
        self.assertEqual(light.auxiliary_lux(96, 200), 200)
        self.assertAlmostEqual(light.auxiliary_lux(96, 201), 130.65)
        self.assertEqual(light.auxiliary_lux(60, 3), 3)
        with self.assertRaises(ValueError):
            light.auxiliary_lux(float('nan'), 1)

    def test_panel(self):
        with tempfile.TemporaryDirectory() as tmp:
            panel = Path(tmp)
            values = dict(actual_brightness=914, brightness=914, max_brightness=3515, bl_power=0)
            for key, value in values.items():
                (panel / key).write_text(str(value))
            self.assertEqual(light.read_dbv(panel), 914)
            for key, value in dict(bl_power=4, brightness=915, max_brightness=4095).items():
                (panel / key).write_text(str(value))
                with self.assertRaises(ValueError):
                    light.read_dbv(panel)
                (panel / key).write_text(str(values[key]))

    def test_stock_profile(self):
        path = ROOT / 'out/port74/native32/stock-light/my_product/etc/fusionlight_profile/fusionlight_Main_1_3.json'
        if not path.is_file():
            self.skipTest('requires locally extracted 17.0.2.300 profile')
        p = light.read_profile(path)
        reg = {'wise_rgb_comp_scale': {f'comp{i}': {'C_comp': {k.lower(): row[k+'Golden']
               for k in 'RGBC'}} for i, row in enumerate(p['LightLeakageGolden'])}}

        def white(dbv):
            return light.leakage(p, reg, dbv, [255]*3, 100000000)

        self.assertEqual([white(d)[0] for d in [419, 420, 2451, 2452, 3515]], [0, 1, 6, 7, 7])
        # Independent scale check at white calibration points, not a lux accuracy bound.
        for i, dbv in enumerate([255, 599, 836, 1027, 1225, 1578, 2154, 3004, 3515]):
            for k, v in zip('RGBC', white(dbv)[1]):
                self.assertLess(abs(v / float(p['LightLeakageGolden'][i][k+'Golden']) - 1), .10)
        with self.assertRaises(ValueError):
            light.leakage(p, reg, 914, [], 0)
        with self.assertRaises(ValueError):
            light.replay(p, reg, 914, [255]*3, 0, [0]*4)
        for dbv in (352, 914, 3515):
            raw = [x+y for x, y in zip(white(dbv)[1], (1200, 1800, 1000, 4000))]
            sample = light.replay(p, reg, dbv, [255]*3, 100000000, raw)
            self.assertAlmostEqual(sample['linear_lux'], 1200*(-.03529812914) - 1800*.012495785951
                                   - 1000*.050192640935 + 4000*.045616086843)
