#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the kernel GDSC vote path against failing regmap, ICC and supply calls."""
from importlib import import_module
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    extract = import_module('check-display').extract_function
    gdsc = (src / 'drivers/clk/qcom/gdsc.c').read_text()
    code = (Path(__file__).resolve().parents[2] / 'tests/gdsc_collapse.c').read_text()
    code = code.replace("/* FUNCTIONS */", "\n".join([
        extract(gdsc, 'static int gdsc_update_collapse_bit('),
        extract(gdsc, 'static int gdsc_toggle_logic('),
    ]))
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'gdsc-collapse'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', exe],
                       input=code, text=True, check=True)
        subprocess.run([exe], check=True, timeout=10)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
