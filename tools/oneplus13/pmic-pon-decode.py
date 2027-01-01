#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Decode saved Gen3 PMIC PON SDAM windows; never access a device.

Layout/event IDs: OnePlusOSS pmic-pon-log.c, revision
6028f47faddaa27700f8dd3a1d83906ea8f27170. Banks start at register 0x40.
Short sysfs reads are partial evidence, not zero-filled data.
"""
import argparse
import json
from pathlib import Path

START, END, WINDOW = 0x4B, 0xBF, 0x40
FIFO_SIZE = END - START + 1
RESET_TRIGGERS = {
    0x0080: 'KPDPWR_N_S2', 0x0081: 'RESIN_N_S2',
    0x0082: 'KPDPWR_N_AND_RESIN_N_S2', 0x0083: 'PMIC_WATCHDOG_S2',
    0x0084: 'PS_HOLD', 0x0085: 'SW_RESET',
    0x0086: 'RESIN_N_DEBOUNCE', 0x0087: 'KPDPWR_N_DEBOUNCE',
    0x21E3: 'PMIC_SID2_BCL_ALARM', 0x31F5: 'PMIC_SID3_BCL_ALARM',
    0x11D0: 'PMIC_SID1_OCP', 0x21D0: 'PMIC_SID2_OCP',
    0x41D0: 'PMIC_SID4_OCP', 0x51D0: 'PMIC_SID5_OCP',
}
RESET_TYPES = {1: 'WARM_RESET', 4: 'SHUTDOWN', 7: 'HARD_RESET'}


def decode(banks):
    if not banks or len(banks[0]) < 8:
        raise ValueError('bank 0 must include metadata at 0x45..0x47')
    if any(len(bank) > END + 1 - WINDOW for bank in banks):
        raise ValueError('bank exceeds 0xbf; remove transport diagnostics')
    count, pointer, last_bank = banks[0][5] + 1, banks[0][6], banks[0][7]
    if count != len(banks):
        raise ValueError('provide exactly the advertised number of banks')
    if not START <= pointer <= END or last_bank >= count:
        raise ValueError('invalid FIFO push pointer or bank')
    ring_size = FIFO_SIZE * count
    capacity = ring_size // 4
    finish = last_bank * FIFO_SIZE + pointer - START
    first = (finish - capacity * 4) % ring_size
    entries = []
    for ordinal in range(capacity):
        indices = [(first + ordinal * 4 + i) % ring_size for i in range(4)]
        data = []
        for index in indices:
            bank, offset = divmod(index, FIFO_SIZE)
            offset += START - WINDOW
            data.append(banks[bank][offset] if offset < len(banks[bank]) else None)
        entry = {'ordinal': ordinal, 'fifo_indices': indices, 'bytes': data,
                 'complete': None not in data}
        if entry['complete']:
            state, event, high, low = data
            entry.update(state=state, event=event, data=(high << 8) | low)
            if event == 6:
                entry['reset_trigger'] = RESET_TRIGGERS.get(entry['data'], 'UNKNOWN')
            if event == 7:
                entry['reset_type'] = RESET_TYPES.get(low, 'UNKNOWN')
        entries.append(entry)
    complete = sum(entry['complete'] for entry in entries)
    return {'sdam_count': count, 'push_ptr': pointer, 'push_bank': last_bank,
            'entry_capacity': capacity, 'complete_entries': complete,
            'incomplete_entries': capacity - complete,
            'capture_complete': complete == capacity,
            'causal_attribution': 'not determined by this decoder', 'entries': entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('banks', nargs='+', type=Path, help='bank 0, bank 1, ...; each starts at 0x40')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        result = decode([path.read_bytes() for path in args.banks])
    except ValueError as exc:
        parser.error(str(exc))
    rendered = json.dumps(result, indent=2) + '\n'
    if args.output:
        args.output.write_text(rendered)
    else:
        print(rendered, end='')


if __name__ == '__main__':
    main()
