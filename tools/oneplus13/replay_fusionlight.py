#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Replay one aligned PJZ110 V2.1 screen-on sample, never control brightness."""
import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path

PROFILE_SHA = '408598f2ee42492f9dde30b722207a2934deaa279b95d3d8201bd4e392ad7c68'


def auxiliary_lux(main, aux):
    """LuxEventResult.calculateAuxLux, not the color-temperature selector.

    Requires the two Android-equivalent lux inputs, never a raw RGBC count.
    Evaluate the DEX float expressions in host precision for offline analysis.
    """
    if not all(math.isfinite(x) and x >= 0 for x in (main, aux)):
        raise ValueError('missing or invalid lux')
    if main > 95:
        return aux * .65 if aux > 200 else aux
    if aux <= main:
        return aux
    # MAIN_LUX_AREAS, LUX_THRESH, LINEAR_RATION, BOOST_RATION, BOOST_FLOOR
    for upper, threshold, slope, boost, floor in (
            (4, 0, .25, 16, 4), (10, 4, .25, 16, 4),
            (30, 10, .25, 32, 30), (60, 30, .25, 64, 60),
            (95, 60, .30, 128, 95)):
        if main <= upper:
            if aux <= threshold:
                return aux
            return main + min(slope * (aux - threshold), floor + boost * math.exp(aux / 4000))


def read_dbv(panel):
    def value(name):
        return int((panel / name).read_text())
    dbv = value('actual_brightness')
    if (value('bl_power') or value('max_brightness') != 3515 or
            not 1 <= dbv <= 3515 or dbv != value('brightness')):
        raise ValueError('panel off, changing or outside normal AA569 range')
    return dbv


def read_profile(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != PROFILE_SHA:
        raise ValueError('unreviewed panel/module profile')
    return json.loads(data)


def leakage(profile, registry, dbv, rgb, weight):
    if (not 1 <= dbv <= profile['CommonConfig']['NormalModeBrightnessMax'] or
            len(rgb) != 3 or any(not 0 <= x <= 255 for x in rgb) or
            not 0 <= weight <= 0xffffffff):
        raise ValueError('invalid DBV, local RGB or CWB weight')
    level = next(row['Level'] for row in profile['LinearityBrightnessRange']
                 if dbv <= row['BrightnessMax'])
    factory = registry['wise_rgb_comp_scale'][f'comp{level}']['C_comp']
    golden = profile['LightLeakageGolden'][level]
    leaks = []
    for channel, name in enumerate('RGBC'):
        def params(key, count):
            row = profile[key][channel]['Parameter'][level]
            return [float(row[f'Parameter{i}']) for i in range(count)]

        # This exact profile uses type 3 and a constant unit RGB calibration.
        if params('LightLeakageRatio', 20) != [1.] + [0.] * 19:
            raise ValueError('unsupported RGB calibration')
        a, b, c, d = params('LinearityCompensation', 4)
        linear = ((a * dbv + b) * dbv + c) * dbv + d
        terms = (math.prod(term) for n in range(4) for term in
                 itertools.combinations_with_replacement((linear, *rgb), n))
        poly = math.fsum(x * y for x, y in zip(params('LightLeakageCalculation', 35), terms, strict=True))
        scale = float(factory[name.lower()]) / float(golden[name + 'Golden'])
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError('missing channel calibration')
        leaks.append(max(0., poly * scale) * max(1., weight / 100_000_000))
    return level, leaks


def replay(profile, registry, dbv, rgb, weight, raw):
    if len(raw) != 4 or any(not math.isfinite(x) or x < 0 for x in raw):
        raise ValueError('invalid raw RGBC')
    level, leak = leakage(profile, registry, dbv, rgb, weight)
    corrected = [max(0., x - y) for x, y in zip(raw, leak)]
    clear = corrected[3]
    if clear < 1:
        raise ValueError('insufficient clear counts for IR ratio')
    ir = max(0., (sum(corrected[:3]) - clear) / (2 * clear))
    # Normal illuminated branch only, not FOD, screen-off or low-count policy.
    lo, hi, _ = profile['IRThreshold_V2_1']
    band = 'LIR' if ir < lo['IR_Ratio_Max'] else 'HIR' if ir < hi['IR_Ratio_Max'] else 'SuperHIR'
    row = next(r['Level'] for r in profile['IRBrightness_V2_1'] if dbv <= r['BrightnessMax'])
    coeff = profile[f'LuxCoeff{band}_V2_1'][row]
    lux = math.fsum(v * float(coeff['Channel' + k]) for k, v in zip('RGBC', corrected))
    if not math.isfinite(lux) or lux < 0:
        raise ValueError('invalid linear lux; no postprocessing assumed')
    return dict(dbv=dbv, level=level, leakage=leak, corrected=corrected,
                ir=ir, band=band, linear_lux=lux)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile', type=Path)
    p.add_argument('registry', type=Path, help='wise_rgb_comp_scale JSON')
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument('--dbv', type=int)
    source.add_argument('--panel', type=Path, help='backlight sysfs directory for a steady sample')
    p.add_argument('--rgb', type=int, nargs=3, required=True, help='matched local CWB RGB')
    p.add_argument('--weight', type=int, required=True, help='matched CWB weight in 1e-8 units')
    p.add_argument('--raw', type=float, nargs=4, required=True, help='aligned RGBC before subtraction')
    p.add_argument('--aux-lux', type=float, help='aligned light_rear lux, not rgb_rear counts')
    args = p.parse_args()
    result = replay(read_profile(args.profile), json.loads(args.registry.read_text()),
                    read_dbv(args.panel) if args.panel else args.dbv, args.rgb, args.weight, args.raw)
    if args.aux_lux is not None:
        main = result['linear_lux']
        result['aux_adjusted'] = auxiliary_lux(main, args.aux_lux)
        # Only the steady, trusted pair. Do not model torch, IR, proximity or scene history.
        result['trusted_pair_lux'] = max(main, result['aux_adjusted'])
    print(json.dumps(result, allow_nan=False))
