#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute actual SoCCP/GLINK/regulator C and validate the full SM8750 table."""
import argparse
import importlib
from pathlib import Path
import re
import subprocess
import tempfile

extract = importlib.import_module('check-display').extract_function


def c_run(code):
    with tempfile.TemporaryDirectory(prefix='native55-') as tmp:
        p = Path(tmp)
        (p / 'test.c').write_text(code)
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', str(p / 'test.c'), '-o', str(p / 'test')], check=True)
        return subprocess.check_output([str(p / 'test')], text=True)


def run(src):
    llcc = (src / 'drivers/soc/qcom/llcc-qcom.c').read_text()
    table = re.search(r'sm8750_data\[\] = \{.*?^\};', llcc, re.S | re.M)[0]
    for name in ['LLCC_CAMOFE', 'LLCC_CAMRTIP', 'LLCC_CAMSRTIP', 'LLCC_CAMRTRF', 'LLCC_CAMSRTRF']:
        chunk = re.search(r'\.usecase_id = ' + name + r',.*?(?=\},)', table, re.S)[0]
        assert '.ovcap_en = true,' in chunk and '.ovcap_prio' not in chunk, name
        if name == 'LLCC_CAMRTRF':
            assert '.priority = 3,' in chunk
    print(importlib.import_module('check-llcc-island').run(llcc,
          (src / 'include/linux/soc/qcom/llcc-qcom.h').read_text()), end='')
    tests = Path(__file__).resolve().parents[2] / 'tests'
    soccp = (src / 'drivers/remoteproc/qcom_q6v5_pas.c').read_text()
    template = (tests / 'soccp_d3.c').read_text()
    print(c_run(template.replace('/* ACTUAL_RELEASE */', extract(soccp, 'static bool qcom_pas_boot_vote_release('))), end='')
    glink = (src / 'drivers/soc/qcom/pmic_glink.c').read_text()
    funcs = ['static bool pmic_glink_is_wakeup_event(', 'static void pmic_glink_dispatch(',
             'static void pmic_glink_add_notification(', 'static int pmic_glink_rpmsg_callback(',
             'static void pmic_glink_update_state(', 'static void pmic_glink_notify_state(',
             'static void pmic_glink_deliver_work(', 'static void pmic_glink_release_events(']
    template = (tests / 'pmic_glink_queue.c').read_text()
    print(c_run(template.replace('/* ACTUAL_FUNCTIONS */', '\n'.join(extract(glink, f) for f in funcs))), end='')
    assert 'queue_work(system_freezable_wq, &pg->deliver_work)' in glink
    ucsi = (src / 'drivers/usb/typec/ucsi/ucsi_glink.c').read_text()
    assert 'devm_device_init_wakeup(dev)' in ucsi
    regulator = (src / 'drivers/regulator/qcom-rpmh-regulator.c').read_text()
    probe = extract(regulator, 'static int rpmh_regulator_probe(')
    template = (tests / 'rpmh_initial_mode.c').read_text()
    print(c_run(template.replace('/* ACTUAL_PROBE */', probe)), end='')
    gcc = (src / 'drivers/clk/qcom/gcc-sm8750.c').read_text()
    for name in ['gcc_usb30_prim_gdsc', 'gcc_usb3_phy_gdsc']:
        chunk = re.search('static struct gdsc ' + name + r' = \{.*?^\};', gcc, re.S | re.M)[0]
        assert '.pwrsts = PWRSTS_RET_ON,' in chunk
    print('PASS USB two GDSCs retention, UCSI wakeup, GLINK freezable queue')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel_source', type=Path)
    run(parser.parse_args().kernel_source)
