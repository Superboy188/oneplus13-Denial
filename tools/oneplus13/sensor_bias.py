#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate the two BMI26x factory offsets from private files or read-only persist.

Read only the named files from a private directory. No mounts, device access,
activation hooks or updates to the reviewed dataset. Keep the output private.
"""
import argparse
import importlib
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
from contextlib import ExitStack

DATA = Path(__file__).resolve().parents[2] / 'devices/oneplus13/qualified-data/sensors/reviewed-runtime-data.json'
REGISTRY = 'var/lib/erhai/sensors/persist/registry/'
NAMES = tuple(f'bmi26x_0_platform.{sensor}.fac_cal.bias' for sensor in ('accel', 'gyro'))


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Duplicate calibration field')
    return result


def validate(name, raw, reference):
    """Accept only per-axis numeric offsets, preserving reviewed metadata."""
    if name not in NAMES or not 0 < len(raw) <= 4096:
        raise ValueError('Unexpected calibration input')
    try:
        doc = json.loads(raw.decode('ascii'), object_pairs_hook=unique_object)
        template = json.loads(reference)
        for axis in 'xyz':
            value = doc[name][axis]['data']
            if not isinstance(value, str) or not re.fullmatch(
                    r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', value):
                raise ValueError
            encoded = struct.pack('<f', float(value))
            if not math.isfinite(struct.unpack('<f', encoded)[0]):
                raise ValueError
            template[name][axis]['data'] = value
        if template != doc:
            raise ValueError
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError, struct.error):
        raise ValueError('Unexpected calibration schema or non-finite offset') from None
    return raw


def read_biases(fd, reviewed):
    result = {}
    for name in NAMES:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(name, flags, dir_fd=fd), 'rb') as src:
            info = os.fstat(src.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_nlink != 1:
                raise ValueError('Expected a private regular file')
            key = REGISTRY + name
            reference, mode = reviewed[key]
            result[key] = (validate(name, src.read(4097), reference), mode)
    return result


def private_biases(directory, reviewed):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if os.fstat(fd).st_mode & 0o077:
            raise ValueError('Expected a private directory')
        return read_biases(fd, reviewed)
    finally:
        os.close(fd)


def persist_biases(mount, reviewed):
    """Read in memory only. The caller supplies a private read-only mount."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    required = os.ST_RDONLY | os.ST_NODEV | os.ST_NOSUID | os.ST_NOEXEC
    with ExitStack() as stack:
        fd = os.open(mount, flags)
        stack.callback(os.close, fd)
        device = os.fstat(fd).st_dev
        for part in (None, 'sensors', 'registry', 'registry'):
            if part is not None:
                fd = os.open(part, flags, dir_fd=fd)
                stack.callback(os.close, fd)
            if os.fstat(fd).st_dev != device or os.fstatvfs(fd).f_flag & required != required:
                raise ValueError('Expected a single read-only nodev,nosuid,noexec filesystem')
        return read_biases(fd, reviewed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='Private copy directory or persist mount point')
    parser.add_argument('--persist', action='store_true',
                        help='Use a private ro,noload,nodev,nosuid,noexec persist mount')
    args = parser.parse_args()
    reviewed = importlib.import_module('reviewed-sensor-inputs').data_entries(DATA)
    reader = persist_biases if args.persist else private_biases
    checked = reader(args.directory, reviewed)
    print('Validated', len(checked), 'private factory bias files')


if __name__ == '__main__':
    main()
