#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One bounded RAM-only suspend test using RTC and an already opened watchdog."""
import argparse
import array
import errno
import fcntl
import json
import os
from pathlib import Path
import re
import time


PM = Path('/sys/power')
RTC = Path('/sys/class/rtc/rtc0')
WD = Path('/sys/class/watchdog/watchdog0')
ONCE = Path('/sys/module/gunyah_wdt/parameters/keep_s2idle_once')


def read(p):
    return p.read_text().strip()


def write(p, value):
    p.write_text(str(value))


def storage():
    nodes = list(Path('/sys/class/block').glob('sd*'))
    assert len(nodes) == 145
    ids = {read(p / 'dev') for p in nodes}
    for p in nodes:
        assert read(p / 'ro') == '1'
        assert all(int(read(p / 'stat').split()[i]) == 0 for i in (4, 6, 11, 13))
    for name in ('self', '1'):
        rows = Path('/proc/' + name + '/mountinfo').read_text().splitlines()
        assert not any(r.split()[2] in ids for r in rows)


def preflight():
    assert __debug__ and Path('/run/oneplus13/ram-session').is_file()
    assert 'oneplus13.ram=1' in read(Path('/proc/cmdline')).split()
    assert 'upperdir=/run/rootfs.rw' in read(Path('/proc/self/mountinfo'))
    assert read(PM / 'mem_sleep').startswith('[s2idle]')
    assert 'freeze' in read(PM / 'state').split()
    assert '[none]' in read(PM / 'pm_test')
    assert read(WD / 'identity') == 'Gunyah Watchdog'
    assert read(WD / 'state') == 'inactive' and read(WD / 'nowayout') == '0'
    assert read(ONCE) == 'N'
    assert not read(RTC / 'wakealarm')
    assert read(RTC / 'device/power/wakeup') == 'enabled'
    assert int(read(Path('/sys/class/power_supply/qcom-battmgr-bat/capacity'))) > 40
    for p in Path('/sys/class/thermal').glob('thermal_zone*'):
        assert int(read(p / 'temp')) < 60000
        if (p / 'emul_temp').exists():
            try:
                assert int(read(p / 'emul_temp')) == 0
            except PermissionError:
                pass
    storage()


def rtc_count():
    rows = Path('/proc/interrupts').read_text().splitlines()
    cpus = len(rows[0].split())
    row, = [r.split() for r in rows if 'pm8xxx_rtc_alarm' in r]
    return sum(map(int, row[1:cpus + 1]))


def rtc_awake():
    preflight()
    before = rtc_count()
    try:
        deadline = int(read(RTC / 'since_epoch')) + 3
        write(RTC / 'wakealarm', deadline)
        assert int(read(RTC / 'wakealarm')) == deadline
        time.sleep(4)
        assert rtc_count() > before
    finally:
        write(RTC / 'wakealarm', 0)
    print(json.dumps(dict(rtc_awake_pass=True, irq_delta=rtc_count() - before)), flush=True)


def ioctl(fd, cmd, value=0):
    buf = array.array('i', [value])
    fcntl.ioctl(fd, cmd, buf, True)
    return buf[0]


def stats():
    return {p.name: read(p) for p in (PM / 'suspend_stats').glob('*')}


def completed_dwell(result, rtc_irq_delta=0):
    """Reject a successful callback round trip that woke before its deadline."""
    if result['stage'] != 'none':
        return result['elapsed_monotonic'] >= 5
    # RTC alarms have whole-second resolution and are armed before callbacks.
    return (result['elapsed_boottime'] >= result['requested_seconds'] - 1
            and result['suspended_seconds'] >= result['requested_seconds'] - 2
            and rtc_irq_delta > 0
            and 'pm8xxx_rtc_alarm' in (result['wake_actions'] or ''))


def enter(stage, seconds, diagnostic):
    assert stage in ('freezer', 'devices', 'platform', 'none')
    assert 5 <= seconds <= 12
    preflight()
    if stage != 'none':
        assert stage in read(PM / 'pm_test').split()
    trace = Path('/sys/module/pstore/parameters/pm_callbacks')
    if stage in ('platform', 'none'):
        assert trace.is_file(), 'persistent callback tracing is required'
    if trace.is_file():
        assert read(trace) == 'N'
    before = stats()
    console = Path('/sys/module/printk/parameters/console_suspend')
    settings = {p: read(p) for p in (PM / 'pm_async', PM / 'pm_print_times',
                                     PM / 'pm_debug_messages', console)}
    fd = None
    result = dict(stage=stage, requested_seconds=seconds,
                  boot_id=read(Path('/proc/sys/kernel/random/boot_id')))
    rtc_before = rtc_count() if stage == 'none' else 0
    try:
        if trace.is_file():
            write(trace, 1)
            assert read(trace) == 'Y'
        write(PM / 'pm_async', 0)
        write(PM / 'pm_print_times', 1)
        write(PM / 'pm_debug_messages', 1)
        if diagnostic:
            write(console, 'N')
        fd = os.open('/dev/watchdog0', os.O_WRONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
        assert ioctl(fd, 0xc0045706, 32) == 32
        assert ioctl(fd, 0x80045707) == 32
        ioctl(fd, 0x80045705)
        status = read(WD / 'device/hypervisor_status')
        assert re.search(r'(^| )enabled=1( |$)', status)
        write(ONCE, 1)
        assert read(ONCE) == 'Y'
        if stage == 'none':
            deadline = int(read(RTC / 'since_epoch')) + seconds
            write(RTC / 'wakealarm', deadline)
            assert int(read(RTC / 'wakealarm')) == deadline
        write(PM / 'pm_test', stage)
        b0 = time.clock_gettime(time.CLOCK_BOOTTIME)
        m0 = time.monotonic()
        print(json.dumps(dict(entering=stage, **result)), flush=True)
        write(PM / 'state', 'freeze')
        result.update(elapsed_boottime=time.clock_gettime(time.CLOCK_BOOTTIME) - b0,
                      elapsed_monotonic=time.monotonic() - m0,
                      watchdog_remaining=ioctl(fd, 0x8004570a),
                      one_shot_consumed=read(ONCE) == 'N')
    finally:
        write(ONCE, 0)
        if fd is not None:
            try:
                os.write(fd, b'V')
            finally:
                os.close(fd)
        write(RTC / 'wakealarm', 0)
        write(PM / 'pm_test', 'none')
        for p, value in settings.items():
            write(p, value)
        if trace.is_file():
            write(trace, 0)
    result['suspended_seconds'] = result['elapsed_boottime'] - result['elapsed_monotonic']
    after = stats()
    result['stats'] = after
    result['stats_delta'] = {k: int(after[k]) - int(v) for k, v in before.items()
                             if k in after and v.isdecimal() and after[k].isdecimal()}
    irq = ''
    if stage == 'none':
        try:
            irq = read(PM / 'pm_wakeup_irq')
        except OSError as error:
            if error.errno != errno.ENODATA:
                raise
    result['wake_irq'] = irq
    result['wake_actions'] = read(Path('/sys/kernel/irq') / irq / 'actions') if irq else None
    result['rtc_irq_delta'] = rtc_count() - rtc_before if stage == 'none' else 0
    result['dwell_pass'] = completed_dwell(result, result['rtc_irq_delta'])
    result['watchdog_disarmed'] = read(WD / 'state') == 'inactive'
    result['pass'] = (result['stats_delta'].get('success') == 1
                      and result['stats_delta'].get('fail') == 0
                      and all(v == 0 for k, v in result['stats_delta'].items()
                              if k.startswith('failed_'))
                      and result['watchdog_disarmed']
                      and (stage == 'freezer' or result['one_shot_consumed'])
                      and result['dwell_pass'])
    storage()
    print(json.dumps(result), flush=True)
    assert result['pass'], result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('rtc', 'freezer', 'devices', 'platform', 'none'))
    parser.add_argument('--seconds', type=int, choices=range(5, 13), default=10)
    parser.add_argument('--diagnostic-console', action='store_true')
    args = parser.parse_args()
    if args.stage == 'rtc':
        rtc_awake()
    else:
        enter(args.stage, args.seconds, args.diagnostic_console)


if __name__ == '__main__':
    main()
