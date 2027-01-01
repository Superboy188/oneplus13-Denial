#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute actual DP state/PM code and inspect the native56 DT/config contract."""
import argparse
import importlib
import re
from pathlib import Path
from stock import Fdt, cells
ext = importlib.import_module('check-display').extract_function
c_run = importlib.import_module('check-native55').c_run
ROOT = Path(__file__).resolve().parents[2]

def check_c(source):
    alt = (source / "drivers/soc/qcom/pmic_glink_altmode.c").read_text()
    port = re.search(r"struct pmic_glink_altmode_port \{.*?^\};", alt, re.S | re.M)[0]
    assert "bool hpd_connected;" in port
    for template, path, names in [
        ('dp_hpd.c', 'drivers/soc/qcom/pmic_glink_altmode.c',
         ['static int pmic_glink_altmode_enable_dp(', 'static void pmic_glink_altmode_worker(']),
        ('dp_oob_pm.c', 'drivers/gpu/drm/msm/dp/dp_display.c',
         ['static int msm_dp_hpd_plug_handle(', 'enum drm_connector_status msm_dp_bridge_detect(']),
    ]:
        text = (source / path).read_text()
        code = (ROOT / 'tests' / template).read_text().replace('/* ACTUAL_FUNCTIONS */', '\n'.join(ext(text, name) for name in names))
        print(c_run(code), end='')

def check_board(blob, config):
    dt = Fdt(blob)
    rtc = dt.nodes['/soc@0/spmi@c400000/pmic@0/rtc@6100']
    assert 'allow-set-time' not in rtc
    assert 'nvmem-cells' not in rtc and 'nvmem-cell-names' not in rtc
    dp = '/soc@0/display-subsystem@ae00000/displayport-controller@af54000'
    assert dt.nodes[dp]['status'] == b'okay\0'
    link = '/sound/displayport-0-dai-link'
    assert dt.nodes[link]['convert-sample-format'] == b's24_le\0'
    assert dt.nodes[link + '/codec']['sound-dai'] == dt.nodes[dp]['phandle']
    assert cells(dt.nodes[link + '/cpu']['sound-dai'])[-1] == 104 # DISPLAY_PORT_RX_0
    lines = set(config.splitlines())
    for option in ['USB_UAS=m', 'EXFAT_FS=m', 'NTFS3_FS=m', 'NTFS3_LZX_XPRESS=y', 'NTFS3_FS_POSIX_ACL=y', 'ISO9660_FS=m', 'JOLIET=y', 'ZISOFS=y', 'UDF_FS=m', 'NLS_CODEPAGE_936=m', 'NLS_UTF8=y', 'VIDEO_QCOM_IRIS=m']:
        assert 'CONFIG_' + option in lines, option
    assert 'CONFIG_PM_TRACE_RTC=y' not in lines
    assert not any(x.startswith('CONFIG_GUNYAH=') for x in lines)
    print('PASS RTC read/alarm only without unverified SDAM; native DP audio; storage config; Gunyah deferred by owner')

def run(source, dtb=None, config=None):
    check_c(source)
    if dtb is not None:
        check_board(dtb.read_bytes(), config.read_text())

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('dtb', type=Path, nargs='?')
    p.add_argument('config', type=Path, nargs='?')
    a = p.parse_args()
    run(a.source, a.dtb, a.config)
