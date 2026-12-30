#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the real APM readiness code and callback branches with synthetic GPR replies."""
from pathlib import Path
import subprocess
import sys
import tempfile


def check(src):
    folder = src / 'sound/soc/qcom/qdsp6'
    code = (folder / 'q6apm.c').read_text()
    probe = code[code.index('static int apm_probe('):code.index('static void apm_remove(')]
    if 'q6apm_get_apm_state(' in probe or probe.index('g_apm = apm;') < probe.index('of_platform_populate('):
        raise ValueError('APM queried or published too early')
    if 'return -EPROBE_DEFER;' not in (folder / 'q6prm.c').read_text().split('if (!q6apm_is_adsp_ready())')[1][:50]:
        raise ValueError('PRM must defer when DSP is unavailable')
    query = code[code.index('static int q6apm_get_apm_state('):code.index('EXPORT_SYMBOL_GPL(q6apm_is_adsp_ready)')]
    callback = code[code.index('static int apm_callback('):]
    cases = callback[callback.index('case APM_CMD_RSP_GET_SPF_STATE:'):callback.index('case APM_CMD_SHARED_MEM_MAP_REGIONS:')]
    ar = (folder / 'audioreach.c').read_text()
    status = ar[ar.index('} else if (result->status > 0) {', ar.index('int audioreach_send_cmd_sync(')):]
    status = status.split('{', 1)[1].split('\n\t} else {', 1)[0]
    error = next(line for line in ar.splitlines() if line.startswith('#define AR_ENOTEXIST'))
    topology = (folder / 'topology.c').read_text().split('static int audioreach_widget_load_pga(', 1)[1]
    naming = topology[topology.index('if (w->num_kcontrols'):topology.index('ret = snd_soc_tplg_widget_bind_event')]
    harness = Path(__file__).with_name('test-q6apm-ready.c').read_text()
    harness = harness.replace('/* STATUS */', status).replace('/* ERROR */', error)
    harness = harness.replace('/* NAMING */', naming)
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / 'ready'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Werror', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', exe],
                       input=harness.replace('/* QUERY */', query).replace('/* REPLIES */', cases),
                       text=True, check=True)
        subprocess.run([exe], check=True)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
