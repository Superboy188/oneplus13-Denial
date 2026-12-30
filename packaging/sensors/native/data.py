# SPDX-License-Identifier: GPL-2.0-only
"""Select public configuration and compile exact registry names, never offset values."""
import importlib
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools/oneplus13'))
import sensor_bias

# Additional PJZ110 pressure groups and gyro bins observed on 17.0.2.300.
EXTRA = {'bmp5_0', 'bmp5_0_platform'}
for sensor in ('temp', 'pressure'):
    EXTRA.update(('bmp5_0.' + sensor, 'bmp5_0.' + sensor + '.config'))
    EXTRA.update('bmp5_0_platform.' + sensor + suffix
                 for suffix in ('', '.fac_cal', '.fac_cal.bias', '.fac_cal.scale'))
EXTRA.update(('bmp5_0_platform.config', 'bmp5_0_platform.placement'))
EXTRA.update(f'sns_gyro_cal_table_s0.g5.{i}' for i in range(53, 59))


def safe_name(name):
    return (re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', name) is not None
            and not re.search('serial|imei|imsi|uuid', name, re.I))


def generate(output):
    entries = importlib.import_module('reviewed-sensor-inputs').data_entries(sensor_bias.DATA)
    names = set(EXTRA)
    for path, (raw, _) in entries.items():
        if path.startswith(sensor_bias.REGISTRY):
            names.add(path.removeprefix(sensor_bias.REGISTRY))
            continue
        if path.startswith('usr/share/erhai-sensors/hexagonrpcd/sensors/'):
            rel = path.split('hexagonrpcd/')[1]
        elif path.startswith('var/lib/erhai/sensors/socinfo/'):
            rel = 'socinfo/' + Path(path).name
        else:
            continue
        if not all(safe_name(part) for part in rel.split('/')) or b'serial' in raw.lower():
            raise ValueError('unexpected identity field')
        target = output / 'config' / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(raw)
    with (output / 'registry.inc').open('x') as stream:
        for name in sorted(names):
            if not safe_name(name):
                raise ValueError('unsafe registry name')
            print(f'"{name}",', file=stream)


if __name__ == '__main__':
    generate(Path(sys.argv[1]))
