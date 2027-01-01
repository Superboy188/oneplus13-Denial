#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Test DWC3 core and Qualcomm L2 suspend ordering against mock MMIO."""
from importlib import import_module
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    extract = import_module('check-display').extract_function
    folder = src / 'drivers/usb/dwc3'
    header = (folder / 'core.h').read_text()
    core = (folder / 'core.c').read_text()
    qcom = (folder / 'dwc3-qcom.c').read_text()
    macros = ('DWC3_GUSB2PHYCFG(n)', 'DWC3_GUSB3PIPECTL(n)', 'DWC3_GUSB2PHYCFG_SUSPHY',
              'DWC3_GUSB2PHYCFG_ENBLSLPM', 'DWC3_GUSB3PIPECTL_SUSPHY', 'DWC3_OTG_ROLE_DEVICE',
              'DWC3_GCTL_PRTCAP_HOST', 'DWC3_GCTL_PRTCAP_DEVICE', 'DWC3_GCTL_PRTCAP_OTG',
              'PWR_EVNT_LPM_IN_L2_MASK', 'PWR_EVNT_LPM_OUT_L2_MASK', 'DWC3_QCOM_MAX_PORTS')
    defines = [line for line in (header + qcom).splitlines()
               if line.startswith('#define ') and line.split()[1] in macros]
    code = Path(__file__).with_name('test-dwc3-l2.c').read_text()
    code = code.replace('/* REGISTERS */', '\n'.join(defines + [
        extract(qcom, 'static const u32 pwr_evnt_irq_stat_reg[') + ';']))
    code = code.replace('/* FUNCTIONS */', '\n'.join([
        extract(core, 'void dwc3_enable_susphy('),
        extract(core, 'void dwc3_suspend_usb2_phy('),
        extract(core, 'static int dwc3_suspend_common('),
        extract(qcom, 'static void dwc3_qcom_prepare_gadget_suspend('),
        extract(qcom, 'static struct dwc3_glue_ops dwc3_qcom_glue_ops =') + ';',
        extract(qcom, 'static int dwc3_qcom_suspend('),
        extract(qcom, 'static int dwc3_qcom_runtime_suspend('),
        extract(qcom, 'static int dwc3_qcom_pm_suspend('),
        extract(qcom, 'static int dwc3_qcom_pm_resume('),
        extract(qcom, 'static int dwc3_qcom_runtime_resume('),
    ]))
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'dwc3-l2'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', exe],
                       input=code, text=True, check=True)
        subprocess.run([exe], check=True, timeout=10)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
