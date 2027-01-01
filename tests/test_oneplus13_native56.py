# SPDX-License-Identifier: GPL-2.0-only
import contextlib
import importlib
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/oneplus13'))
check = importlib.import_module('check-native56')

class Native56Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = ROOT / 'out/oneplus13-7.4/current'
        if not p.exists():
            raise unittest.SkipTest('prepared source absent')
        cls.work = p.parent / p.read_text().strip()
        cls.source = cls.work / 'linux-7.4'

    def test_actual_hpd_and_pm_state_machines(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            check.check_c(self.source)
        self.assertIn('100 detects/HPDs', output.getvalue())
        self.assertIn('duplicate disconnect', output.getvalue())

    def mutate(self, file, old, new):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            for f in ['drivers/soc/qcom/pmic_glink_altmode.c', 'drivers/gpu/drm/msm/dp/dp_display.c']:
                p = target / f
                p.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.source / f, p)
            p = target / file
            text = p.read_text()
            self.assertIn(old, text)
            p.write_text(text.replace(old, new))
            with self.assertRaises((AssertionError, subprocess.CalledProcessError)), contextlib.redirect_stdout(io.StringIO()):
                check.check_c(target)

    def test_lost_disconnect_is_detected(self):
        self.mutate('drivers/soc/qcom/pmic_glink_altmode.c', 'alt_port->svid != USB_TYPEC_DP_SID && alt_port->hpd_connected', '0')

    def test_wrong_dp_bitmask_is_detected(self):
        self.mutate('drivers/soc/qcom/pmic_glink_altmode.c', 'DP_CONF_SET_PIN_ASSIGN(BIT(mode))', 'DP_CONF_SET_PIN_ASSIGN(mode)')

    def test_runtime_pm_leak_is_detected(self):
        self.mutate('drivers/gpu/drm/msm/dp/dp_display.c', 'if (was_plugged)\n\t\tpm_runtime_put_sync', 'if (false && was_plugged)\n\t\tpm_runtime_put_sync')

    def test_dtb_and_batched_config(self):
        with contextlib.redirect_stdout(io.StringIO()):
            check.check_board((self.work / 'obj/arch/arm64/boot/dts/qcom/sm8750-oneplus-dodge-combined.dtb').read_bytes(), (self.work / 'obj/.config').read_text())
