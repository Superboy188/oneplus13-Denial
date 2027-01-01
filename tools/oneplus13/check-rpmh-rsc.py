#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only fault injection using the prepared kernel's actual C bodies."""
from pathlib import Path
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[2]
def function(text, marker):
    start=text.index(marker);p=text.index('{',start);q=p+1;depth=1
    while depth:
        depth+=(text[q]=='{')-(text[q]=='}');q+=1
    return text[start:q]
def check(src):
    text=(src/'drivers/soc/qcom/rpmh-rsc.c').read_text()
    parts=[function(text,m) for m in ('static int write_tcs_reg_sync(', 'static int tcs_invalidate(', 'int rpmh_rsc_invalidate(', 'static int __tcs_set_trigger(', 'int rpmh_rsc_send_data(', 'static irqreturn_t tcs_tx_done(')]
    template=(ROOT/'tests/rpmh_rsc.c').read_text()
    with tempfile.TemporaryDirectory(prefix='rpmh-rsc-') as tmp:
        c=Path(tmp)/'rsc.c';binary=Path(tmp)/'rsc'
        c.write_text(template.replace('/* ACTUAL FUNCTIONS */','\n'.join(parts)))
        subprocess.run(['cc','-std=gnu11','-O2','-Wall','-Wextra','-Werror','-Wno-unused-parameter',str(c),'-o',str(binary)],check=True)
        subprocess.run([str(binary)],check=True)
        diagnostic=[function(text,m) for m in ('unsigned int rpmh_rsc_diagnostic_seq(', 'static int rpmh_diagnostic_pm(', 'static int rpmh_rsc_pd_callback(')]
        c.write_text((ROOT/'tests/rpmh_diagnostic.c').read_text().replace('/* ACTUAL FUNCTIONS */','\n'.join(diagnostic)))
        subprocess.run(['cc','-std=gnu11','-O2','-Wall','-Wextra','-Werror','-Wno-unused-parameter',str(c),'-o',str(binary)],check=True)
        subprocess.run([str(binary)],check=True)
if __name__=='__main__':check(Path(sys.argv[1]))
