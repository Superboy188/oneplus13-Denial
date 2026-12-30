#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Inspect standard desktop interfaces without switching roles or transmitting."""
import json
import os
from pathlib import Path
import subprocess


def read(file):
    try:
        return file.read_text().strip()
    except OSError:
        return None


def attrs(node, fields):
    return {key: read(node / key) for key in fields.split()}


def check_devices(sys=Path('/sys'), dev=Path('/dev')):
    cls = sys / 'class'
    power = cls / 'power_supply'
    thermal = cls / 'thermal'
    zones = list(thermal.glob('thermal_zone*'))
    cpu = sys / 'devices/system/cpu/cpufreq'
    return {
        'release': os.uname().release,
        'build': os.uname().version.split()[0],
        'display': {p.name: attrs(p, 'enabled status') for p in (cls/'drm').glob('card*-DSI-*')},
        'backlight': {p.name: attrs(p, 'actual_brightness max_brightness')
                      for p in (cls/'backlight').glob('*')},
        'wifi': {p.name: (p/'phy80211').resolve().name for p in (cls/'net').glob('*')
                 if (p/'phy80211').exists()},
        'bluetooth': sorted(p.name for p in (cls/'bluetooth').glob('hci[0-9]*')),
        'nfc': sorted(p.name for p in (cls/'nfc').glob('nfc*')),
        'ir': {p.name: os.access(p, os.R_OK | os.W_OK) for p in dev.glob('lirc[0-9]*')},
        'leds': {p.name: attrs(p, 'brightness max_brightness max_flash_brightness max_flash_timeout')
                 for p in (cls/'leds').glob('*')},
        'video': {p.name: read(p/'name') for p in (cls/'video4linux').glob('video*')},
        'audio': sorted(p.name for p in (cls/'sound').glob('pcm*')),
        'remoteproc': {read(p/'name') or p.name: read(p/'state')
                       for p in (cls/'remoteproc').glob('remoteproc*')},
        'iio': [read(p/'name') for p in (sys/'bus/iio/devices').glob('iio:device*')],
        'typec': attrs(cls/'typec/port0', 'power_role data_role power_operation_mode'),
        'usb_speed': [read(p/'current_speed') for p in (cls/'udc').glob('*')],
        'zram': attrs(sys/'block/zram0', 'disksize comp_algorithm mm_stat'),
        'slider': sorted(p.name for p in (cls/'input').glob('event*')
                         if read(p/'device/name') == 'OnePlus 13 Alert Slider'),
        'battery': attrs(power/'qcom-battmgr-bat', 'present status capacity cycle_count health'),
        'usb': attrs(power/'qcom-battmgr-usb', 'online usb_type voltage_max current_max'),
        'wireless_online': read(power/'qcom-battmgr-wls/online'),
        'cpu': {p.name: attrs(p, 'scaling_driver scaling_governor scaling_min_freq scaling_max_freq')
                for p in cpu.glob('policy*')},
        'gpu': {p.name: attrs(p, 'governor min_freq max_freq') for p in (cls/'devfreq').glob('*gpu*')},
        'thermal_zones': len(zones),
        'cooling': {read(p/'type') or p.name: dict(
            attrs(p, 'cur_state max_state'),
            bound_zones=sum(any(c.is_symlink() and c.resolve() == p.resolve()
                                for c in zone.glob('cdev[0-9]*')) for zone in zones))
                    for p in thermal.glob('cooling_device*')},
        'ufs': {p.name: attrs(p, 'auto_hibern8 clkgate_enable clkscale_enable')
                for p in (sys/'bus/platform/devices').glob('*.ufs')},
    }


def scan_counts(iface):
    # Keep the desktop network manager in charge. Discard SSIDs and BSSIDs.
    command = ['nmcli', '-t', '-f', 'FREQ', 'device', 'wifi', 'list',
               'ifname', iface, '--rescan', 'yes']
    result = subprocess.run(command, capture_output=True, text=True, timeout=30,
                            env=dict(os.environ, LC_ALL='C'))
    if result.returncode:
        return {'nmcli_exit': result.returncode}
    freqs = [int(s.split()[0]) for s in result.stdout.splitlines() if s.split() and s.split()[0].isdigit()]
    return {'bss': len(freqs), '2.4GHz': sum(2400 <= f <= 2500 for f in freqs),
            '5GHz': sum(4900 <= f < 5925 for f in freqs), '6GHz': sum(5925 <= f <= 7125 for f in freqs)}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scan', action='store_true', help='Request one NetworkManager scan per Wi-Fi device')
    report = check_devices()
    if parser.parse_args().scan:
        report['scan'] = {iface: scan_counts(iface) for iface in report['wifi']}
    print(json.dumps(report, indent=2, sort_keys=True))
