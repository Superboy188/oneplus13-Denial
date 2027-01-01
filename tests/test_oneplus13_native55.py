# SPDX-License-Identifier: GPL-2.0-only
"""Run the actual five-fix C checks and meaningful negative controls."""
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
check = importlib.import_module('check-native55')


class Native55Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        current = ROOT / 'out/oneplus13-7.4/current'
        if not current.is_file():
            raise unittest.SkipTest('prepared Linux 7.4 source absent')
        cls.source = current.parent / current.read_text().strip() / 'linux-7.4'

    def test_actual_five_fix_checks(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            check.run(self.source)
        for label in ['banks=4', 'banks=8', 'actual SoCCP', 'actual GLINK', 'actual RPMh', 'two GDSCs']:
            self.assertIn(label, out.getvalue())

    def mutated(self, name, old, new):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)
            paths = ['drivers/soc/qcom/llcc-qcom.c', 'include/linux/soc/qcom/llcc-qcom.h',
                     'drivers/remoteproc/qcom_q6v5_pas.c', 'drivers/soc/qcom/pmic_glink.c',
                     'drivers/usb/typec/ucsi/ucsi_glink.c', 'drivers/regulator/qcom-rpmh-regulator.c',
                     'drivers/clk/qcom/gcc-sm8750.c']
            for path in paths:
                target = src / path
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.source / path, target)
            p = src / name
            self.assertIn(old, p.read_text())
            p.write_text(p.read_text().replace(old, new))
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises((AssertionError, subprocess.CalledProcessError)):
                check.run(src)

    def test_d3_unvote_error_cannot_clear_vote(self):
        self.mutated('drivers/remoteproc/qcom_q6v5_pas.c', 'if (ret) {\n\t\tdev_warn(pas->dev, "failed to drop boot bus vote', 'if (ret == 1234567) {\n\t\tdev_warn(pas->dev, "failed to drop boot bus vote')

    def test_regulator_mode_overwrite_rejected(self):
        self.mutated('drivers/regulator/qcom-rpmh-regulator.c', 'vreg->mode != REGULATOR_MODE_INVALID', '0')

    def test_usb_poweroff_rejected(self):
        self.mutated('drivers/clk/qcom/gcc-sm8750.c', '.pwrsts = PWRSTS_RET_ON,', '.pwrsts = PWRSTS_OFF_ON,')
