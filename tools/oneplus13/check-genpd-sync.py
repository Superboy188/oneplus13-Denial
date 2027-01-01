#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute the real synchronous genpd resume path with failing power providers."""
from importlib import import_module
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    extract = import_module('check-display').extract_function
    core = (src / 'drivers/pmdomain/core.c').read_text()
    funcs = '\n'.join(extract(core, sig) for sig in (
        'static int genpd_sync_power_on(',
        'static int genpd_finish_resume(',
        'static void genpd_switch_state('))
    code = (Path(__file__).resolve().parents[2] / 'tests/genpd_sync.c').read_text()
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'genpd-sync'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror',
                        '-fsanitize=undefined', '-fno-sanitize-recover=all',
                        '-x', 'c', '-', '-o', exe],
                       input=code.replace('/* FUNCTIONS */', funcs), text=True, check=True)
        subprocess.run([exe], check=True, timeout=10)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
