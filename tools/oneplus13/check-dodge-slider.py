#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the kernel slider conversion and comparator code against synthetic samples."""
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    code = (src / 'drivers/input/misc/dodge-slider.c').read_text()
    abi = (src / 'include/uapi/linux/input-event-codes.h').read_text()
    defines = '\n'.join(line for line in abi.splitlines()
                        if line.startswith(('#define SND_PROFILE_', '#define ABS_SND_PROFILE')))
    registers = code[code.index('#define AK_ID'):code.index('struct dodge_slider {')]
    logic = code[code.index('static int dodge_profile'):code.index('static irqreturn_t dodge_irq')]
    harness = Path(__file__).with_name('test-dodge-slider.c').read_text()
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / 'test-slider'
        subprocess.run(['cc', '-Wall', '-Werror', '-std=c11', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', '-x', 'c', '-', '-lm', '-o', exe],
                       input=defines + '\n' + registers + harness.replace('/* DRIVER */', logic),
                       text=True, check=True)
        subprocess.run([exe], check=True)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
