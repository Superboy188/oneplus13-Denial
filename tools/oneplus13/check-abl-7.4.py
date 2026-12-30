#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the two root-compatible lookups against the observed PJZ110 ABL identity."""
import re
import sys
from pathlib import Path

ABL = ('qcom,sun-mtp', 'qcom,sun', 'qcom,sunp-mtp', 'qcom,sunp', 'qcom,mtp')
BOARD = ('oneplus,dodge', 'qcom,sm8750')


def resolve(source, compatible):
    table = dict(re.findall(r'\.compatible\s*=\s*"([^"]+)"\s*,\s*\.data\s*=\s*(&?\w+)', source))
    return next((table[key] for key in compatible if key in table), None)


def check(root):
    for driver, match in [('ubwc_config', '&ubwc_5_0_hbb16'), ('qcom_pd_mapper', 'sm8550_domains')]:
        source = (root / 'drivers/soc/qcom' / (driver + '.c')).read_text()
        if resolve(source, BOARD) != match or resolve(source, ABL) != match:
            raise ValueError(f'{driver}: missing SM8750 data after ABL rewrites compatible')
        if resolve(source, ('qcom,mtp',)) or resolve(source.replace('"qcom,sun"', '"removed"'), ABL):
            raise ValueError(f'{driver}: unexpected broad match')
    print('PJZ110 native and ABL root lookups agree for UBWC and the ADSP domain mapper')


if __name__ == '__main__':
    check(Path(sys.argv[1]))
