#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Local zh_CN wording for the pinned Denial 0.7.12-1 RAM image."""
import hashlib
from pathlib import Path
import sys
import tempfile

ORIGINAL = '42347d966cb22526fa97a59c048597b7836a0bb9b7675199f1921ad474e2368b'
OLD = '充电次数'.encode()
NEW = '循环次数'.encode()


def localize(path):
    # Rust embeds this translation in .rodata. Only replace the same-size
    # literal on the exact known build. Leave the signed package cache intact.
    data = path.read_bytes()
    if data.count(NEW) == 1 and hashlib.sha256(data.replace(NEW, OLD)).hexdigest() == ORIGINAL:
        return
    if hashlib.sha256(data).hexdigest() != ORIGINAL or data.count(OLD) != 1 or len(OLD) != len(NEW):
        raise ValueError('Review the translation for this version of Denial Settings')
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data.replace(OLD, NEW))
            out.flush()
            tmp.chmod(path.stat().st_mode & 0o777)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


if __name__ == '__main__':
    localize(Path(sys.argv[1]) / 'usr/lib/denial-apps/settings')
