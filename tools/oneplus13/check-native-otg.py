#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-execute the patched GLINK transfer, native policy, events and PDR paths."""
import importlib
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    extract = importlib.import_module('check-display').extract_function
    directory = src / 'drivers/power/supply'
    batt = (directory / 'qcom_battmgr.c').read_text()
    common = (directory / 'oneplus13-otg-kernel.h').read_text()
    ucsi = src / 'drivers/usb/typec/ucsi'
    core = (ucsi / 'ucsi.c').read_text()
    glink = (ucsi / 'ucsi_glink.c').read_text()
    for sig, before in [('static void ucsi_handle_connector_change(', 'ucsi_partner_change(con);'),
                        ('static int ucsi_register_port(', 'usb_role_switch_set_role('),
                        ('static void ucsi_unregister_port(', 'ucsi_unregister_partner(con);')]:
        fn = extract(core, sig)
        if fn.index('ucsi_roles_changed(con);') < fn.index(before):
            raise ValueError('Premature role publication')
    change = extract(core, 'static void ucsi_handle_connector_change(')
    if change.index('ucsi_roles_changed(con);') < max(change.rindex('typec_set_pwr_role('),
                                                     change.rindex('ucsi_partner_change(')):
        raise ValueError('Role notification precedes the last change')
    if 'oneplus13_otg_auto_store' in batt or 'dev_attr_oneplus13_otg_auto' in batt:
        raise ValueError('Competing automatic owner')
    if '.shutdown = qcom_battmgr_shutdown' not in batt:
        raise ValueError('No shutdown handler')
    headers = (src / 'include/linux/power_supply.h').read_text()
    enum = headers.split('enum power_supply_usb_type {', 1)[1].split('};', 1)[0]
    usb = batt.split('case USB_ADAP_TYPE:', 1)[1].split('break;', 1)[0]
    mask = batt.split('struct power_supply_desc sm8350_usb_psy_desc = {', 1)[1].split(
        '.usb_types = ', 1)[1].split(',', 1)[0]
    nt = extract(batt, 'static void qcom_battmgr_notification(')
    nt = nt[nt.index('if (battmgr->op13_gauge)'):nt.index('case NOTIF_BAT_INFO:')]
    defs = '\n'.join(line for line in batt.splitlines()
                     if line.startswith('#define OP13_') and line.split()[1] in nt)
    io = batt[batt.index('static int op13_otg_supply_transport_healthy('):
              batt.index('#include "oneplus13-otg-native.h"')]
    callback = extract(batt, 'static void qcom_battmgr_sm8350_callback(')
    default = callback[callback.rindex('default:'):]
    if 'return;' not in default.split('out_complete:')[0]:
        raise ValueError('Unknown GLINK message can complete a battery request')
    harness = Path(__file__).with_name('test-native-otg.c').read_text()
    for label, code in {
        'CHECKED': extract((src / 'drivers/soc/qcom/pmic_glink.c').read_text(),
                           'int pmic_glink_send_checked('),
        'DRIVER': '\n'.join([extract(common, 'static int op13_otg_transfer('),
                             extract(common, 'static void op13_otg_awake_release('), io]),
        'CALLBACK': extract(batt, 'static void qcom_battmgr_callback('),
        'SHUTDOWN': extract(batt, 'static void qcom_battmgr_shutdown('),
        'PDR': extract(batt, 'static void qcom_battmgr_pdr_notify('),
        'ROLE': extract(glink, 'static void pmic_glink_ucsi_roles_changed('),
        'NOTIFY': nt, 'DEFS': defs, 'ADAPTER': usb, 'TYPES': enum, 'MASK': mask,
    }.items():
        harness = harness.replace(f'/* {label} */', code)
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / 'native'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=address,undefined',
                        '-fno-sanitize-recover=all', '-I', directory, '-x', 'c', '-', '-o', exe],
                       input=harness, text=True, check=True)
        subprocess.run([exe], check=True)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
