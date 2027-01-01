#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise Gunyah watchdog PM callbacks with a host-side SMCCC stub."""
from pathlib import Path
import subprocess
import sys
import tempfile


STUB = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>

struct device { struct watchdog_device *data; };
struct watchdog_device { struct device *parent; unsigned int timeout; bool active; };
struct arm_smccc_res { long a0; };
#define BIT(n) (1UL << (n))
#define GUNYAH_WDT_SMCCC_CALL_VAL(fn) (fn)
#define dev_get_drvdata(dev) ((dev)->data)
#define watchdog_active(wdd) ((wdd)->active)
#define dev_err(dev, ...) ((void)(dev))
#define CONFIG_PM_SLEEP_DEBUG 1
#define PM_SUSPEND_TO_IDLE 1
#define xchg(p, v) __atomic_exchange_n(p, v, __ATOMIC_SEQ_CST)
#define pm_pr_dbg(...) ((void)0)
static bool keep_s2idle_once, kept_running;
static int pm_suspend_target_state;

static int calls, fail_at, error;
static bool resuming;
static void arm_smccc_1_1_smc(unsigned long, unsigned long, unsigned long,
                             struct arm_smccc_res *);
'''

TEST = r'''
static void arm_smccc_1_1_smc(unsigned long op, unsigned long a, unsigned long b,
                             struct arm_smccc_res *res)
{
    ++calls;
    if (op == GUNYAH_WDT_PING) {
        assert(a == 0 && b == 0 && calls == 1);
    } else if (!resuming) {
        assert(calls == 1 && op == GUNYAH_WDT_CONTROL);
        assert(a == WDT_CTRL_DISABLE && b == 0);
    } else if (calls == 1) {
        assert(op == GUNYAH_WDT_SET_TIME && a == 32000 && b == 32000);
    } else {
        assert(calls == 2 && op == GUNYAH_WDT_CONTROL);
        assert(a == WDT_CTRL_ENABLE && b == 0);
    }
    res->a0 = calls == fail_at ? error : GUNYAH_ERROR_OK;
}

static void check(bool active, bool resume, int fail, int status, int expected)
{
    struct device dev;
    struct watchdog_device wdd = { .parent = &dev, .timeout = 32, .active = active };
    dev.data = &wdd;
    calls = 0;
    fail_at = fail;
    error = status;
    resuming = resume;
    int rc = resume ? gunyah_wdt_resume(&dev) : gunyah_wdt_suspend(&dev);
    assert(rc == expected);
    assert(calls == (!active ? 0 : fail ? fail : resume ? 2 : 1));
    assert(wdd.active == active && wdd.timeout == 32);
}

int main(void)
{
    for (int resume = 0; resume <= 1; ++resume) {
        check(false, resume, 1, GUNYAH_ERROR_ARG_INVAL, 0);
        check(true, resume, 0, GUNYAH_ERROR_OK, 0);
        for (int fail = 1; fail <= (resume ? 2 : 1); ++fail) {
            check(true, resume, fail, GUNYAH_ERROR_UNIMPLEMENTED, -EOPNOTSUPP);
            check(true, resume, fail, GUNYAH_ERROR_ARG_INVAL, -EINVAL);
        }
    }
    struct device dev;
    struct watchdog_device wdd = { .parent = &dev, .timeout = 32 };
    dev.data = &wdd;
    pm_suspend_target_state = PM_SUSPEND_TO_IDLE;
    keep_s2idle_once = true;
    calls = 0;
    assert(gunyah_wdt_suspend(&dev) == -EBUSY && !calls && !keep_s2idle_once);
    wdd.active = true;
    for (int fail = 0; fail <= 2; ++fail) {
        keep_s2idle_once = true;
        calls = 0;
        error = GUNYAH_ERROR_ARG_INVAL;
        fail_at = fail == 1;
        assert(gunyah_wdt_suspend(&dev) == (fail == 1 ? -EINVAL : 0));
        assert(!keep_s2idle_once && kept_running == (fail != 1) && calls == 1);
        if (fail != 1) {
            calls = 0;
            fail_at = fail == 2;
            assert(gunyah_wdt_resume(&dev) == (fail == 2 ? -EINVAL : 0));
            assert(calls == 1 && !kept_running);
        }
        check(true, false, 0, 0, 0);
    }
    keep_s2idle_once = true;
    pm_suspend_target_state = 0;
    check(true, false, 0, 0, 0);
    assert(!keep_s2idle_once && !kept_running);
    puts("Gunyah watchdog PM: normal paths, bounded s2idle, ping errors and one-shot reset passed");
}
'''


def main(tree):
    src = (tree / 'drivers/watchdog/gunyah_wdt.c').read_text()
    # Use the driver's own flag definitions, error mapping and SMC wrappers.
    code = STUB + src[src.index('#define GUNYAH_WDT_CONTROL'):src.index('static int gunyah_wdt_start(')]
    for function in ('stop', 'ping', 'suspend', 'resume'):
        start = src.index(f'static int gunyah_wdt_{function}(')
        code += src[start:src.index('\n}', start) + 2] + '\n'
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'check'
        subprocess.run(['cc', '-Wall', '-Werror', '-x', 'c', '-', '-o', str(exe)],
                       input=code + TEST, text=True, check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
