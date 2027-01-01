#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute the actual BAM late/early sleep callbacks with clock/PM failures."""
from importlib import import_module
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    extract = import_module('check-display').extract_function
    text = (src / 'drivers/dma/qcom/bam_dma.c').read_text()
    funcs = '\n'.join(extract(text, sig) for sig in (
        'static int __maybe_unused bam_dma_suspend(',
        'static int __maybe_unused bam_dma_resume('))
    code = (Path(__file__).resolve().parents[2] / 'tests/bam_pm.c').read_text()
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'bam-pm'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror',
                        '-fsanitize=undefined', '-fno-sanitize-recover=all',
                        '-x', 'c', '-', '-o', exe],
                       input=code.replace('/* FUNCTIONS */', funcs), text=True, check=True)
        subprocess.run([exe], check=True, timeout=10)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
