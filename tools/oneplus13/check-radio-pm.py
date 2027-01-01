#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Replay the QCA IBS and ath12k PM callbacks with injected transport errors."""
from importlib import import_module
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    extract = import_module('check-display').extract_function
    bt = src / 'drivers/bluetooth/hci_qca.c'
    wifi = src / 'drivers/net/wireless/ath/ath12k'
    cases = {
        'qca_ibs_pm': {
            bt: ['static int __maybe_unused qca_suspend(', 'static int __maybe_unused qca_resume('],
        },
        'ath12k_mhi_pm': {
            wifi / 'core.h': ['static inline void ath12k_core_schedule_recovery('],
            wifi / 'mhi.c': ['int ath12k_mhi_suspend(', 'int ath12k_mhi_resume('],
            wifi / 'pci.c': ['void ath12k_pci_hif_ce_irq_disable(',
                             'int ath12k_pci_hif_suspend(', 'int ath12k_pci_hif_resume('],
            wifi / 'wow.c': ['int ath12k_wow_op_suspend(', 'int ath12k_wow_op_resume('],
            wifi / 'core.c': ['int ath12k_core_suspend(', 'int ath12k_core_resume_early(',
                              'int ath12k_core_resume('],
        },
    }
    with tempfile.TemporaryDirectory() as tmp:
        for name, files in cases.items():
            functions = []
            for path, signatures in files.items():
                source = path.read_text()
                functions.extend(extract(source, sig) for sig in signatures)
            template = (Path(__file__).resolve().parents[2] / 'tests' / (name + '.c')).read_text()
            code = template.replace('/* FUNCTIONS */', '\n'.join(functions))
            exe = Path(tmp) / name
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined',
                            '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', exe],
                           input=code, text=True, check=True)
            subprocess.run([exe], check=True, timeout=10)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
