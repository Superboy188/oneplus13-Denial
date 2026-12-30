#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise Linux H4 reception and QCA UART baud rate setup on the host."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def section(src, begin, end):
    start = src.index(begin)
    return src[start:src.index(end, start)]


def check(kernel):
    inc = kernel / 'include/net/bluetooth'
    hci = (inc / 'hci.h').read_text()
    h4 = (inc / 'hci_h4.h').read_text()
    rx = (kernel / 'net/bluetooth/hci_h4.c').read_text()
    qca = (kernel / 'drivers/bluetooth/hci_qca.c').read_text()
    btqca = (kernel / 'drivers/bluetooth/btqca.h').read_text()
    if 'qca_wcn7860_set_baudrate(' in qca:
        raise ValueError('old WCN7860 delay path still present')
    tx = section(qca, 'static int qca_wcn7860_wait_tx(', 'static inline void host_set_baudrate(')
    pieces = [
        section(btqca, 'enum qca_baudrate {', '};') + '};',
        section(btqca, 'enum qca_btsoc_type {', '};') + '};',
        '\n'.join(re.findall(r'^#define HCI_(?:MAX_\w+_SIZE|\w+_PKT|\w+_HDR_SIZE|EV_VENDOR)\s+.*$', hci, re.M)),
        section(h4, 'struct h4_recv_pkt {', 'struct sk_buff *h4_recv_skb('),
        section(rx, 'struct sk_buff *h4_recv_skb(', 'EXPORT_SYMBOL_GPL(h4_recv_skb)'),
        section(qca, '#define QPERI_COMMAND_PKT', '#define IBS_WAKE_RETRANS_TIMEOUT_MS'),
        section(qca, '#define QCA_IBS_SLEEP_IND_EVENT', 'static int qca_recv(struct hci_uart'),
    ]
    template = Path(__file__).with_name('test-wcn7860-peri.c').read_text()
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'test-peri'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', exe],
                       input=template.replace('/* KERNEL */', '\n'.join(pieces)).replace('/* BAUDRATE */', tx),
                       text=True, check=True)
        subprocess.run([exe], check=True)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
