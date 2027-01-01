#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile the actual Type-C, MBHC and USBSS paths with mock hardware."""
from importlib import import_module
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    extract = import_module('check-display').extract_function
    codec = (src / 'sound/soc/codecs/wcd939x.c').read_text()
    mbhc = (src / 'sound/soc/codecs/wcd-mbhc-v2.c').read_text()
    mux = (src / 'drivers/usb/typec/mux/wcd939x-usbss.c').read_text()
    alt = (src / 'include/linux/usb/typec_altmode.h').read_text()
    dp = (src / 'include/linux/usb/typec_dp.h').read_text()
    code = Path(__file__).with_name('test-wcd-typec.c').read_text()
    enums = []
    for source, start in [(alt, 'TYPEC_STATE_SAFE,'), (alt, 'TYPEC_MODE_USB2 ='),
                          (dp, 'TYPEC_DP_STATE_A =')]:
        enum = source[source.index(start):].split('};', 1)[0]
        enums.append('enum { ' + enum + '};')
    code = code.replace('/* ENUMS */', '\n'.join(enums))
    code = code.replace('/* FUNCTIONS */', '\n'.join([
        extract(mbhc, 'int wcd_mbhc_typec_report_plug('),
        extract(mbhc, 'int wcd_mbhc_typec_report_unplug('),
        extract(codec, 'static int wcd939x_codec_set_jack('),
        extract(codec, 'static int wcd939x_typec_mux_set('),
        mux[mux.index('#define WCD_USBSS_PMP_OUT1'):mux.index('struct wcd939x_usbss {')],
        mux[mux.index('static const struct {'):mux.index('static int wcd939x_usbss_set(')],
        extract(mux, 'static int wcd939x_usbss_set('),
        extract(mux, 'static int wcd939x_usbss_mux_set('),
    ]))
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'typec'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', exe],
                       input=code, text=True, check=True)
        subprocess.run([exe], check=True)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
