# SPDX-License-Identifier: GPL-2.0-only
"""Batch 1 board data and kernel integration contracts."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools/oneplus13'
BOARD = ROOT / 'devices/oneplus13'
PATCHES = BOARD / 'kernel-patches-7.4'


class BatchOne(unittest.TestCase):
    def test_speakers_start_connected(self):
        source = (Path(__file__).resolve().parents[1] /
                  'tools/oneplus13/audio-draft/aw88461.c').read_text()
        self.assertIn('SOC_DAPM_SINGLE("Switch", SND_SOC_NOPM, 0, 1, 1)', source)
        self.assertIn('SND_SOC_DAPM_SWITCH("Output", SND_SOC_NOPM, 0, 0, &aw88461_switch)', source)

    def test_real_acf_and_power_transitions(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, '-B', TOOLS / 'audio-draft/check.py',
                            '--output', tmp], check=True, stdout=subprocess.PIPE)

    def test_exclusive_receiver_route(self):
        text = (BOARD / 'audio/HiFi.conf').read_text()
        speaker, ear = text.split('SectionDevice."Speaker"')[1].split('SectionDevice."Earpiece"')
        ear = ear.split('If.wcd')[0]
        self.assertIn('ConflictingDevice [ "Earpiece" ]', speaker)
        self.assertIn('ConflictingDevice [ "Speaker" ]', ear)
        self.assertNotIn('Music', ear)
        enable, disable = ear.split('DisableSequence')
        commands = re.findall(r"cset \"name='([^']+)' (\w+)\"", enable)
        self.assertEqual(commands, [('Amp1 Output Switch', '0'), ('Amp1 Playback Volume', '0'),
                                    ('Amp0 Output Switch', '0'), ('Amp0 Playback Volume', '0'),
                                    ('Amp0 Profile', 'Receiver'), ('Amp0 Playback Volume', '1023'),
                                    ('Amp0 Output Switch', '1')])
        self.assertIn("name='Amp0 Output Switch' 0", disable)
        for n in (0, 1):
            self.assertLess(speaker.index(f"Amp{n} Output Switch' 0"), speaker.index("Amp0 Profile' Music"))
            self.assertLess(speaker.index("Amp0 Profile' Music"), speaker.index(f"Amp{n} Output Switch' 1"))

    def test_native_owner_does_not_start_legacy_service(self):
        boot = (TOOLS / 'build-ram-7.4.py').read_text()
        legacy = (BOARD / 'desktop/oneplus13-auto-otg.service').read_text()
        self.assertIn('qcom_battmgr.oneplus13_otg_native=1', boot)
        self.assertNotIn('qcom_battmgr.oneplus13_otg_auto=1', boot)
        self.assertNotIn('usr/libexec/oneplus13-auto-otg.py', boot)
        self.assertIn('ConditionKernelCommandLine=qcom_battmgr.oneplus13_otg_auto=1', legacy)

    def test_gmu_binding_after_initialization_preserves_votes(self):
        series = (PATCHES / 'series').read_text()
        patch = (PATCHES / '26-sm8750-gmu-pcie.patch').read_text()
        self.assertLess(series.index('04-platform.patch'), series.index('26-sm8750-gmu-pcie.patch'))
        self.assertLess(patch.index('gmu->initialized = true;'), patch.index('ret = a6xx_gmu_bind('))
        self.assertIn('device_bind_driver(dev)', patch)
        self.assertIn('device_release_driver(gmu->dev)', patch)
        self.assertNotIn('rpmhpd.c', patch)
        self.assertNotIn('CONFIG_CORESIGHT_TNOC=m', (PATCHES / 'peripherals.config').read_text())
