#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute production C paths with host-side kernel and bus doubles."""
from pathlib import Path
import subprocess
import sys
import tempfile

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[1]
BOARD = ROOT / 'devices/oneplus13'


def part(code, first, end):
    start = code.index(first)
    return code[start:code.index(end, start)]


def run(src=None):
    def driver(name, patch):
        if src:
            return (src / 'drivers/input/misc' / (name + '.c')).read_text()
        data = (BOARD / 'kernel-patches-7.4' / patch).read_text()
        body = data.split('+++ b/drivers/input/misc/' + name + '.c\n')[1]
        return ''.join(line[1:] for line in body.splitlines(True) if line.startswith('+'))

    hap = driver('qcom-spmi-haptics', '30-qcom-spmi-haptics.patch')
    touch = ((src / 'drivers/input/touchscreen' if src else BOARD / 'kernel') /
             'synaptics-dodge/dodge-s3910-spi.c').read_text()
    ir = ((src / 'drivers/media/rc' if src else TOOLS / 'infrared-draft') /
          'ir-dodge-spi.c').read_text()
    cases = {
        'haptics': (part(hap, '#define HAP_CFG', 'static DEFINE_SIMPLE_DEV_PM_OPS') +
                    part(hap, 'static void hap_shutdown', '/* ABL replaces')),
        'lpwg': (part(touch, 'static int dodge_gesture_mode', 'static int dodge_configure') +
                 part(touch, 'static void dodge_gesture_event', 'static void dodge_read_event') +
                 part(touch, 'static irqreturn_t dodge_irq', 'static int dodge_input_setup') +
                 part(touch, 'static bool dodge_mask', 'static int dodge_start(') +
                 part(touch, 'static int dodge_set_state', 'static void dodge_start_work') +
                 part(touch, 'static int dodge_suspend', 'static DEFINE_SIMPLE_DEV_PM_OPS')),
        'infrared': part(ir, '#define DODGE_IR_SPI_HZ', 'static void dodge_ir_release'),
    }
    with tempfile.TemporaryDirectory() as td:
        for name, code in cases.items():
            template = (ROOT / 'tests' / ('batch2_' + name + '.c')).read_text()
            exe = Path(td) / name
            subprocess.run(['cc', '-Wall', '-Werror', '-std=gnu11', '-fsanitize=undefined',
                            '-fno-sanitize-recover=all', '-I', str(ROOT / 'tests'),
                            '-x', 'c', '-', '-o', exe], check=True, text=True,
                           input=template.replace('/* DRIVER */', code))
            subprocess.run([exe], check=True)


if __name__ == '__main__':
    run(Path(sys.argv[1]))
