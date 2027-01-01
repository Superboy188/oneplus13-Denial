#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check saved RAM diagnostics; never infer hardware collapse from CPU entry."""
import json
from pathlib import Path
import re
import sys

def review(text):
    pattern=r'cpu=([0-9]+) entries=([0-9]+) exits=([0-9]+) state=(0x[0-9a-f]+|0) frozen=([01]) enabled=([0-9a-f,]+)'
    rows=[]
    for m in re.finditer(pattern,text):
        words=[int(x,16) for x in m[6].split(',')]
        rows.append(dict(cpu=int(m[1]),entries=int(m[2]),exits=int(m[3]),state=int(m[4],0),frozen=m[5]=='1',pdc_pin1_enabled=bool(words[0]&2),mask_words=len(words)))
    freeze=bool(re.search(r'timekeeping_freeze.*begin',text))
    root_state=bool(re.search(r'psci_domain_idle_enter:.*state=0x200c354.*is_s2idle=yes',text))
    flush=[int(m[1]) for m in re.finditer(r'rpmh_flush_result:.*begin=0 ret=(-?[0-9]+) frozen=1',text)]
    samples=(len(rows)==8 and {r['cpu'] for r in rows}==set(range(8))
             and all(r['entries']>0 and r['exits']==r['entries'] and r['mask_words']==8 and r['pdc_pin1_enabled'] for r in rows)
             and any(r['frozen'] for r in rows))
    return dict(cpu_samples=rows,all_cpu_boundary_masks_valid=samples,timekeeping_freeze_seen=freeze,
                system_psci_state_seen=root_state,frozen_flush_results=flush,
                flush_failure_seen=any(v for v in flush),hardware_collapse_proven=False)

if __name__=='__main__':
    report=review(Path(sys.argv[1]).read_text())
    print(json.dumps(report,indent=2))
    if not report['all_cpu_boundary_masks_valid']:raise SystemExit(1)
