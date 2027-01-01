# SPDX-License-Identifier: GPL-2.0-only
import importlib
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/oneplus13'))
class Native48Tests(unittest.TestCase):
    def test_actual_rsc_error_paths(self):
        build=ROOT/'out/oneplus13-7.4'
        if not (build/'current').is_file():self.skipTest('prepared kernel absent')
        importlib.import_module('check-rpmh-rsc').check(build/(build/'current').read_text().strip()/'linux-7.4')
