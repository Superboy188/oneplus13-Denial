#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read compiled ARM64 dev_pm_ops tables, including macro-generated callbacks.

Host only. No imports outside the standard library, no device access. This is
the compiled candidate set; a table in an object is not proof of binding.
Use the saved/runtime driver inventory to distinguish registration from build.
"""
import argparse
import json
import re
from pathlib import Path
import struct

FIELDS = ('prepare complete suspend resume freeze thaw poweroff restore '
          'suspend_late resume_early freeze_late thaw_early poweroff_late '
          'restore_early suspend_noirq resume_noirq freeze_noirq thaw_noirq '
          'poweroff_noirq restore_noirq runtime_suspend runtime_resume '
          'runtime_idle').split()
PHASES = ('suspend_late', 'suspend_noirq', 'resume_noirq', 'resume_early')


def tables(path):
    data = path.read_bytes()
    if data[:6] != b'\x7fELF\x02\x01':
        raise ValueError('Expected little-endian ELF64: ' + str(path))
    if struct.unpack_from('<H', data, 18)[0] != 183:
        raise ValueError('Expected AArch64: ' + str(path))
    shoff = struct.unpack_from('<Q', data, 40)[0]
    entsize, count = struct.unpack_from('<HH', data, 58)
    sections = [struct.unpack_from('<IIQQQQIIQQ', data, shoff+i*entsize)
                for i in range(count)]
    symbols_by_table = {}
    for n, sec in enumerate(sections):
        if sec[1] != 2:
            continue
        strings = sections[sec[6]]
        strings = data[strings[4]:strings[4]+strings[5]]
        symbols = []
        for off in range(sec[4], sec[4]+sec[5], sec[9]):
            name, info, other, idx, value, size = struct.unpack_from('<IBBHQQ', data, off)
            end = strings.find(b'\0', name)
            symbols.append(dict(name=strings[name:end].decode(), kind=info & 15,
                                section=idx, value=value, size=size))
        symbols_by_table[n] = symbols
    functions = {(s['section'], s['value']): s['name']
                 for symbols in symbols_by_table.values() for s in symbols
                 if s['kind'] == 2 and s['name']}
    relocations = {}
    for sec in sections:
        if sec[1] != 4 or sec[6] not in symbols_by_table:
            continue
        symbols = symbols_by_table[sec[6]]
        for off in range(sec[4], sec[4]+sec[5], sec[9]):
            offset, info, addend = struct.unpack_from('<QQq', data, off)
            if info & 0xffffffff != 257:  # R_AARCH64_ABS64
                continue
            s = symbols[info >> 32]
            name = functions.get((s['section'], s['value']+addend))
            if name is None and not addend and s['name'] and (
                    s['kind'] == 2 or s['section'] == 0):
                name = s['name']
            relocations[(sec[7], offset)] = name or '<unresolved>'
    result = []
    for symbols in symbols_by_table.values():
        for s in symbols:
            if s['kind'] != 1 or s['size'] != len(FIELDS)*8:
                continue
            sec = sections[s['section']]
            values = {}
            valid = True
            for i, field in enumerate(FIELDS):
                off = s['value']+i*8
                if (s['section'], off) in relocations:
                    name = relocations[(s['section'], off)]
                    if name == '<unresolved>':
                        valid = False
                    values[field] = name
                elif struct.unpack_from('<Q', data, sec[4]+off)[0]:
                    valid = False
            if valid and any(k in values for k in PHASES):
                result.append(dict(table=s['name'], callbacks=values))
    return result


def collect(build):
    result = []
    for obj in sorted((build/'obj/drivers').rglob('*.o')):
        source = build/'linux-7.4'/obj.relative_to(build/'obj').with_suffix('.c')
        if not source.is_file():  # Exclude aggregate/composite objects.
            continue
        source_text = source.read_text()
        for row in tables(obj):
            # Several unrelated ops structs have this same size. Require the
            # C declaration (or a PM declaration macro) as well as ELF layout.
            name = re.escape(row['table'])
            if not (re.search(r'\bstruct\s+dev_pm_ops\s+(?:__\w+\s+)*' + name + r'\b', source_text)
                    or re.search(r'\bDEFINE_\w*DEV_PM_OPS\s*\(\s*' + name + r'\b', source_text)):
                continue
            row['source'] = str(source.relative_to(build/'linux-7.4'))
            result.append(row)
    return dict(scope='compiled candidates, binding must be verified separately',
                phase_names=list(PHASES), tables=result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('build', type=Path)
    a = p.parse_args()
    print(json.dumps(collect(a.build), indent=2))


if __name__ == '__main__':
    main()
