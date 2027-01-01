#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""OnePlus 13 RAM-session diagnostics. No daemon, mounts or persistent files."""
import argparse
import array
import contextlib
import errno
import fcntl
import json
import math
import os
from pathlib import Path
import re
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import time

SYS = Path('/sys/class')
DEV = Path('/dev')
RATE = 48000
FLASH_TIMEOUT_US = 20000
FLASH_CURRENT_UA = 25000
IR_COOLDOWN_S = 5
_last_ir = -math.inf
HELPER = '/usr/bin/oneplus13-nfc-poll'
POLICY = 'org.oneplus13.nfc.poll'


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return '?'


def storage_snapshot(block):
    # On dodge the six internal LUNs occupy sda through sdf.
    nodes = [p for p in block.glob('sd*') if re.fullmatch(r'sd[a-f]\d*', p.name)]
    disks = [p for p in nodes if len(p.name) == 3]
    ro = sum(read(p / 'ro') == '1' for p in nodes)
    dirty = []
    for node in nodes:
        stats = read(node / 'stat').split()
        if len(stats) < 15 or any(stats[i] != '0' for i in (4, 6, 11, 13)):
            dirty.append(node.name)
    return dict(readonly=ro, nodes=len(nodes), disks=len(disks), dirty=dirty,
                ok=len(disks) == 6 and ro == len(nodes) == 145 and not dirty)


def storage(block):
    data = storage_snapshot(block)
    print(f'UFS RO {data["readonly"]}/{data["nodes"]} (expected 145), '
          f'LUN {data["disks"]}/6, write/discard nonzero or unknown {data["dirty"]}')
    return data['ok']


def thermal_snapshot(root):
    expected = {('95000', 'passive'), ('105000', 'passive'), ('115000', 'critical')}
    zones = {}
    for zone in root.glob('thermal_zone*'):
        name = read(zone / 'type')
        if name.startswith(('cpu-', 'cpuss-')):
            trips = {(read(p), read(p.with_name(p.name[:-4] + 'type')))
                     for p in zone.glob('trip_point_*_temp')}
            zones[name] = expected <= trips
    bad = [name for name, ok in zones.items() if not ok]
    return dict(zones=len(zones), matched=sum(zones.values()), bad=bad,
                ok=len(zones) == 20 and not bad)


def thermal(root):
    data = thermal_snapshot(root)
    print(f'CPU 95/105°C passive, 115°C critical {data["matched"]}/20, '
          f'mismatch {data["bad"]}')
    return data['ok']


def battery_snapshot():
    fields = ('capacity', 'status', 'state_of_health', 'cycle_count',
              'temp', 'voltage_now', 'current_now', 'charge_full_design', 'charge_full')
    return [dict(name=p.name, **{k: read(p / k) for k in fields})
            for p in sorted((SYS / 'power_supply').glob('*')) if read(p / 'type') == 'Battery']


def connectivity_snapshot():
    wifi = [dict(name=p.name, state=read(p / 'operstate'))
            for p in sorted((SYS / 'net').glob('*'))
            if (p / 'phy80211').exists() or (p / 'wireless').exists()]
    bt = [p.name for p in sorted((SYS / 'bluetooth').glob('hci[0-9]*'))]
    rfkill = [dict(type=read(p / 'type'), soft=read(p / 'soft'), hard=read(p / 'hard'))
              for p in sorted((SYS / 'rfkill').glob('rfkill*'))]
    iio = [read(p / 'name') for p in (SYS.parent / 'bus/iio/devices').glob('iio:device*')]
    rpc = [p.name for p in sorted(DEV.glob('fastrpc*'))]
    powered = {name: dbus_boolean('org.bluez', '/org/bluez/' + name,
                                  'org.bluez.Adapter1', 'Powered') for name in bt}
    accelerometer = dbus_boolean('net.hadess.SensorProxy', '/net/hadess/SensorProxy',
                                 'net.hadess.SensorProxy', 'HasAccelerometer')
    return dict(wifi=wifi, bluetooth=bt, bluetooth_powered=powered,
                accelerometer_registered=accelerometer, rfkill=rfkill, iio=iio, fastrpc=rpc)


def dbus_boolean(service, path, interface, prop):
    """Query an existing standard D-Bus service without starting one or claiming sensors."""
    if not shutil.which('busctl'):
        return None
    try:
        result = subprocess.run(['busctl', '--system', '--auto-start=no', '--timeout=1',
                                 'get-property', service, path, interface, prop],
                                capture_output=True, text=True, timeout=2)
        if result.returncode == 0 and result.stdout.strip() in ('b true', 'b false'):
            return result.stdout.strip() == 'b true'
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def usb_snapshot():
    def group(name, fields):
        return [dict(name=p.name, **{key: read(p / key) for key in fields})
                for p in sorted((SYS / name).glob('*')) if p.is_dir()]
    devices = []
    for p in sorted((SYS.parent / 'bus/usb/devices').glob('*')):
        if (p / 'idVendor').exists():
            devices.append(dict(name=p.name, vendor=read(p / 'idVendor'),
                                product_id=read(p / 'idProduct'), product=read(p / 'product'),
                                speed=read(p / 'speed'), authorized=read(p / 'authorized')))
    power = group('power_supply', ('type', 'online', 'status', 'usb_type',
                                   'voltage_now', 'current_now'))
    ucsi = []
    for bus in ('platform', 'auxiliary'):
        for driver in (SYS.parent / f'bus/{bus}/drivers').glob('*ucsi*'):
            ucsi.extend(p.name for p in driver.iterdir()
                        if p.is_symlink() and p.name not in ('module', 'subsystem'))
    return dict(roles=group('usb_role', ('role',)),
                typec=group('typec', ('data_role', 'power_role', 'port_type', 'power_operation_mode')),
                udc=group('udc', ('state', 'current_speed')), devices=devices, power=power,
                ucsi=ucsi)


def ir_cooldown_remaining():
    remaining = IR_COOLDOWN_S - (time.monotonic() - _last_ir)
    return math.ceil(remaining) if remaining > 0 else 0


def desktop_allowed():
    if os.geteuid() == 0 or not os.access(HELPER, os.X_OK) or not os.access('/usr/bin/pkexec', os.X_OK):
        return False
    try:
        # Fields after the closing comm parenthesis start at field 3; starttime is 22.
        start = Path('/proc/self/stat').read_text().rsplit(')', 1)[1].split()[19]
        subject = f'{os.getpid()},{start},{os.getuid()}'
        return subprocess.run(['/usr/bin/pkcheck', '--action-id', POLICY, '--process', subject],
                              timeout=2, capture_output=True).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def desktop_nfc():
    if has_capability(12) or not os.access(HELPER, os.X_OK):
        return nfc()
    result = subprocess.run([HELPER],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True)
    require(result.returncode == 0, result.stderr.strip() or 'NFC discovery refused')
    targets = json.loads(result.stdout)
    print('\n'.join(format_target(t) for t in targets) or 'No NFC tag in 5 s')


def permissions_snapshot():
    lirc = [dict(path=str(p), writable=os.access(p, os.W_OK))
            for p in sorted(DEV.glob('lirc[0-9]*')) if p.is_char_device()]
    leds = []
    for p in sorted((SYS / 'leds').glob('*:flash*')):
        fields = [p / ('flash_' + key) for key in ('timeout', 'brightness', 'strobe')]
        leds.append(dict(name=p.name, writable=all(os.access(f, os.W_OK) for f in fields),
                         present=all(f.is_file() for f in fields),
                         timeout=read(fields[0]), current=read(fields[1]),
                         strobe=read(fields[2]), fault=read(p / 'flash_fault')))
    return dict(ir=lirc, nfc=[p.name for p in sorted((SYS / 'nfc').glob('nfc*'))],
                cap_net_admin=has_capability(12), flash=leds, root=os.geteuid() == 0,
                desktop_allowed=desktop_allowed())


def snapshot():
    """Shared, read-only model for the on-demand GTK viewer."""
    return dict(storage=storage_snapshot(SYS / 'block'),
                thermal=thermal_snapshot(SYS / 'thermal'), batteries=battery_snapshot(),
                connectivity=connectivity_snapshot(), usb=usb_snapshot(),
                permissions=permissions_snapshot())


def health():
    ok = storage(SYS / 'block')
    ok &= thermal(SYS / 'thermal')
    batteries = [p for p in (SYS / 'power_supply').glob('*') if read(p / 'type') == 'Battery']
    fields = ('capacity', 'state_of_health', 'cycle_count',
              'charge_full_design', 'charge_full', 'charge_counter')
    for p in batteries:
        values = {k: read(p / k) for k in fields}
        print(p.name, '(%, firmware SOH %, cycles, µAh)', values)
        ok &= all(values[k] != '?' for k in fields[:3])
    wifi = [p for p in (SYS / 'net').glob('*') if (p / 'phy80211').exists()
            or (p / 'wireless').exists()]
    bt = list((SYS / 'bluetooth').glob('hci[0-9]*'))
    print('Wi-Fi', [(p.name, read(p / 'operstate')) for p in wifi], 'BT', [p.name for p in bt])
    for p in (SYS / 'rfkill').glob('rfkill*'):
        print(read(p / 'type'), 'soft/hard blocked', read(p / 'soft'), read(p / 'hard'))
    sensors = [read(p / 'name') for p in Path('/sys/bus/iio/devices').glob('iio:device*')]
    rpc = sorted(p.name for p in DEV.glob('fastrpc*'))
    print('IIO', sensors, 'FastRPC (transport only)', rpc)
    require(ok and batteries and wifi and bt and (sensors or rpc),
            'incomplete health snapshot, check missing nodes/permissions')


def endpoint(source=False, receiver=False):
    kind = 'sources' if source else 'sinks'
    listing = subprocess.check_output(['pactl', 'list', 'short', kind], text=True, timeout=4)
    names = [row.split()[1] for row in listing.splitlines() if len(row.split()) >= 2]
    pattern = 'earpiece|receiver' if receiver else ('mic' if source else 'speaker')
    matches = [n for n in names if n.startswith('alsa_') and '.monitor' not in n
               and re.search(pattern, n, re.I)]
    require(len(matches) == 1, f'no unique built-in {pattern} in {kind}, check UCM/session')
    return matches[0]


def tone(channel, level=1800):
    samples = array.array('h')
    for i in range(RATE // 2):
        ramp = min(i, RATE // 2 - i, 480) / 480
        v = int(level * ramp * math.sin(2 * math.pi * 660 * i / RATE))
        samples.extend((v, 0) if channel == 0 else (0, v))
    return samples.tobytes()


def audio_command(record, device):
    channels = 2
    if device:
        return ['parec' if record else 'pacat', '--raw', '--format=s16le',
                f'--rate={RATE}', f'--channels={channels}', '--device=' + device,
                '--client-name=OnePlus13-test', '--stream-name=hardware-check']
    return ['arecord' if record else 'aplay', '-q', '-D', 'default', '-t', 'raw',
            '-f', 'S16_LE', '-r', str(RATE), '-c', str(channels)] + (['-d', '3'] if record else [])


def pcm_levels(samples):
    require(samples, 'empty microphone recording')
    peak = max(map(abs, samples))
    rms = math.sqrt(sum(v * v for v in samples) / len(samples))
    return peak, rms


def capture_recording(device, progress=None):
    # Keep the complete recording in memory. Stop the client before playback.
    pcm = bytearray()
    size = 3 * RATE * 4  # stereo S16_LE
    metered = 0
    with subprocess.Popen(audio_command(True, device), stdout=subprocess.PIPE) as proc:
        try:
            deadline = time.monotonic() + 6
            while len(pcm) < size:
                ready = select.select([proc.stdout], [], [], max(0, deadline - time.monotonic()))[0]
                require(ready, 'mic timeout')
                data = os.read(proc.stdout.fileno(), min(8192, size - len(pcm)))
                require(data, 'short mic recording')
                pcm.extend(data)
                end = len(pcm) // 4 * 4
                if progress and end > metered:
                    chunk = array.array('h', pcm[metered:end])
                    metered = end
                    level_peak, level_rms = pcm_levels(chunk)
                    progress(end / size, level_peak, level_rms)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=1)
    samples = array.array('h', pcm)
    peak, rms = pcm_levels(samples)
    seconds = len(samples) / (2 * RATE)
    left, right = samples[::2], samples[1::2]
    levels = (pcm_levels(left), pcm_levels(right))
    print(f'Microphone {seconds:.2f} s, stereo', flush=True)
    for channel, (pk, avg) in enumerate(levels, 1):
        rms_db = f'{20 * math.log10(avg / 32768):.1f}' if avg else '-inf'
        peak_db = f'{20 * math.log10(pk / 32768):.1f}' if pk else '-inf'
        print(f'CH{channel} RMS {avg:.2f} ({rms_db} dBFS), peak {pk} ({peak_db} dBFS)',
              flush=True)
    require(peak, 'silent mic, check mute and route')
    warning = ''
    if not all(pk for pk, _ in levels):
        warning = '一路全静音，请检查录音路由'
    elif left == right:
        warning = '两路采样完全相同，无法确认声道独立'
    if warning:
        print(warning, flush=True)
    gain = min(1, 2400 / peak)
    print(f'Playback gain {gain:.4f}, limiter only, no automatic amplification. '
          'Nonzero samples alone do not verify acoustic microphone response.', flush=True)
    # A compact per-10-ms peak envelope, kept in RAM with the playback data.
    envelope = [max(map(abs, samples[i:i + 960])) / 32768
                for i in range(0, len(samples), 960)]
    playback = array.array('h', (int(x * gain) for x in samples)).tobytes()
    return dict(pcm=playback, peak=peak, rms=rms, gain=gain, envelope=envelope,
                seconds=seconds, levels=levels, warning=warning)


def capture(device):
    return capture_recording(device)['pcm']


def play_channel(channel, receiver=False):
    require(channel in (0, 1), 'speaker channel must be left or right')
    require(os.geteuid() != 0, 'audio uses the desktop user PipeWire session without sudo')
    pulse = shutil.which('pactl')
    require(pulse or not receiver, 'receiver requires a separate UCM sink')
    sink = endpoint(receiver=receiver) if pulse else None
    subprocess.run(audio_command(False, sink), input=tone(channel, 350 if receiver else 1800),
                   check=True, timeout=4)
    print(sink or 'default', 'left' if channel == 0 else 'right')


def record_microphone(progress=None):
    require(os.geteuid() != 0, 'record as the desktop user without sudo')
    source = endpoint(source=True) if shutil.which('pactl') else None
    print('Record 3 s', source or 'default', flush=True)
    return capture_recording(source, progress)


def playback_recording(recording):
    require(os.geteuid() != 0, 'play as the desktop user without sudo')
    sink = endpoint() if shutil.which('pactl') else None
    require(recording and recording.get('pcm'), 'no recording in RAM')
    subprocess.run(audio_command(False, sink), input=recording['pcm'], check=True, timeout=7)


def audio(mic=False, receiver=False):
    # Never touch mixer controls, global defaults, profiles or port selection.
    require(os.geteuid() != 0,
            'audio uses the desktop user PipeWire session. Run speaker/mic without sudo')
    pulse = shutil.which('pactl')
    require(pulse or not receiver, 'receiver requires a separate UCM sink')
    sink = endpoint(receiver=receiver) if pulse else None
    if not pulse:
        print('Using ALSA default route')
    player = audio_command(False, sink)
    if mic:
        source = endpoint(source=True) if pulse else None
        print('Record 3 s', source or 'default', flush=True)
        subprocess.run(player, input=capture(source), check=True, timeout=7)
    else:
        for channel, label in enumerate(('left', 'right')):
            print(sink or 'default', label, flush=True)
            subprocess.run(player, input=tone(channel, 350 if receiver else 1800),
                           check=True, timeout=4)


def nec_frames():
    full = [9000, 4500]
    for byte in (0x34, 0xcb, 0x56, 0xa9):
        for bit in range(8):
            full.extend((560, 1690 if byte & (1 << bit) else 560))
    full.append(560)
    return [full] + [[9000, 2250, 560]] * 8


def ir():
    global _last_ir
    require(not ir_cooldown_remaining(), 'IR cooling down, wait 5 seconds before another test')
    errors = []
    for dev in sorted(DEV.glob('lirc[0-9]*')):
        if not dev.is_char_device():
            continue
        transmitting = False
        try:
            handle = os.fdopen(os.open(dev, os.O_WRONLY | os.O_NOFOLLOW), 'wb', buffering=0)
            with handle:
                # Linux asm-generic LIRC u32 ioctls. Test capabilities before TX.
                caps = array.array('I', [0])
                fcntl.ioctl(handle, 0x80046900, caps)
                print(dev, 'LIRC features', hex(caps[0]), flush=True)
                if caps[0] & 0x302 != 0x302:
                    errors.append(f'{dev} lacks pulse/carrier/duty support')
                    continue
                for request, value in ((0x11, 2), (0x13, 38000), (0x15, 33)):
                    fcntl.ioctl(handle, 0x40046900 | request, struct.pack('I', value))
                transmitting = True
                try:
                    send_nec(handle)
                finally:
                    _last_ir = time.monotonic()
                print(dev, 'NEC 38 kHz 33%, 1 s')
                return
        except OSError as exc:
            detail = str(exc)
            if exc.errno in (errno.EACCES, errno.EPERM):
                detail += ' (check this LIRC node ACL or use sudo for ir only)'
            errors.append(f'{dev}: {detail}')
            if transmitting:
                break
    require(errors, 'no LIRC transmitter character device found')
    raise RuntimeError(f'no usable LIRC transmitter {errors}')


def send_nec(handle):
    start = time.monotonic()
    budget = 0
    for i, frame in enumerate(nec_frames()):
        budget += sum(frame[::2])
        require(len(frame) % 2 and min(frame) > 0 and max(frame) <= 9000
                and sum(frame) < 70000 and budget <= 110000, 'unsafe IR frame')
        target = start + i * 0.11
        time.sleep(max(0, target - time.monotonic()))
        require(time.monotonic() <= target + 0.015, 'late IR frame, abort')
        data = array.array('I', frame).tobytes()
        require(handle.write(data) == len(data), 'short LIRC write')
    time.sleep(max(0, start + 1 - time.monotonic()))


def put(path, value):
    with path.open('w') as f:
        f.write(str(value) + '\n')
    require(read(path) == str(value), f'{path} failed readback')


def flash():
    leds = sorted((SYS / 'leds').glob('*:flash*'))
    require(leds and all(read(p / 'brightness') == read(p / 'flash_strobe') == '0'
                         for p in leds), 'flash absent, busy or missing hardware timer')
    led = leds[0]
    timeout, current, strobe = (led / ('flash_' + k) for k in ('timeout', 'brightness', 'strobe'))
    denied = [str(p) for p in (timeout, current, strobe) if not os.access(p, os.W_OK)]
    require(not denied,
            'flash needs write permission on ' + ', '.join(denied) +
            '. Run only flash with sudo. No flash settings were changed')
    old_t, old_i = int(read(timeout)), int(read(current))
    # No torch fallback. Require exact, low hardware limits before enabling.
    require(0 < old_t and 0 < old_i, 'invalid saved LED configuration')
    with contextlib.ExitStack() as cleanup:
        cleanup.callback(put, timeout, old_t)
        put(timeout, FLASH_TIMEOUT_US)
        cleanup.callback(put, current, old_i)
        put(current, FLASH_CURRENT_UA)  # two PM8550 channels at 12.5 mA each
        cleanup.callback(put, strobe, 0)
        put(strobe, 1)
        time.sleep(0.02)
    print(led.name, '25 mA, requested hardware timeout 20 ms, off, fault',
          read(led / 'flash_fault'))


# Linux generic netlink (include/uapi/linux/{genetlink,nfc}.h).
def attr(kind, data):
    if isinstance(data, int):
        data = struct.pack('I', data)
    return struct.pack('HH', len(data) + 4, kind) + data + bytes(-len(data) % 4)


def attributes(data):
    result = {}
    while data:
        size, kind = struct.unpack_from('HH', data)
        require(4 <= size <= len(data), 'invalid netlink attribute')
        result[kind & 0x3fff] = data[4:size]
        data = data[(size + 3) & ~3:]
    return result


def u32(data):
    return struct.unpack('I', data)[0]


class Nfc:
    def __init__(self, sock):
        self.sock = sock
        self.seq = 0
        self.found = set()
        self.family = 16  # GENL_ID_CTRL
        family, = self.request(3, attr(2, b'nfc\0'))
        self.family, = struct.unpack('H', family[1])
        for group in attributes(family[7]).values():
            fields = attributes(group)
            if fields[1].rstrip(b'\0') == b'events':
                sock.setsockopt(270, 1, u32(fields[2]))  # NETLINK_ADD_MEMBERSHIP
                break
        else:
            raise RuntimeError('NFC event group unavailable')

    def receive(self, deadline):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('NFC deadline')
        self.sock.settimeout(remaining)
        data, sender = self.sock.recvfrom(65536)
        require(sender[0] == 0, 'unexpected netlink peer')
        while data:
            size, kind, flags, seq, _ = struct.unpack_from('IHHII', data)
            require(16 <= size <= len(data) and not flags & 16, 'invalid/interrupted dump')
            body = data[16:size]
            data = data[(size + 3) & ~3:]
            if seq == 0 and kind == self.family and body[:1] == b'\x09':
                self.found.add(u32(attributes(body[4:])[1]))
            elif seq == self.seq:
                yield kind, body

    def request(self, cmd, fields=b'', dump=False):
        self.seq += 1
        flags = 0x301 if dump else 5  # REQUEST | DUMP or ACK
        header = struct.pack('IHHIIBBH', 20 + len(fields), self.family, flags,
                             self.seq, 0, cmd, 1, 0)
        self.sock.sendto(header + fields, (0, 0))
        results = []
        deadline = time.monotonic() + 2
        while True:
            for kind, body in list(self.receive(deadline)):
                if kind in (2, 3):  # NLMSG_ERROR (including ACK), NLMSG_DONE
                    err = struct.unpack_from('i', body)[0] if body else 0
                    if err:
                        raise OSError(-err, os.strerror(-err))
                    return results
                if kind == self.family:
                    results.append(attributes(body[4:]))

    def poll(self, quiet=False):
        devices = self.request(1, dump=True)
        require(devices, 'NCI not registered')
        dev = devices[0]
        index = u32(dev[1])
        fields = attr(1, index)
        mask = u32(dev[3]) & 0xde  # passive tags only, no NFC-DEP or target mode
        print('NCI', dev[2].rstrip(b'\0').decode(), 'protocols', hex(mask))
        require(mask, 'no supported tag protocols')
        require(dev.get(12) == b'\0', 'controller powered/possibly owned, leaving untouched')
        self.request(2, fields)  # DEV_UP
        try:
            self.request(6, fields + attr(3, mask))  # START_POLL
            try:
                deadline = time.monotonic() + 5
                while index not in self.found:
                    try:
                        list(self.receive(deadline))
                    except TimeoutError:
                        if not quiet:
                            print('No NFC tag in 5 s')
                        return []
                targets = [nfc_target(t) for t in self.request(8, fields, dump=True)]
                if not quiet:
                    for target in targets:
                        print(format_target(target))
                return targets
            finally:
                try:
                    self.request(7, fields)
                except OSError as exc:
                    if exc.errno != errno.EINVAL:  # RF discovery already stopped on tag detection
                        raise
        finally:
            self.request(3, fields)  # DEV_DOWN only after our own DEV_UP


def nfc(quiet=False):
    nodes = sorted((SYS / 'nfc').glob('nfc*'))
    chars = [p.name for pattern in ('nfc*', 'nci*', 'pn5*', 'st21*', 'nxp*')
             for p in DEV.glob(pattern) if p.is_char_device()]
    print('NFC class', [p.name for p in nodes], 'raw nodes (untouched)', chars)
    for p in nodes:
        parent = p.resolve().parent.parent
        driver = parent / 'driver'
        print(p.name, read(parent / 'name'), driver.resolve().name if driver.exists() else '?')
    if shutil.which('busctl'):
        bus = subprocess.run(['busctl', '--system', '--no-pager', '--acquired', 'list'],
                             timeout=2, capture_output=True, text=True)
        if any(line.split()[:1] == ['org.neard'] for line in bus.stdout.splitlines()):
            raise RuntimeError('neard owns NFC, use its existing session')
    require(nodes, 'no kernel NFC device, cannot safely poll raw vendor nodes')
    require(has_capability(12),
            'NFC polling requires CAP_NET_ADMIN. Run only nfc with sudo. '
            'Changing device-node permissions does not grant this capability')
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 16) as sock:
        sock.bind((0, 0))
        return Nfc(sock).poll(quiet)


def nfc_target(target):
    protocols = {1: 'Jewel', 2: 'MIFARE', 3: 'FeliCa', 4: 'ISO14443-A',
                 6: 'ISO14443-B', 7: 'ISO15693'}
    mask = u32(target[3]) if 3 in target else 0
    names = [name for bit, name in protocols.items() if mask & (1 << bit)]
    uid = target.get(7) or target.get(27)
    kind = 'UID'
    if not uid and len(target.get(8, b'')) >= 4:
        uid, kind = target[8][:4], 'PUPI'
    if not uid and len(target.get(9, b'')) >= 9:
        uid, kind = target[9][1:9], 'IDm'
    return dict(index=u32(target[4]), protocols=names, mask=mask, kind=kind,
                identifier=uid.hex(':') if uid else None)


def format_target(target):
    return (f'Tag {target["index"]} protocol {" / ".join(target["protocols"]) or hex(target["mask"])} '
            f'{target["kind"]} {target["identifier"] or "not exposed"}')


def has_capability(number):
    try:
        status = Path('/proc/self/status').read_text()
        value = re.search(r'^CapEff:[ \t]*([0-9a-fA-F]+)$', status, re.M)
        return bool(value and int(value[1], 16) & (1 << number))
    except OSError:
        return False


def check_only(test):
    """Read discovery and access state without transmitting, recording or polling."""
    if test == 'health':
        health()
    elif test in ('speaker', 'mic', 'receiver'):
        require(os.geteuid() != 0, 'check audio as the desktop user without sudo')
        print('Audio endpoint', endpoint(source=test == 'mic', receiver=test == 'receiver'))
    elif test == 'ir':
        nodes = [p for p in sorted(DEV.glob('lirc[0-9]*')) if p.is_char_device()]
        require(nodes, 'no LIRC transmitter character device found')
        supported = False
        for p in nodes:
            fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                caps = array.array('I', [0])
                fcntl.ioctl(fd, 0x80046900, caps, True)
                capable = caps[0] & 0x302 == 0x302
                supported |= capable
                print(p, 'LIRC features', hex(caps[0]),
                      'transmit access', os.access(p, os.W_OK))
            finally:
                os.close(fd)
        require(supported, 'no LIRC pulse/carrier/duty transmitter found')
    elif test == 'nfc':
        nodes = sorted((SYS / 'nfc').glob('nfc*'))
        print('NFC class', [p.name for p in nodes],
              'CAP_NET_ADMIN for polling', has_capability(12))
        require(nodes, 'no kernel NFC device registered')
    elif test == 'flash':
        nodes = sorted((SYS / 'leds').glob('*:flash*'))
        require(nodes, 'no flash LED class device found')
        for p in nodes:
            fields = [p / ('flash_' + k) for k in ('timeout', 'brightness', 'strobe')]
            require(all(f.is_file() for f in fields), 'flash attributes missing')
            print(p.name, {f.name: read(f) for f in fields},
                  'write access', all(os.access(f, os.W_OK) for f in fields))


TESTS = {
    'health': (health, 'UFS 145 RO, battery, CPU trips, Wi-Fi/BT, sensors'),
    'speaker': (audio, 'quiet L/R tone, no mixer changes'),
    'mic': (lambda: audio(mic=True), '3 s RAM recording and playback'),
    'ir': (ir, 'NEC 34/56, 38 kHz 33%, 1 s'),
    'nfc': (nfc, 'NCI passive tag discovery only, 5 s'),
    'flash': (flash, 'one LED, 25 mA, 20 ms hardware timeout'),
    'receiver': (lambda: audio(receiver=True), 'optional low-level separate receiver sink'),
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('test', nargs='?', choices=TESTS)
    parser.add_argument('--all', action='store_true', help='all except receiver')
    parser.add_argument('--dry-run', action='store_true', help='print only, no hardware access')
    parser.add_argument('--check', action='store_true',
                        help='read discovery/permissions only, no audio, IR, NFC poll or flash')
    args = parser.parse_args(argv)
    if args.all and args.test:
        parser.error('choose --all or a single test')
    selected = [k for k in TESTS if k != 'receiver'] if args.all else [args.test]
    if not args.test and not args.all:
        for i, (name, (_, desc)) in enumerate(TESTS.items(), 1):
            print(i, name, desc)
        choice = input('Choose test number/name or q to quit > ').strip()
        if choice in ('', 'q'):
            return 0
        if choice.isdecimal() and 1 <= int(choice) <= len(TESTS):
            choice = list(TESTS)[int(choice) - 1]
        if choice not in TESTS:
            parser.error('unknown test')
        selected = [choice]
    failed = False
    for name in selected:
        action, desc = TESTS[name]
        print('[dry-run]' if args.dry_run else '[test]', name, desc, flush=True)
        if args.dry_run:
            continue
        try:
            if args.check:
                check_only(name)
            elif not args.all and name == 'nfc':
                desktop_nfc()
            else:
                action()
        except (OSError, ValueError, RuntimeError, struct.error, KeyError,
                subprocess.SubprocessError) as exc:
            print(name, 'not ready or failed -', exc, file=sys.stderr)
            failed = True
    return int(failed)


def interrupted(signum, frame):
    raise KeyboardInterrupt


if __name__ == '__main__':
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, interrupted)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
