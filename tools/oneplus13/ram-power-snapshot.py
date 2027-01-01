#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read OnePlus 13 power state on the phone or compare two saved JSON snapshots.

Run via ssh root@172.16.13.1 python3 - < tools/oneplus13/ram-power-snapshot.py
before unplugging and again after wake. Compare on the host with --compare A B.
No RTC, regulator, suspend, or wake source settings are changed.
--idle-window SECONDS waits for battery power and panel off, then emits a
single JSON pair. Redirect stdout to RAM from a transient service, not SSH.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import time


DEBUG = Path("/sys/kernel/debug")
CPU = Path("/sys/devices/system/cpu")
SOC = ("aosd", "cxsd", "ddr")
IBS_COUNTERS = ('ibs_sent_sleeps', 'ibs_sent_wakes', 'ibs_sent_wake_acks',
                'ibs_recv_sleeps', 'ibs_recv_wakes', 'ibs_recv_wake_acks',
                'tx_votes_on', 'tx_votes_off', 'rx_votes_on', 'rx_votes_off')


def read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def attrs(path, keys):
    return {key: read(path / key) for key in keys.split()}


def counter(text, label):
    match = re.search(rf"^{label}:\s*(\d+)$", text or "", re.MULTILINE)
    return int(match[1]) if match else None


def forced_sync_providers(log):
    # A final state_synced=1 can also result from the probe timeout.
    return sorted(set(re.findall(
        r"([^\s:]+(?:[:][^\s:]+)*): Timed out\. Forcing sync_state\(\)", log)))


def current_sync_links(providers, root=Path("/sys/bus/platform/devices")):
    """Inspect links now. Boot-time consumers may already have bound by now."""
    result = {}
    for name in providers:
        if Path(name).name != name or name in (".", ".."):
            continue
        device = root / name
        if not device.is_dir():
            result[name] = None
            continue
        pending = {}
        for link in sorted(device.glob("consumer:*")):
            status = read(link / "status")
            if status != "active":
                consumer = link / "consumer"
                pending[link.name.removeprefix("consumer:")] = {
                    "status": status,
                    "bound": (consumer / "driver").is_symlink() if consumer.is_dir() else None,
                    "runtime": read(consumer / "power/runtime_status"),
                }
        result[name] = pending
    return result


def ddr_lpm(text):
    return {mode: {"count": int(count), "ticks": int(ticks)}
            for mode, count, ticks in re.findall(
                r"^DDR LPM Stat Name:(0x[\da-fA-F]+)\s+count:(\d+)\s+Duration \(ticks\):(\d+)",
                text or "", re.MULTILINE)}


def ddr_frequency_ticks(text):
    return {mhz: int(ticks) for mhz, ticks in re.findall(
        r"^DDR Freq (\d+)Mhz:[^\n]*Duration \(ticks\):(\d+)", text or "", re.MULTILINE)}


def suspend_trace(log, cmd_db):
    """Decode the most recent attempt only, including partial captures."""
    attempt = log.rsplit("PM: suspend entry (", 1)
    if len(attempt) != 2 or "op13-pm " not in attempt[1]:
        return None
    names = {}
    for addr, name in re.findall(r"^0x([\da-fA-F]+):\s+(\S+)", cmd_db or "", re.MULTILINE):
        names.setdefault(int(addr, 16), name)

    def resource(addr):
        if addr in names:
            return names[addr]
        if addr >> 16 == 4 and (addr & ~0xf) in names:
            return f"{names[addr & ~0xf]}+{addr & 0xf:#x}"
        return hex(addr)

    paths, votes, batches = [], [], []
    rows = [line.split("op13-pm ", 1)[1].split() for line in attempt[1].splitlines()
            if "op13-pm " in line]
    headers = {}
    try:
        for row in rows:
            kind, *fields = row
            if kind in ("icc", "rsc"):
                headers[kind] = {k: int(v) for k, v in (f.split("=") for f in fields)}
            elif kind == "path":
                node, client, tag, avg, peak = fields
                paths.append(dict(node=node, client=client, tag=int(tag),
                                  avg_kBps=int(avg), peak_kBps=int(peak)))
            elif kind == "vote":
                addr, sleep, wake = (int(x, 16) for x in fields)
                votes.append(dict(resource=resource(addr), address=hex(addr),
                                  sleep=None if sleep == 0xffffffff else sleep,
                                  wake=None if wake == 0xffffffff else wake))
            elif kind == "batch":
                addr, state, raw = (int(x, 16) for x in fields)
                item = dict(resource=resource(addr), address=hex(addr), state=state, data=hex(raw))
                if addr >> 16 == 5:
                    item.update(valid=bool(raw & (1 << 29)), x=(raw >> 14) & 0x3fff, y=raw & 0x3fff)
                batches.append(item)
    except ValueError:
        return {"complete": False, "error": "malformed suspend trace"}
    icc, rsc = headers.get("icc", {}), headers.get("rsc", {})
    complete = (rows[-1] == ["end"] and icc.get("valid") == 1 and icc.get("truncated") == 0
                and icc.get("paths") == len(paths) and rsc.get("captured") == 1
                and rsc.get("attempts") == 1 and rsc.get("ret") == 0 and rsc.get("truncated") == 0
                and rsc.get("singles") == len(votes) and rsc.get("batches") == len(batches))
    return dict(complete=complete, icc=icc, rsc=rsc, paths=paths, votes=votes, batches=batches,
                memory_clients=sorted({p["client"] for p in paths
                                       if p["node"].split("@")[0] in ("ebi", "llcc_mc")}),
                nonzero_arc_sleep=[v["resource"] for v in votes
                                   if v["sleep"] and int(v["address"], 16) >> 16 == 3])


def prepared_clocks(root):
    # clk_summary takes runtime PM references on all providers before dumping.
    # Reading the individual counters avoids waking DISPCC during a DPMS check.
    result = []
    for path in sorted(root.glob("*/clk_prepare_count")):
        prepared = read(path)
        if prepared and prepared.isdigit() and int(prepared):
            result.append([path.parent.name, read(path.parent / "clk_enable_count"), prepared])
    return result


def drm_planes(state):
    """Count framebuffer-bearing planes, never split rectangles or SSPPs."""
    if not state:
        return None
    planes = []
    blocks = re.split(r"(?m)^(?=\w+\[\d+\]:|resource mapping:)", state)
    for block in blocks:
        match = re.match(r"plane\[(\d+)\]:", block)
        if not match:
            continue
        fields = dict(re.findall(r"(?m)^\s*([\w -]+?)\s*=\s*([^\n]+)", block))
        fb = fields.get("fb", "")
        if not fb.isdigit() or not int(fb) or fields.get("crtc") in (None, "(null)"):
            continue
        planes.append({"id": int(match[1]), "crtc": fields["crtc"], "fb": int(fb),
                       "format": fields.get("format"), "allocator": fields.get("allocated by"),
                       "position": fields.get("crtc-pos"), "zpos": fields.get("normalized-zpos")})
    return planes


def ddr_requests(summary):
    """Report each EBI once, including active-only BWMON requests.

    Read the aggregate from the provider. Traversing all hops, or summing
    peaks, would double count paths. A nonzero request is not a DRAM clock.
    """
    if not summary or 'tag' not in summary.splitlines()[0].split():
        return None
    endpoints = {}
    target = None
    for line in summary.splitlines()[1:]:
        fields = line.split()
        if not line.startswith(' '):
            target = None
            if (len(fields) == 3 and fields[0].split('@')[0] == 'ebi'
                    and all(v.isdecimal() for v in fields[1:])):
                target = dict(avg_kBps=int(fields[1]), peak_kBps=int(fields[2]), requests=[])
                endpoints[fields[0]] = target
        elif target is not None:
            if len(fields) != 4 or not all(v.isdecimal() for v in fields[1:]):
                return None
            tag, avg, peak = map(int, fields[1:])
            if avg or peak:
                target['requests'].append(dict(device=fields[0], tag=tag,
                                               avg_kBps=avg, peak_kBps=peak))
    return endpoints or None


def sleep_votes(summary):
    """Group nonzero requests that reach the Qualcomm RPMh SLEEP bucket.

    Each hop prints the same consumer vote; summing them would inflate it.
    Tag zero defaults to ALWAYS in qcom_icc_aggregate(). A request is not
    proof of a firmware vote, throughput, or a prevented sleep transition.
    """
    if not summary or 'tag' not in summary.splitlines()[0].split():
        return None
    node = None
    groups = {}
    for line in summary.splitlines()[1:]:
        fields = line.split()
        if not line.startswith(' '):
            node = fields[0] if len(fields) == 3 else None
            continue
        if node is None or len(fields) != 4 or not all(v.isdecimal() for v in fields[1:]):
            continue
        tag, avg, peak = map(int, fields[1:])
        if (tag == 0 or tag & 4) and (avg or peak):
            groups.setdefault((fields[0], tag, avg, peak), set()).add(node)
    return [dict(device=dev, tag=tag, avg_kBps=avg, peak_kBps=peak, nodes=sorted(nodes))
            for (dev, tag, avg, peak), nodes in sorted(groups.items())]


def ibs_stats(root):
    """IBS votes describe protocol state, not the physical UART clock."""
    fields = 'tx_ibs_state rx_ibs_state tx_vote rx_vote ' + ' '.join(IBS_COUNTERS)
    return {path.parent.name: attrs(path, fields) for path in root.glob('hci*/ibs')}


def idle_state():
    """Use cumulative PM counters; neither wake clock providers nor poll devices."""
    genpd = DEBUG / 'pm_genpd'
    platform = Path('/sys/bus/platform/devices')
    supply = Path('/sys/class/power_supply')
    domains = {}
    for name in ('power-domain-system', 'power-domain-cluster0', 'power-domain-cluster1',
                 'mmcx', 'mdss_gdsc', 'gpu_cc_cx_gdsc', 'gcc_usb30_prim_gdsc',
                 'gcc_usb3_phy_gdsc', 'gcc_pcie_0_gdsc', 'gcc_pcie_0_phy_gdsc',
                 'gcc_ufs_mem_phy_gdsc', 'gcc_ufs_phy_gdsc'):
        rows = read(genpd / name / 'idle_states') or ''
        for state, ms, usage in re.findall(r'^(S[0-9]+)\s+(\d+)\s+(\d+)', rows, re.M):
            domains[f'{name}/{state}'] = {'ms': int(ms), 'entries': int(usage)}
    irqs = {}
    lines = (read('/proc/interrupts') or '').splitlines()
    if lines:
        cpus = len(lines[0].split())
        for line in lines[1:]:
            fields = line.split()
            if len(fields) > cpus + 1 and all(n.isdigit() for n in fields[1:cpus+1]):
                irqs[fields[0] + fields[-1]] = sum(map(int, fields[1:cpus+1]))
    devices = [p for p in platform.iterdir() if p.name.endswith((
        '.dsi', '.display-controller', '.display-subsystem', '.gpu', '.gmu',
        '.video-codec', '.pcie', '.usb', '.ufs', '.serial'))]
    pci = list(Path('/sys/bus/pci/devices').glob('*'))
    devices.extend(pci)
    return {
        'dpms': {p.parent.name: read(p) for p in Path('/sys/class/drm').glob('card*-DSI-*/dpms')},
        'power_inputs': {p.parent.name: read(p) for p in supply.glob('*/online')},
        'genpd': domains, 'irqs': irqs,
        'ibs': ibs_stats(DEBUG / 'bluetooth'),
        # power_state is cached. Reading live link registers can wake the link.
        'pci_power': {p.name: read(p / 'power_state') for p in pci},
        'runtime': {p.name: attrs(p / 'power', 'control runtime_enabled runtime_usage runtime_active_kids '
                                  'runtime_status runtime_active_time runtime_suspended_time')
                    for p in devices},
    }


def snapshot():
    stats = DEBUG / "qcom_stats"
    sleep = {}
    for name in (*SOC, "apss", "adsp", "modem", "cdsp", "gpu", "display"):
        data = read(stats / name)
        sleep[name] = {"count": counter(data, "Count"),
                       "ticks": counter(data, "Accumulated Duration")}
    synced = {str(p.parent): read(p) for p in Path("/sys/devices").rglob("state_synced")}
    ahb = attrs(DEBUG / "clk/disp_cc_mdss_ahb_clk", "clk_enable_count clk_prepare_count")
    dispcc = read("/sys/bus/platform/devices/af00000.clock-controller/power/runtime_status")
    domains = read(DEBUG / "pm_genpd/pm_genpd_summary")
    votes = read(DEBUG / "interconnect/interconnect_summary")
    wakes = {}
    for row in (read(DEBUG / "wakeup_sources") or "").splitlines()[1:]:
        fields = row.split()
        if len(fields) >= 4 and fields[3].isdigit():
            wakes[fields[0]] = int(fields[3])
    log = subprocess.run(["dmesg"], capture_output=True, text=True, errors="replace", timeout=5)
    forced = forced_sync_providers(log.stdout) if not log.returncode else None
    irq = read("/sys/power/pm_wakeup_irq")
    thermal = Path("/sys/class/thermal")
    return {
        "kernel": os.uname().release,
        "boot_id": read("/proc/sys/kernel/random/boot_id"),
        "boottime": time.clock_gettime(time.CLOCK_BOOTTIME),
        "monotonic": time.monotonic(),
        "idle_state": idle_state(),
        "mem_sleep": read("/sys/power/mem_sleep"),
        "pm_test": read("/sys/power/pm_test"),
        "pm_test_waits_in_log": log.stdout.count("PM: suspend debug: Waiting for ") if not log.returncode else None,
        "suspend": {p.name: read(p) for p in Path("/sys/power/suspend_stats").glob("*")},
        "sleep": sleep,
        "suspend_trace": suspend_trace(log.stdout, read(DEBUG / "cmd-db")) if not log.returncode else None,
        "ddr_stats": read(stats / "ddr_stats"),
        "providers": len(synced),
        "unsynced": [p for p, value in synced.items() if value != "1"],
        "forced_sync_in_current_log": forced,
        "current_inactive_links": current_sync_links(forced) if forced is not None else None,
        "deferred_now": read(DEBUG / "devices_deferred"),
        "last_wake_irq": {"irq": int(irq), "actions": read(f"/sys/kernel/irq/{irq}/actions")}
                         if irq and irq.isdigit() else None,
        "eas": read("/proc/sys/kernel/sched_energy_aware"),
        "capacity": {p.parent.name: read(p) for p in CPU.glob("cpu*/cpu_capacity")},
        "policies": {p.name: attrs(p, "scaling_driver scaling_governor cpuinfo_max_freq "
                                   "cpuinfo_min_freq scaling_cur_freq stats/time_in_state")
                     for p in CPU.glob("cpufreq/policy*")},
        "idle": {str(p.relative_to(CPU)): attrs(p, "name usage time")
                 for p in CPU.glob("cpu*/cpuidle/state*")},
        "devfreq": {p.name: attrs(p, "governor cur_freq min_freq max_freq")
                    for p in Path("/sys/class/devfreq").glob("*")},
        "cooling": {p.name: attrs(p, "type cur_state max_state")
                    for p in thermal.glob("cooling_device*")},
        "thermal": {read(p / "type") or p.name: {"temp": read(p / "temp"),
                    "devices": [c.resolve().name for c in p.glob("cdev[0-9]*") if c.is_symlink()]}
                    for p in thermal.glob("thermal_zone*")},
        "battery": attrs(Path("/sys/class/power_supply/qcom-battmgr-bat"),
                         "status current_now voltage_now capacity charge_counter"),
        "usb_online": read("/sys/class/power_supply/qcom-battmgr-usb/online"),
        "wakeups": wakes,
        "spi_shutdown_errors": log.stdout.count("spi_sync -108") if not log.returncode else None,
        "display_ahb": ahb,
        "drm_active_planes": {p.parent.name: drm_planes(read(p))
                              for p in (DEBUG / "dri").glob("[0-9]*/state")
                              if p.parent.name.isdigit()},
        "dispcc_runtime": dispcc,
        "prepared_clocks": prepared_clocks(DEBUG / "clk"),
        "domains": [row.strip() for row in (domains or "").splitlines()
                    if re.match(r"^(cx|mxc|mmcx|gfx|mx)\s", row)],
        "ddr_requests": ddr_requests(votes),
        "icc_initial_votes": read(DEBUG / "interconnect/initial_votes"),
        "icc_sleep_requests": sleep_votes(votes),
        "icc_tag7": sorted({" ".join(row.split()) for row in (votes or "").splitlines()
                            if re.match(r"^\s*\S+\s+7\s+\d+\s+\d+\s*$", row)
                            and any(int(v) for v in row.split()[2:])}),
    }


def compare(before, after):
    if not before["boot_id"] or before["boot_id"] != after["boot_id"]:
        raise ValueError("A single boot is required. Check pstore after a restart.")
    wall = after["boottime"] - before["boottime"]
    awake = after["monotonic"] - before["monotonic"]
    if wall <= 0 or awake < 0:
        raise ValueError("Snapshots must be ordered before then after")

    def delta(a, b):
        if a is None or b is None or int(b) < int(a):
            return None
        return int(b) - int(a)

    def residency_delta(first, last, keys=("count", "ticks")):
        return {name: {key: delta(first.get(name, {}).get(key), last.get(name, {}).get(key))
                       for key in keys} for name in sorted(first.keys() | last.keys())}

    changes = residency_delta(before["sleep"], after["sleep"])
    first = ddr_frequency_ticks(before.get("ddr_stats"))
    last = ddr_frequency_ticks(after.get("ddr_stats"))
    # PJZ110 arch_timer runs at 19.2 MHz. This includes awake time between samples.
    freq = {k: delta(first.get(k), last.get(k)) for k in first.keys() | last.keys()}
    suspends = {k: delta(before["suspend"].get(k), after["suspend"].get(k))
                for k in ("success", "fail")}
    # A failed device resume need not change the top-level fail counter.
    failures = {key: delta(before['suspend'].get(key), after['suspend'].get(key))
                for key in sorted(before['suspend'].keys() | after['suspend'].keys())
                if key.startswith('failed_')}
    # pm_test can increment success without entering sleep. Its wake IRQ is stale.
    debug_waits = delta(before.get('pm_test_waits_in_log'), after.get('pm_test_waits_in_log'))
    start, end = (s.get('idle_state', {}) for s in (before, after))
    irqs = {k: delta(v, end.get('irqs', {}).get(k)) for k, v in start.get('irqs', {}).items()}
    battery = [s.get('battery', {}) for s in (before, after)]
    # Endpoints cannot exclude a cable reconnect or a brief screen wake in between.
    dark = all(s.get('dpms') and set(s['dpms'].values()) == {'Off'} for s in (start, end))
    unplugged = all({'qcom-battmgr-usb', 'qcom-battmgr-wls'} <= s.get('power_inputs', {}).keys()
                    and set(s['power_inputs'].values()) == {'0'} for s in (start, end))
    discharging = all(b.get('status') == 'Discharging' for b in battery)
    charge = [b.get('charge_counter') for b in battery]
    used = None
    if unplugged and discharging and all(str(c).isdigit() for c in charge):
        used = delta(charge[1], charge[0])
    start_votes, end_votes = (s.get('icc_sleep_requests') for s in (before, after))
    common_votes = None
    if start_votes is not None and end_votes is not None:
        common_votes = [v for v in start_votes if v in end_votes]
    # A test wait leaves normal suspend statistics but no trustworthy wake IRQ.
    real_resume = suspends['success'] and not debug_waits and wall - awake > 0.001
    return {
        "kernel": after["kernel"],
        "ddr_requests_endpoints": [s.get('ddr_requests') for s in (before, after)],
        "icc_sleep_requests_at_both_ends": common_votes,
        "panel_off_at_both_ends": dark,
        "discharging_unplugged_at_both_ends": unplugged and discharging,
        "charge_drop_uAh": used,
        "genpd_idle_delta": residency_delta(start.get('genpd', {}), end.get('genpd', {}),
                                             ('ms', 'entries')),
        "runtime_delta_ms": residency_delta(start.get('runtime', {}), end.get('runtime', {}),
                                              ('runtime_active_time', 'runtime_suspended_time')),
        "ibs_delta": residency_delta(start.get('ibs', {}), end.get('ibs', {}), IBS_COUNTERS),
        "pci_power_endpoints": [s.get('pci_power') for s in (start, end)],
        "top_irq_delta": sorted(((k, v) for k, v in irqs.items() if v),
                                key=lambda pair: -pair[1])[:15],
        "suspended_seconds": round(wall - awake, 3),
        "suspend_delta": suspends,
        "pm_stage_failure_delta": failures,
        "last_pm_failure": {key: after['suspend'].get(key) for key in
                            ('last_failed_step', 'last_failed_dev', 'last_failed_errno')}
                           if any(failures.values()) else None,
        "pm_test_waits_delta": debug_waits,
        # pm_wakeup_irq may still refer to a sleep before the first snapshot.
        "last_wake_irq": after.get("last_wake_irq") if real_resume else None,
        "suspend_trace": after.get("suspend_trace") if suspends == {"success": 1, "fail": 0} else None,
        "sample_seconds": round(wall, 3),
        "ddr_mhz_seconds_in_sample": {k: round(t / 19200000, 3) if t is not None else None
                                      for k, t in freq.items()},
        "ddr_lpm_delta": residency_delta(ddr_lpm(before.get("ddr_stats")),
                                         ddr_lpm(after.get("ddr_stats"))),
        "sleep_delta": changes,
        "soc_counters_and_duration_increased": all(
            (changes.get(name, {}).get(key) or 0) > 0 for name in SOC for key in ("count", "ticks")),
        "spi_shutdown_errors_in_current_log": after["spi_shutdown_errors"],
        "spi_shutdown_error_delta": delta(before.get("spi_shutdown_errors"),
                                          after.get("spi_shutdown_errors")),
        "wakeups": {k: v - before["wakeups"].get(k, 0) for k, v in after["wakeups"].items()
                    if v > before["wakeups"].get(k, 0)},
    }


def idle_window(seconds):
    """Wait at most three minutes for cable removal, then sleep between endpoints."""
    if seconds < 1:
        raise ValueError('Positive sample duration required')
    supply = Path('/sys/class/power_supply')
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        panels = Path('/sys/class/drm').glob('card*-DSI-*/dpms')
        if ({read(p) for p in panels} == {'Off'} and
                all(read(supply / f'qcom-battmgr-{port}/online') == '0' for port in ('usb', 'wls'))):
            break
        time.sleep(1)
    else:
        raise TimeoutError('No screen-off battery interval')
    time.sleep(18)  # Allow USB teardown and runtime autosuspend before the first sample.
    before = snapshot()
    time.sleep(seconds)
    after = snapshot()
    return {'before': before, 'after': after, 'delta': compare(before, after)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--compare", nargs=2, type=Path, metavar=("BEFORE", "AFTER"))
    mode.add_argument("--idle-window", type=int, metavar="SECONDS")
    args = parser.parse_args()
    if args.idle_window is not None:
        result = idle_window(args.idle_window)
    elif args.compare:
        result = compare(*(json.loads(p.read_text()) for p in args.compare))
    else:
        result = snapshot()
    print(json.dumps(result, indent=2, sort_keys=True))
