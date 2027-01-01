#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run actual DWC/QCOM suspend/resume and genpd C with fault injection."""
from importlib import import_module
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def check(src):
    extract = import_module('check-display').extract_function
    qcom = (src / 'drivers/pci/controller/dwc/pcie-qcom.c').read_text()
    configs = dict(re.findall(r'static const struct qcom_pcie_cfg (\w+) = \{(.*?)\n\};',
                              qcom, re.S))
    enabled = [name for name, body in configs.items()
               if re.search(r'\.suspend_poweroff\s*=\s*true', body)]
    assert enabled == ['cfg_sm8750'], enabled
    matches = dict(re.findall(r'\.compatible = "([^"]+)", \.data = &(\w+)', qcom))
    assert matches['qcom,pcie-sm8750'] == 'cfg_sm8750'
    assert matches['qcom,pcie-sm8550'] == 'cfg_1_9_0'
    assert [key for key, val in matches.items() if val == 'cfg_sm8750'] == ['qcom,pcie-sm8750']
    assert 'pp->suspend_poweroff = pcie_cfg->suspend_poweroff;' in extract(qcom, 'static int qcom_pcie_probe(')
    assert '.ops = &ops_1_9_0,' in configs['cfg_sm8750']
    host = (src / 'drivers/pci/controller/dwc/pcie-designware-host.c').read_text()
    header = (src / 'drivers/pci/pci.h').read_text()
    assert re.search(r'#define\s+PCIE_PME_TO_L2_TIMEOUT_US\s+10000\b', header)
    genpd = (src / 'drivers/pmdomain/core.c').read_text()
    functions = [extract(host, 'int dw_pcie_suspend_noirq('),
                 extract(host, 'int dw_pcie_resume_noirq('),
                 extract(qcom, 'static int qcom_pcie_resume_noirq('),
                 extract(qcom, 'static int qcom_pcie_suspend_noirq('),
                 extract(genpd, 'static void genpd_sync_power_off('),
                 extract(genpd, 'static int genpd_finish_suspend(')]
    template = Path(__file__).resolve().parents[2] / 'tests/pcie_poweroff.c'
    code = template.read_text().replace('/* ACTUAL FUNCTIONS */', '\n'.join(functions))
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'pcie-poweroff'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', exe],
                       input=code, text=True, check=True)
        subprocess.run([exe], check=True, timeout=10)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
