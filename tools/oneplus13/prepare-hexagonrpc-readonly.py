#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare the offline, read-only SSC experiment from the pinned upstream archive."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[2]
SENSORS = ROOT / 'packaging/sensors'
PATCHES = SENSORS / 'patches/hexagonrpc'
FIXES = Path(__file__).with_name('sensor-patches')


def prepare(archive, destination):
    recipes = json.loads((SENSORS / 'sources.json').read_text())['sources']
    recipe = next(entry for entry in recipes if entry['name'] == 'hexagonrpc')
    with archive.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != recipe['sha256']:
            raise ValueError('Wrong hexagonrpc source archive')
        stream.seek(0)
        destination.mkdir()
        with tarfile.open(fileobj=stream) as tar:
            tar.extractall(destination, filter='data')
    src = destination / recipe['directory']
    for folder, numbers in [(PATCHES, (1, 2, 3, 4, 5)), (FIXES, (2, 3, 4, 5))]:
        for number in numbers:
            path, = folder.glob(f'{number:04d}-*.patch')
            diff = path.read_text()
            if folder == PATCHES and number == 2:
                # Only the generic dispatcher and argument checks for method 36.
                start = diff.index('diff --git a/hexagonrpcd/listener.c ')
                stop = diff.index('diff --git a/hexagonrpcd/meson.build ', start)
                diff = diff[start:stop]
            # Existing Meson hunks include context for the omitted property
            # service and board tests. Append only the new standalone tests.
            if '+++ b/tests/meson.build' in diff:
                git_diff = 'diff --git a/tests/meson.build ' in diff
                marker = 'diff --git a/' if git_diff else '--- a/'
                start = diff.index(marker + 'tests/meson.build')
                stop = diff.find('\n' + marker, start)
                if stop == -1:
                    stop = len(diff)
                lines = diff[start:stop].splitlines()
                if any(s.startswith('-') and not s.startswith('--- ') for s in lines):
                    raise ValueError(f'Expected only additional tests in {path.name}')
                with (src / 'tests/meson.build').open('a') as tests:
                    tests.write('\n')
                    for line in lines:
                        if line.startswith('+') and not line.startswith('+++ '):
                            tests.write(line[1:] + '\n')
                diff = diff[:start] + diff[stop:]
            subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '-p1', '-s'],
                           cwd=src, input=diff, text=True, check=True)
    return src


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('destination', type=Path, help='New directory for the extracted sources')
    args = parser.parse_args()
    print(prepare(args.archive, args.destination))
