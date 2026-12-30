#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the kernel's UCSI power supply getters against synthetic PD contracts."""
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    pd = (src / 'include/linux/usb/pd.h').read_text()
    ucsi = src / 'drivers/usb/typec/ucsi'
    psy = (ucsi / 'psy.c').read_text()
    core = (ucsi / 'ucsi.c').read_text()
    unregister = core.split('static void ucsi_unregister_partner(struct ucsi_connector *con)', 1)[1].split('}', 1)[0]
    if 'con->rdo = 0;' not in unregister or 'con->num_pdos = 0;' not in unregister:
        raise ValueError('UCSI disconnect retains a stale PD contract')
    proto = pd[pd.index('#define PDO_MAX_OBJECTS'):pd.index('/* Enter_USB Data Object */')]
    getters = psy[psy.index('static bool ucsi_psy_is_pps'):psy.index('static int ucsi_psy_get_charge_type')]
    types = psy[psy.index('enum ucsi_psy_online_states'):psy.index('static enum power_supply_property')]
    fixture = Path(__file__).with_name('test-ucsi-pps.c').read_text()
    code = fixture.replace('/* PD */', proto + types).replace('/* GETTERS */', getters)
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'test'
        subprocess.run(['gcc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined,address',
                        '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', exe],
                       input=code, text=True, check=True)
        subprocess.run([exe], check=True)
    print('UCSI fixed, PPS, AVS exclusion, missing capabilities and disconnect passed')


if __name__ == '__main__':
    check(Path(sys.argv[1]))
