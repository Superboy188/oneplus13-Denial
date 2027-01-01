#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check PMCB byte integrity; the caller must establish cross-boot provenance."""
import argparse
import json
from pathlib import Path
import re


RECORD = re.compile(
    rb'PMCB (?:enter [!-~]* [!-~]+ [!-~]+(?: \[[!-~]+\])? [ -~]+ event=[0-9]+'
    rb'|exit [!-~]* [ -~]+ error=-?[0-9]+)')


def check(data):
    lines = [line for line in data.splitlines() if line.startswith(b'PMCB ')]
    valid = [line for line in lines if RECORD.fullmatch(line)]
    controls = sum(byte < 32 and byte not in (9, 10, 13) for byte in data)
    enters = sum(line.startswith(b'PMCB enter ') for line in valid)
    exits = sum(line.startswith(b'PMCB exit ') for line in valid)
    # A few surviving magic strings are not evidence of intact retention.
    passed = bool(enters and exits and len(valid) == len(lines) and not controls)
    return dict(pass_integrity=passed, bytes=len(data), records=len(lines),
                valid_records=len(valid), enters=enters, exits=exits,
                control_bytes=controls, last_record=lines[-1].decode(
                    errors='replace') if lines else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('console', type=Path)
    args = parser.parse_args()
    result = check(args.console.read_bytes())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['pass_integrity'] else 1)


if __name__ == '__main__':
    main()
