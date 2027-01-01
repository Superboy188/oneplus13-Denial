#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare paired, cancellable SSC desktop sources from pinned local archives."""
import argparse
from pathlib import Path
import subprocess
from shutdown import prepare

HERE = Path(__file__).resolve().parent


def desktop(work, libssc, proxy):
    prepare(work, libssc, proxy)
    for name in ('libssc', 'iio-sensor-proxy'):
        folder = HERE / name / 'desktop'
        for patch in (folder / 'series').read_text().splitlines():
            subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '-s', '-p1'],
                           cwd=work / name, input=(folder / patch).read_bytes(), check=True)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ('work', 'libssc', 'proxy'):
        cli.add_argument(arg, type=Path)
    desktop(**vars(cli.parse_args()))
