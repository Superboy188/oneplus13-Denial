#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""On-demand GTK 3 hardware checks using hw-test-demo.py as the only backend.

No service, installation, privilege escalation or recording files are used.
GTK is imported only when opening the window, so model tests work offline.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import contextlib
import importlib.util
import json
import math
from pathlib import Path
import queue
import signal
import subprocess
import time


def load_backend():
    spec = importlib.util.spec_from_file_location('oneplus13_hw_demo',
                                                 Path(__file__).with_name('hw-test-demo.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def dbfs(value):
    return 20 * math.log10(value / 32768) if value > 0 else -math.inf


def level_text(peak, rms):
    return f'RMS {dbfs(rms):.1f} dBFS  ·  峰值 {dbfs(peak):.1f} dBFS'


def recording_text(recording):
    rows = [f'通道 {i} · {level_text(*levels)}'
            for i, levels in enumerate(recording['levels'], 1)]
    if recording['warning']:
        rows.append(recording['warning'])
    return '\n'.join(rows)


def health_text(data):
    storage, thermal = data['storage'], data['thermal']
    result = [f'UFS 只读 {storage["readonly"]}/{storage["nodes"]} · 预期 145 · '
              f'LUN {storage["disks"]}/6',
              '写入 / discard 均为 0' if storage['ok'] else
              '存储基线未通过，请查看节点数、只读状态及写入计数',
              f'CPU 温控 {thermal["matched"]}/20 · 95 / 105°C 被动 · 115°C 临界']
    if not thermal['ok']:
        result.append('温控基线未通过，缺失或不匹配 ' + ', '.join(thermal['bad']))
    for battery in data['batteries']:
        result += [f'电池 {battery["name"]} · {battery["capacity"]}% · {battery["status"]}',
                   f'固件 SOH {battery["state_of_health"]}% · '
                   f'循环 {battery["cycle_count"]} 次']
    result.append('双电芯整包上报，不拆算或虚构单电芯数据')
    conn = data['connectivity']
    wifi = ' / '.join(f'{p["name"]} {p["state"]}' for p in conn['wifi']) or '未发现接口'
    result += ['Wi-Fi · ' + wifi,
               '蓝牙控制器 · ' + (' / '.join(conn['bluetooth']) or '未发现')]
    state = {True: '已上电', False: '未上电', None: '未确认'}
    for name, powered in conn.get('bluetooth_powered', {}).items():
        result.append(name + ' · ' + state[powered])
    for rfkill in conn['rfkill']:
        if rfkill['soft'] != '0' or rfkill['hard'] != '0':
            result.append(f'{rfkill["type"]} 封锁状态 soft={rfkill["soft"]} hard={rfkill["hard"]}')
    result += ['IIO · ' + (' / '.join(conn['iio']) or '未发现'),
               'FastRPC · ' + (' / '.join(conn['fastrpc']) or '未发现'),
               'SensorProxy 加速度计 · ' +
               {True: '已注册，未主动采样', False: '未注册', None: '未确认'}.get(
                   conn.get('accelerometer_registered'), '未确认'),
               'ADC / FastRPC 存在不能证明加速度计等运动传感器正常']
    return '\n'.join(result)


def usb_text(data):
    result = [f'{p["name"]} · 角色 {p["role"]}' for p in data['roles']]
    result += [f'{p["name"]} · 数据 {p["data_role"]} · 供电 {p["power_role"]}'
               for p in data['typec'] if p['data_role'] != '?']
    result += [f'UDC {p["state"]} · {p["current_speed"]}' for p in data['udc']]
    result.append('UCSI 绑定 · ' + (' / '.join(data['ucsi']) or '未发现标准绑定节点'))
    result.append('USB 设备')
    result += [f'{p["name"]} · {p["vendor"]}:{p["product_id"]} · '
               f'{p["product"]} · {p["speed"]} Mb/s' for p in data['devices']]
    if not data['devices']:
        result.append('当前没有 host 设备枚举，device 角色下可为正常状态')
    result += [f'{p["name"]} · {p["type"]} · online {p["online"]} · {p["status"]}'
               for p in data['power']]
    result.append('只读刷新，不切换角色、不挂载或写入 USB 存储')
    return '\n'.join(result)


def access_state(permissions):
    ir = permissions['ir']
    nfc = permissions['nfc']
    flash = permissions['flash']
    allowed = permissions.get('desktop_allowed', False)
    return dict(
        ir=(any(p['writable'] for p in ir),
            ' / '.join(p['path'] + (' · 可写' if p['writable'] else ' · 无写权限')
                       for p in ir) or '未发现 LIRC 发射节点'),
        nfc=(bool(nfc and (allowed or permissions['cap_net_admin'])),
             ' / '.join(nfc) + (' · 本机免密码自检' if allowed else
                               ' · CAP_NET_ADMIN 已具备' if permissions['cap_net_admin']
                               else ' · 需管理员 CAP_NET_ADMIN') if nfc else '未发现 nfc0'),
        flash=(bool(flash and flash[0]['present'] and flash[0]['writable']),
               '\n'.join(f'{p["name"]} · timeout {p["timeout"]} µs · '
                         f'电流 {p["current"]} µA · strobe {p["strobe"]} · '
                         f'fault {p["fault"]} · ' + ('可写' if p['writable'] else '无写权限')
                         for p in flash) or '未发现标准闪光灯节点'))


def waveform_pixels(envelope, width=264, height=64):
    """RGB peak envelope, visually normalized only. Does not alter playback."""
    pixels = bytearray(bytes((239, 244, 244)) * width * height)
    def pixel(x, y, color):
        offset = (y * width + x) * 3
        pixels[offset:offset + 3] = bytes(color)
    mid = height // 2
    for x in range(width):
        pixel(x, mid, (197, 210, 210))
    scale = max(envelope, default=0)
    if scale:
        for x in range(width):
            first = x * len(envelope) // width
            last = max(first + 1, (x + 1) * len(envelope) // width)
            peak = max(envelope[first:last], default=0)
            extent = min(mid - 2, round(peak / scale * (mid - 2)))
            for y in range(mid - extent, mid + extent + 1):
                pixel(x, y, (25, 128, 120))
    return bytes(pixels)


class LogWriter:
    def __init__(self, emit):
        self.emit = emit
        self.buffer = ''

    def write(self, text):
        self.buffer += text
        while '\n' in self.buffer:
            line, self.buffer = self.buffer.split('\n', 1)
            self.emit(('log', line[:2000]))
        return len(text)

    def flush(self):
        if self.buffer:
            self.emit(('log', self.buffer[:2000]))
            self.buffer = ''


class Session:
    """One bounded action at a time. The GUI stays alive until cleanup finishes."""
    ACTIONS = ('snapshot', 'health', 'left', 'right', 'receiver', 'mic', 'play', 'ir', 'nfc', 'flash')

    def __init__(self, backend):
        self.backend = backend
        self.events = queue.Queue()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='hw-check')
        self.busy = False
        self.active = None
        self.pending = None
        self.closing = False
        self.recording = None
        self.receiver_checked = False
        self.receiver = None

    def perform(self, action):
        b = self.backend
        if action == 'snapshot':
            data = b.snapshot()
            if not self.receiver_checked:
                self.receiver_checked = True
                try:
                    self.receiver = b.endpoint(receiver=True)
                except (OSError, RuntimeError, subprocess.SubprocessError):
                    pass
            data['receiver'] = self.receiver
            return data
        if action == 'health':
            b.health()
            return self.perform('snapshot')
        if action in ('left', 'right', 'receiver'):
            b.play_channel(1 if action == 'right' else 0, receiver=action == 'receiver')
        elif action == 'mic':
            self.recording = None
            def progress(fraction, peak, rms):
                self.events.put(('level', fraction, peak, rms))
            self.recording = b.record_microphone(progress)
            return self.recording
        elif action == 'play':
            b.playback_recording(self.recording)
        elif action == 'ir':
            b.ir()
        elif action == 'nfc':
            b.desktop_nfc()
        elif action == 'flash':
            b.flash()
        else:
            raise ValueError('Unknown hardware action')

    def start(self, action):
        if action not in self.ACTIONS:
            raise ValueError('Unknown hardware action')
        if self.closing:
            return False
        if self.busy:
            if self.active == 'snapshot' and action != 'snapshot' and self.pending is None:
                self.pending = action
                return True
            return False
        self.busy = True
        self.active = action
        self.executor.submit(self._run, action)
        return True

    def _run(self, action):
        writer = LogWriter(self.events.put)
        result, error = None, None
        try:
            with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
                result = self.perform(action)
        except Exception as exc:
            error = f'{type(exc).__name__} · {exc}'
        finally:
            writer.flush()
            self.events.put(('done', action, result, error))

    def finish(self):
        self.busy = False
        self.active = None
        pending, self.pending = self.pending, None
        if pending and not self.closing:
            self.start(pending)

    def close(self):
        self.closing = True
        self.pending = None
        if self.busy:
            return False
        self.recording = None
        self.executor.shutdown(wait=True)
        return True


def window(backend, smoke=False):
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk, Gdk, GLib, GdkPixbuf

    GLib.set_prgname('oneplus13-hardware-check')
    GLib.set_application_name('硬件自检')
    session = Session(backend)
    win = Gtk.Window(title='硬件自检')
    win.set_default_size(360, 760)
    css = Gtk.CssProvider()
    css.load_from_data(b'''
        .hw-title { font-size: 22px; font-weight: bold; }
        .hw-subtitle { opacity: 0.72; }
        .hw-card { border-radius: 12px; border: 1px solid alpha(@theme_fg_color, 0.16);
                   background-color: alpha(@theme_base_color, 0.6); }
        .hw-card-title { font-size: 16px; font-weight: bold; }
        .hw-note { opacity: 0.78; font-size: 12px; }
        .hw-button { min-height: 36px; padding: 4px 8px; }
        .hw-status { padding: 8px; border-radius: 8px;
                     background-color: alpha(@theme_selected_bg_color, 0.12); }
    ''')
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    root.set_border_width(16)
    win.add(root)

    def label(text='', style=None):
        item = Gtk.Label(label=text, xalign=0)
        item.set_line_wrap(True)
        item.set_max_width_chars(34)
        if style:
            item.get_style_context().add_class(style)
        return item

    root.pack_start(label('硬件自检', 'hw-title'), False, False, 0)
    root.pack_start(label('沿用电池详情的 GTK 3 · 按需运行', 'hw-subtitle'), False, False, 0)
    root.pack_start(label('不写手机分区 · 不切 USB 角色 · 关闭后退出', 'hw-note'), False, False, 0)
    status = label('正在读取设备状态…', 'hw-status')
    root.pack_start(status, False, False, 0)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    root.pack_start(scroll, True, True, 0)
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    content.set_margin_end(4)
    scroll.add(content)
    controls, gates, state_labels, result_labels = {}, {}, {}, {}
    source_ids = []
    rendered_wave = [bytes()]

    def card(title, description):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.get_style_context().add_class('hw-card')
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(14)
        outer.pack_start(box, False, False, 0)
        box.pack_start(label(title, 'hw-card-title'), False, False, 0)
        box.pack_start(label(description, 'hw-note'), False, False, 0)
        content.pack_start(outer, False, False, 0)
        return box

    def buttons(box, specs):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, homogeneous=True)
        for title, action in specs:
            button = Gtk.Button(label=title)
            button.get_style_context().add_class('hw-button')
            button.connect('clicked', lambda _, name=action: start(name))
            controls[action] = button
            gates[action] = True
            row.pack_start(button, True, True, 0)
        box.pack_start(row, False, False, 0)

    baseline = card('健康基线', 'UFS、双电芯整包、CPU 温控与连接状态')
    baseline_text = label('正在读取…')
    baseline.pack_start(baseline_text, False, False, 0)
    buttons(baseline, [('检查基线', 'health'), ('刷新设备', 'snapshot')])

    sound = card('音频', '低电平左右声道测试，不更改系统音量或路由')
    buttons(sound, [('左声道', 'left'), ('右声道', 'right')])
    buttons(sound, [('独立听筒', 'receiver')])
    receiver_note = label('独立听筒需有单独的 UCM sink，不自动切换路由', 'hw-note')
    sound.pack_start(receiver_note, False, False, 0)
    buttons(sound, [('3 秒录音', 'mic'), ('回放录音', 'play')])
    meter = Gtk.ProgressBar(show_text=True)
    meter.set_text('尚未录音 · 仅保留在内存')
    sound.pack_start(meter, False, False, 0)
    audio_level = label('RMS — dBFS  ·  峰值 — dBFS')
    sound.pack_start(audio_level, False, False, 0)
    wave = Gtk.Image()
    wave.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_bytes(
        GLib.Bytes.new(waveform_pixels([])), GdkPixbuf.Colorspace.RGB, False, 8, 264, 64, 264 * 3))
    sound.pack_start(wave, False, False, 0)
    sound.pack_start(label('波形按本段峰值归一化，仅用于观察形状。'
                          'dBFS 为绝对电平，回放只限幅、不自动放大。', 'hw-note'), False, False, 0)

    ir_box = card('红外', 'NEC 34/56 · 38 kHz · 33% 占空比 · 1 秒')
    state_labels['ir'] = label('正在检测 LIRC 权限…')
    ir_box.pack_start(state_labels['ir'], False, False, 0)
    ir_box.pack_start(label('每次结束后冷却 5 秒，请避开会响应此测试码的电器。', 'hw-note'), False, False, 0)
    buttons(ir_box, [('发送 1 秒', 'ir')])
    result_labels['ir'] = label('尚未发送', 'hw-note')
    ir_box.pack_start(result_labels['ir'], False, False, 0)

    nfc_box = card('NFC', '5 秒被动标签发现，显示 UID / PUPI / IDm 与协议，不写卡')
    state_labels['nfc'] = label('正在检测 NFC 权限…')
    nfc_box.pack_start(state_labels['nfc'], False, False, 0)
    nfc_box.pack_start(label('本机活动桌面可直接轮询。未发现标签不代表卡片损坏。', 'hw-note'), False, False, 0)
    buttons(nfc_box, [('只读轮询 5 秒', 'nfc')])
    result_labels['nfc'] = label('尚未轮询', 'hw-note')
    nfc_box.pack_start(result_labels['nfc'], False, False, 0)

    flash_box = card('闪光灯', '单颗 LED · 25 mA · 请求 20 ms 硬件超时')
    state_labels['flash'] = label('正在检测 LED 属性权限…')
    flash_box.pack_start(state_labels['flash'], False, False, 0)
    flash_box.pack_start(label('先核对电流和超时回读，再短闪并关闭。', 'hw-note'), False, False, 0)
    buttons(flash_box, [('安全短闪 20 ms', 'flash')])
    result_labels['flash'] = label('尚未触发，硬件超时未实测', 'hw-note')
    flash_box.pack_start(result_labels['flash'], False, False, 0)

    usb_box = card('OTG / USB', '窗口打开时每 3 秒读取，硬件测试期间暂停刷新')
    usb_label = label('正在读取…')
    usb_box.pack_start(usb_label, False, False, 0)
    updated = label('', 'hw-note')
    usb_box.pack_start(updated, False, False, 0)
    expander = Gtk.Expander(label='测试记录 · 仅本次内存')
    log_view = Gtk.TextView(editable=False, cursor_visible=False, monospace=True)
    log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    log_scroll = Gtk.ScrolledWindow()
    log_scroll.set_size_request(-1, 200)
    log_scroll.add(log_view)
    expander.add(log_scroll)
    content.pack_start(expander, False, False, 0)

    def log(text):
        buffer = log_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), text + '\n')
        if buffer.get_line_count() > 250:
            buffer.delete(buffer.get_start_iter(), buffer.get_iter_at_line(50))

    def sensitivity():
        cooldown = backend.ir_cooldown_remaining()
        for action, button in controls.items():
            allowed = gates.get(action, False)
            if action == 'play':
                allowed = allowed and bool(session.recording)
            if action == 'ir' and cooldown:
                allowed = False
            busy_action = session.busy and session.active != 'snapshot'
            button.set_sensitive(allowed and not busy_action and not session.pending
                                 and not session.closing)
        controls['ir'].set_label(f'冷却 {cooldown} 秒' if cooldown else '发送 1 秒')

    def render(data):
        baseline_text.set_text(health_text(data))
        usb_label.set_text(usb_text(data['usb']))
        updated.set_text('最近刷新 ' + time.strftime('%H:%M:%S'))
        access = access_state(data['permissions'])
        for name, (ready, text) in access.items():
            gates[name] = ready
            state_labels[name].set_text(text)
        desktop_user = not data['permissions']['root']
        for name in ('left', 'right', 'mic', 'play'):
            gates[name] = desktop_user
        if not desktop_user:
            audio_level.set_text('音频请用桌面普通用户运行，勿 sudo 整个界面')
        gates['receiver'] = bool(data.get('receiver')) and desktop_user
        receiver_note.set_text('独立听筒 · ' + (data.get('receiver') or
                                              '未暴露单独 UCM sink，未改路由'))

    def start(action, automatic=False):
        if action == 'mic':
            session.recording = None
            wave.clear()
            meter.set_fraction(0)
            audio_level.set_text('等待双声道信号')
            meter.set_text('录音准备中，接下来 3 秒请靠近说话')
        if session.start(action):
            if not automatic:
                status.set_text('正在执行 ' + controls[action].get_label())
                log(time.strftime('%H:%M:%S') + ' 开始 ' + action)
            sensitivity()

    def poll():
        try:
            for _ in range(100):
                event = session.events.get_nowait()
                if event[0] == 'log':
                    log(event[1])
                    if session.active in result_labels:
                        result_labels[session.active].set_text(event[1])
                elif event[0] == 'level':
                    _, fraction, peak, rms = event
                    meter.set_fraction(fraction)
                    meter.set_text(f'录音 {fraction * 3:.1f} / 3.0 秒')
                    audio_level.set_text(level_text(peak, rms))
                elif event[0] == 'done':
                    _, action, result, error = event
                    session.finish()
                    if error:
                        status.set_text('未完成 · ' + error)
                        log(action + ' · ' + error)
                        if action in result_labels:
                            result_labels[action].set_text('未完成 · ' + error)
                    elif action in ('snapshot', 'health'):
                        render(result)
                        if action == 'health':
                            status.set_text('健康基线检查通过，请查看各项明细')
                        elif status.get_text() == '正在读取设备状态…':
                            status.set_text('准备就绪 · 点击按钮才会进行硬件动作')
                    else:
                        status.set_text('完成 · ' + action + '，请结合实物现象判断')
                        log(action + ' 已结束')
                    if action == 'mic' and error:
                        meter.set_text('录音失败')
                        audio_level.set_text(error)
                    if action == 'mic' and not error:
                        meter.set_fraction(1)
                        meter.set_text('3 秒录音已留在内存，可点击回放')
                        audio_level.set_text(recording_text(result))
                        rendered_wave[0] = waveform_pixels(result['envelope'])
                        wave.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_bytes(
                            GLib.Bytes.new(rendered_wave[0]), GdkPixbuf.Colorspace.RGB,
                            False, 8, 264, 64, 264 * 3))
                        log('仅凭非零波形不能证明麦克风正常，请结合绝对 dBFS 与实听判断')
                    if session.closing:
                        close()
                        return False
                    sensitivity()
        except queue.Empty:
            pass
        return True

    def refresh():
        if not session.busy and not session.closing:
            start('snapshot', automatic=True)
        return not session.closing

    def tick():
        sensitivity()
        return not session.closing

    def close(*_):
        if not session.close():
            status.set_text('正在等待本次短测试清理，完成后退出…')
            sensitivity()
            return True
        for source in source_ids:
            if GLib.MainContext.default().find_source_by_id(source):
                GLib.source_remove(source)
        win.destroy()
        Gtk.main_quit()
        return True

    win.connect('delete-event', close)
    source_ids.extend((GLib.timeout_add(80, poll), GLib.timeout_add_seconds(3, refresh),
                       GLib.timeout_add_seconds(1, tick)))
    handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}
    def request_close(signum, frame):
        GLib.idle_add(lambda: (close(), False)[1])
    for sig in handlers:
        signal.signal(sig, request_close)
    gates.update({name: False for name in ('ir', 'nfc', 'flash', 'receiver', 'play')})
    win.show_all()
    sensitivity()
    start('snapshot', automatic=True)
    if smoke:
        GLib.timeout_add_seconds(4, lambda: (close(), False)[1])
    try:
        Gtk.main()
    finally:
        for sig, handler in handlers.items():
            signal.signal(sig, handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', action='store_true', help='read-only JSON without opening GTK')
    parser.add_argument('--smoke-test', action='store_true', help='open then close, no hardware actions')
    args = parser.parse_args(argv)
    backend = load_backend()
    if args.snapshot:
        print(json.dumps(backend.snapshot(), ensure_ascii=False, indent=2))
        return 0
    window(backend, smoke=args.smoke_test)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
