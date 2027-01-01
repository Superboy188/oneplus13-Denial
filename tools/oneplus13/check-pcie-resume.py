#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise DWC + Qualcomm noirq resume and Root Port reset with simulated MMIO."""
from importlib import import_module
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    extract = import_module('check-display').extract_function
    folder = src / 'drivers/pci/controller/dwc'
    host = (folder / 'pcie-designware-host.c').read_text()
    qcom = (folder / 'pcie-qcom.c').read_text()
    # The reset callback is forward-declared before the implementation.
    reset = qcom[qcom.rindex('static int qcom_pcie_reset_root_port('):]
    macros = {'PARF_INT_ALL_MASK', 'INT_ALL_LINK_DOWN', 'PARF_INT_ALL_LINK_DOWN',
              'PARF_INT_MSI_DEV_0_7', 'PARF_LTSSM', 'SW_CLEAR_FLUSH_MODE'}
    defines = [line for line in qcom.splitlines()
               if line.startswith('#define ') and line.split()[1] in macros]
    code = (Path(__file__).resolve().parents[2] / 'tests/pcie_resume.c').read_text()
    code = code.replace('/* REGISTERS */', '\n'.join(defines))
    code = code.replace('/* FUNCTIONS */', '\n'.join([
        extract(host, 'int dw_pcie_setup_rc('),
        extract(qcom, 'static void qcom_pcie_enable_global_events('),
        extract(qcom, 'static int qcom_pcie_start_link('),
        extract(host, 'int dw_pcie_resume_noirq('),
        extract(qcom, 'static int qcom_pcie_resume_noirq('),
        extract(qcom, 'static int qcom_pcie_suspend_noirq('),
        extract(reset, 'static int qcom_pcie_reset_root_port('),
    ]))
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'pcie-resume'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', exe],
                       input=code, text=True, check=True)
        subprocess.run([exe], check=True, timeout=10)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
