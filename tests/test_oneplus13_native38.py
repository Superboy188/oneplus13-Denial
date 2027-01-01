# SPDX-License-Identifier: GPL-2.0-only
"""Fault injection against the actual patched DP and ICC entry points."""
import importlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/oneplus13'))
extract = importlib.import_module('check-display').extract_function


def patched(path):
    """Apply only this round's patch to the preserved previous source."""
    original = ROOT / 'out/port74/native38/validation/original' / path
    if not original.is_file():
        raise unittest.SkipTest('native38 preserved kernel input unavailable')
    text = original.read_text()
    patch_name = ('59-dp-phy-init-errors.patch' if '/dp/' in path else
                  '61-pstore-pm-callbacks.patch' if path.startswith('fs/') else
                  '60-icc-rpmh-set-errors.patch')
    patch = ROOT / 'devices/oneplus13/kernel-patches-7.4' / patch_name
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / path
        file.parent.mkdir(parents=True)
        file.write_text(text)
        subprocess.run(['git', 'apply', '--include='+path, str(patch)], cwd=tmp, check=True,
                       capture_output=True, env={**os.environ, 'GIT_CEILING_DIRECTORIES': str(Path(tmp).parent)})
        return file.read_text()


class Native38FaultTests(unittest.TestCase):
    def test_dp_init_failure_retry_and_existing_owner(self):
        fn = extract(patched('drivers/gpu/drm/msm/dp/dp_display.c'),
                     'static int msm_dp_display_host_phy_init(')
        source = r'''
#include <assert.h>
#include <stdbool.h>
#define drm_dbg_dp(...) do {} while (0)
struct msm_dp_display_private { void *ctrl; bool phy_initialized; };
static int result, calls;
static int msm_dp_ctrl_phy_init(void *ctrl) { calls++; return result; }
''' + fn + r'''
int main(void) {
 struct msm_dp_display_private dp = {0};
 result=-16; assert(msm_dp_display_host_phy_init(&dp)==-16);
 assert(!dp.phy_initialized && calls==1);
 result=0; assert(msm_dp_display_host_phy_init(&dp)==1);
 assert(dp.phy_initialized && calls==2);
 assert(msm_dp_display_host_phy_init(&dp)==0 && calls==2);
 return 0;
}
'''
        self.compile_run(source)

    def test_icc_returns_partial_submission_errors(self):
        fn = extract(patched('drivers/interconnect/qcom/icc-rpmh.c'),
                     'int qcom_icc_set(')
        source = r'''
#include <assert.h>
#include <stddef.h>
struct qcom_icc_provider { void *voter; };
struct icc_node { struct qcom_icc_provider *provider; };
#define to_qcom_provider(p) (p)
static int result, calls;
static int qcom_icc_bcm_voter_commit(void *voter) { calls++; return result; }
''' + fn + r'''
int main(void) {
 struct qcom_icc_provider provider={0}; struct icc_node node={&provider};
 int errors[]={0,-5,-16,-110,-12};
 for (unsigned i=0;i<sizeof(errors)/sizeof(errors[0]);i++) {
  result=errors[i]; assert(qcom_icc_set(&node,0)==result);
  assert(qcom_icc_set(0,&node)==result);
 }
 assert(calls==10); return 0;
}
'''
        self.compile_run(source)

    def test_persistent_probe_registration_and_rollback(self):
        code = patched('fs/pstore/platform.c')
        funcs = '\n'.join(extract(code, signature) for signature in (
            'static void pstore_pm_stop(', 'static int pstore_pm_set('))
        source = r'''
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#define ENODEV 19
#define PSTORE_FLAGS_CONSOLE 1
#define guard(x) fake_guard
struct kernel_param { int unused; };
struct pstore_info { int flags; };
static struct pstore_info backend={PSTORE_FLAGS_CONSOLE}, *psinfo=&backend;
static bool pm_callbacks;
static int psinfo_lock, starts, ends, unstarts, unends, syncs, start_error, end_error;
static void fake_guard(void *p) {}
static void pstore_pm_enter(void) {}
static void pstore_pm_exit(void) {}
static int kstrtobool(const char *s, bool *v) {
 if (!strcmp(s,"1")) {*v=true;return 0;}
 if (!strcmp(s,"0")) {*v=false;return 0;}
 return -22;
}
static int register_trace_device_pm_callback_enter(void *f, void *p) {starts++;return start_error;}
static int register_trace_device_pm_callback_end(void *f, void *p) {ends++;return end_error;}
static void unregister_trace_device_pm_callback_enter(void *f, void *p) {unstarts++;}
static void unregister_trace_device_pm_callback_end(void *f, void *p) {unends++;}
static void tracepoint_synchronize_unregister(void) {syncs++;}
''' + funcs + r'''
int main(void) {
 assert(pstore_pm_set("x",0)==-22 && !pm_callbacks && !starts);
 psinfo=0;assert(pstore_pm_set("1",0)==-19);psinfo=&backend;
 backend.flags=0;assert(pstore_pm_set("1",0)==-19);backend.flags=1;
 start_error=-12;assert(pstore_pm_set("1",0)==-12 && !pm_callbacks && !ends);
 start_error=0;end_error=-5;
 assert(pstore_pm_set("1",0)==-5 && !pm_callbacks && unstarts==1 && syncs==1);
 end_error=0;assert(!pstore_pm_set("1",0) && pm_callbacks);
 assert(!pstore_pm_set("1",0) && starts==3 && ends==2);
 assert(!pstore_pm_set("0",0) && !pm_callbacks && unstarts==2 && unends==1 && syncs==2);
 assert(!pstore_pm_set("0",0) && unstarts==2 && unends==1);
 return 0;
}
'''
        self.compile_run(source)

    def compile_run(self, source):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'faults'
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-fsanitize=undefined',
                            '-fno-sanitize-recover=all', '-x', 'c', '-', '-o', str(exe)],
                           input=source, text=True, check=True, capture_output=True)
            subprocess.run([exe], check=True, timeout=10)
