#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the actual guard, parser and cache against synthetic firmware."""
import argparse
import importlib
from pathlib import Path
import subprocess
import tempfile


def check(source, *, native_events=False):
    extract = importlib.import_module('check-display').extract_function
    driver = (source / 'drivers/power/supply/qcom_battmgr.c').read_text()
    gate = extract(driver, 'static bool qcom_battmgr_bat_prop_hidden(')
    decode = extract(driver, 'static bool op13_gauge_decode(')
    get = extract(driver, 'static int op13_gauge_get(')
    callback = extract(driver, 'static void qcom_battmgr_callback(')
    reply = callback[callback.index('if (battmgr->op13_gauge &&'):callback.index('if (op13_otg_auto_notification')]
    bat = extract(driver, 'static int qcom_battmgr_bat_get_property(')
    if bat.index('return op13_gauge_get(') > bat.index('qcom_battmgr_bat_sm8350_update('):
        raise ValueError('Generic firmware requests must be bypassed for gauge properties')
    # Compile the guards from the three actual getters. Keep legacy boards
    # and property writes on their original EAGAIN contract.
    guards = []
    if native_events:
        probe = extract(driver, 'static int qcom_battmgr_probe(')
        start = probe.index('init_completion(&battmgr->op13_gauge_ack);')
        end = probe.index('ret = qcom_battmgr_charge_control_thresholds_init(')
        guards.append('static void apply_gauge_quirks(struct qcom_battmgr *battmgr) {\n'
                      + probe[start:end].split(';', 1)[1] + '}')
        for variant in ('sm8350', 'sm8550'):
            props = driver.split(f' {variant}_bat_props[] = {{', 1)[1].split('};', 1)[0]
            if props.count('POWER_SUPPLY_PROP_SCOPE,') != 1:
                raise ValueError(f'Missing system battery scope for {variant}')
        scope = bat[bat.index('if (psp == POWER_SUPPLY_PROP_SCOPE)'):bat.index('if (!READ_ONCE')]
        if 'val->intval = POWER_SUPPLY_SCOPE_SYSTEM;' not in scope or 'return 0;' not in scope:
            raise ValueError('Battery scope must be available before firmware startup')
        for name in ('bat_get', 'usb_get', 'wls_get', 'bat_set'):
            fn = extract(driver, f'static int qcom_battmgr_{name}_property(')
            start = fn.index('if (!', fn.index('power_supply_get_drvdata(psy)'))
            stop = fn.index(';', fn.index('return ', start)) + 1
            guards.append(f'static int {name}(struct qcom_battmgr *battmgr) {{\n'
                          f'{fn[start:stop]}\nreturn 0;\n}}')
        for fn in ('static void qcom_battmgr_enable_worker(', 'static int op13_battmgr_resume('):
            publish = extract(driver, fn)
            for supply in ('bat', 'usb', 'wls'):
                if f'->{supply}_psy);' not in publish:
                    raise ValueError(f'Missing {supply} notification in {fn}')
    defs = '\n'.join(line for line in driver.splitlines() if line.startswith('#define OP13_GAUGE_'))
    template = Path(__file__).resolve().parents[2] / 'tests/dodge_gauge_test.c'
    text = template.read_text().replace('/* DRIVER */', '\n'.join((defs, gate, decode, get, *guards)))
    text = text.replace('/* REPLY */', reply)
    with tempfile.TemporaryDirectory() as directory:
        src = Path(directory) / 'test.c'
        src.write_text(text)
        exe = src.with_suffix('')
        flags = ['-DTEST_NATIVE_EVENTS'] if native_events else []
        subprocess.run(['gcc', *flags, '-std=gnu11', '-Wall', '-Wextra', '-Werror',
                        '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
                        '-I', str(source / 'drivers/power/supply'), str(src), '-o', str(exe)], check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kernel-source', type=Path, required=True)
    parser.add_argument('--native-events', action='store_true')
    args = parser.parse_args()
    check(args.kernel_source, native_events=args.native_events)
