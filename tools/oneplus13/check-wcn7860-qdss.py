#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the WCN7860 firmware transfer against a synthetic QMI endpoint."""
import importlib
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    extract = importlib.import_module('check-display').extract_function
    ath = src / 'drivers/net/wireless/ath/ath12k'
    header = (ath / 'qmi.h').read_text()
    driver = (ath / 'qmi.c').read_text()
    body = extract(driver, 'static int ath12k_qmi_wcn7860_qdss(')
    load = extract(driver, 'int ath12k_qmi_event_load_bdf(')
    if not (load.index('ath12k_qmi_wlanfw_aux') < load.index('ATH12K_HW_WCN7860_HW20')
            < load.index('CNSS_QDSS_CFG_MISS_V01') < load.index('ath12k_qmi_wcn7860_qdss(')):
        raise ValueError('WCN7860 AUX/QDSS ordering')
    types = header[header.index('#define QMI_WLANFW_QDSS_DOWNLOAD_REQ_MSG'):
                   header.index('struct qmi_wlanfw_bdf_download_req_msg_v01 {')]
    size = next(l for l in header.splitlines() if l.startswith('#define QMI_WLANFW_MAX_DATA_SIZE_V01'))
    template = Path(__file__).resolve().parents[2] / 'tests/wcn7860_qdss_test.c'
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / 'test.c'
        file.write_text(template.read_text().replace('/* TYPES */', size + '\n' + types)
                        .replace('/* TRANSFER */', body))
        exe = file.with_suffix('')
        subprocess.run(['gcc', '-Wall', '-Wextra', '-Werror', '-std=gnu11',
                        '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
                        str(file), '-o', str(exe)], check=True)
        subprocess.run([exe], check=True)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
