#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Apply the paired shutdown series to pinned local archives in a new tree."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent


def prepare(work, libssc, proxy):
    recipes = {r['name']: r for r in json.loads((HERE.parent / 'sources.json').read_text())['sources']}
    work.mkdir()
    for name, archive in [('libssc', libssc), ('iio-sensor-proxy', proxy)]:
        recipe = recipes[name]
        with archive.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != recipe['sha256']:
                raise ValueError('Wrong archive for ' + name)
            stream.seek(0)
            with tarfile.open(fileobj=stream) as tar:
                tar.extractall(work, filter='data')
        source = work / recipe['directory']
        source.rename(work / name)
        folders = [HERE / name / 'shutdown']
        if name == 'libssc':
            folders.insert(0, HERE / name)
        for folder in folders:
            for patch in (folder / 'series').read_text().splitlines():
                subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '-s', '-p1'],
                               cwd=work / name, input=(folder / patch).read_bytes(), check=True)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ('work', 'libssc', 'proxy'):
        cli.add_argument(arg, type=Path)
    prepare(**vars(cli.parse_args()))
