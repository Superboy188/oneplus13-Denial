# SPDX-License-Identifier: GPL-2.0-only
"""Read baseline sources from the pinned git tree or verified upstream files."""
import hashlib
import json
from pathlib import Path
import subprocess

BOARD = Path(__file__).resolve().parents[2] / 'devices/oneplus13'


def reference(source, upstream):
    if upstream:
        checks = json.loads((BOARD / 'kernel-patches-7.4/reference.json').read_text())

        def read(name):
            data = (source.parent / 'reference' / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != checks[name]:
                raise ValueError(f'Linux 7.4 reference differs: {name}')
            return data.decode()

        if (source / 'Makefile').read_text() != read('Makefile'):
            raise ValueError('Unexpected kernel for Linux 7.4 checks')
        return 'linux-7.4', read

    pin = json.loads((BOARD / 'source.json').read_text())['kernel']['commit']
    if subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip() != pin:
        raise ValueError('Kernel source differs from pinned commit')

    def original(name):
        return subprocess.check_output(['git', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false',
                                        '-C', str(source), 'show', f'{pin}:{name}']).decode()

    return pin, original


def kernel_identity(pin):
    if pin == 'linux-7.4':
        return {'kernel_release': pin}
    return {'kernel_commit': pin}


if __name__ == '__main__':
    import sys
    src = Path(sys.argv[1]).resolve()
    manifest = json.loads((BOARD / 'kernel-patches-7.4/reference.json').read_text())
    for filename, digest in manifest.items():
        data = (src / filename).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f'Unexpected upstream file: {filename}')
        dst = src.parent / 'reference' / filename
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
