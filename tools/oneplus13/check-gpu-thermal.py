#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the built step_wise governor with each GPU OPP table on the host."""
from importlib import import_module
from pathlib import Path
import subprocess
import sys
import tempfile

from combined74 import gpu_zones, inspect
from stock import Fdt, cells


def frequencies(tree):
    gpu = '/soc@0/gpu@3d00000'
    table, = cells(tree.nodes[gpu]['operating-points-v2'])
    prefix = tree.phandles[table] + '/'
    opps = [(cells(props['opp-supported-hw'])[0], int.from_bytes(props['opp-hz'], 'big'))
            for path, props in tree.nodes.items() if path.startswith(prefix)
            and props.get('status', b'okay\0') != b'disabled\0']
    tables = [sorted((rate for mask, rate in opps if mask & (1 << bit)), reverse=True)
              for bit in range(5)]
    if ([len(set(rates)) for rates in tables] != [15, 14, 14, 13, 11] or
            any(len(set(r)) != len(r) or r[-1] != 160000000 for r in tables)):
        raise ValueError('Unexpected GPU speed bins')
    return tables


def check(src, dtb, config):
    required = {'CONFIG_THERMAL_DEFAULT_GOV_STEP_WISE=y', 'CONFIG_DEVFREQ_THERMAL=y',
                'CONFIG_THERMAL_OF=y', 'CONFIG_QCOM_TSENS=y'}
    if not required.issubset(config.read_text().splitlines()):
        raise ValueError('Missing thermal support')
    blob = dtb.read_bytes()
    inspect(blob)
    tree = Fdt(blob)
    tables = frequencies(tree)
    for zone, _ in gpu_zones():
        mapping = zone + '/cooling-maps/map1'
        original = tree.nodes[mapping]['cooling-device']
        tree.nodes[mapping]['cooling-device'] = original[:4] + (len(tables[1])-1).to_bytes(4, 'big') + original[8:]
        try:
            inspect(tree.to_blob())
        except ValueError:
            pass
        else:
            raise ValueError('Accepted fixed GPU cooling state for ' + zone)
        tree.nodes[mapping]['cooling-device'] = original
    extract = import_module('check-display').extract_function
    drivers = src / 'drivers/thermal'
    governor = (drivers / 'gov_step_wise.c').read_text()
    functions = [extract(governor, signature) for signature in (
        'static unsigned long get_target_state(', 'static void thermal_zone_trip_update(',
        'static void step_wise_manage(')]
    functions.insert(0, extract((drivers / 'thermal_helpers.c').read_text(),
                                'void __thermal_cdev_update('))
    code = (Path(__file__).resolve().parents[2] / 'tests/gpu_thermal.c').read_text()
    code = code.replace('/* DRIVER */', '\n'.join(functions))
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'gpu-thermal'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', exe],
                       input=code, text=True, check=True)
        for table in tables:
            subprocess.run([exe, *map(str, table)], check=True, timeout=5)
    print('GPU: 8 zones, 5 speed bins, fixed-state controls rejected')


if __name__ == '__main__':
    check(*map(Path, sys.argv[1:]))
