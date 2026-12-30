#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise Linux WCD MBHC DT parsing and WCD939x programming with mock registers."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile


def check(kernel, dtb=None):
    codecs = kernel / 'sound/soc/codecs'
    parser = (codecs / 'wcd-mbhc-v2.c').read_text()
    parser = parser[parser.index('int wcd_dt_parse_mbhc_data('):parser.index('EXPORT_SYMBOL(wcd_dt_parse_mbhc_data)')]
    codec = (codecs / 'wcd939x.c').read_text()
    start = codec.index('static void wcd939x_mbhc_program_btn_thr(')
    convert = codec[start:codec.index('\n}', start) + 2]
    header = (codecs / 'wcd939x.h').read_text()
    if not re.search(r'#define\s+WCD939X_MBHC_BTN0_VTH\s+GENMASK\(7, 2\)', header):
        raise ValueError('Unexpected WCD939x register layout')
    if dtb:
        cells = subprocess.check_output(
            ['fdtget', '-tu', dtb, '/audio-codec', 'qcom,mbhc-buttons-vthreshold-microvolt'],
            text=True)
        values = [int(v) for v in cells.split()]
        if values != [130000, 131000, 253000, 425000, 426000, 426000, 426000, 426000]:
            raise ValueError('Unexpected PJZ110 MBHC button calibration')
    harness = Path(__file__).with_name('test-wcd-mbhc.c').read_text()
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / 'test'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Werror', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', binary],
                       input=harness.replace('/* PARSE */', parser).replace('/* PROGRAM */', convert),
                       text=True, check=True)
        subprocess.run([binary], check=True)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path)
    cli.add_argument('--dtb', type=Path)
    args = cli.parse_args()
    check(args.source, args.dtb)
