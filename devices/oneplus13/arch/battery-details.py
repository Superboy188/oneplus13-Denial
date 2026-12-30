#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""On-demand viewer for the Dodge power_supply. Never writes to the gauge."""
import argparse
import json
from pathlib import Path

BAT = Path('/sys/class/power_supply/qcom-battmgr-bat')


def read_pack(directory=BAT):
    def read(name):
        try:
            return (directory / name).read_text().strip()
        except OSError:
            return ''

    def number(name, lo, hi):
        try:
            value = int(read(name))
        except ValueError:
            return None
        return value if lo <= value <= hi else None

    # The old PMIC backend exposes the incompatible design capacity.
    # Do not read either untrusted field on that backend, even when it says 100%.
    try:
        (directory / 'charge_full_design').stat()
    except FileNotFoundError:
        gauge = directory.is_dir()
    except OSError:
        gauge = False
    else:
        gauge = False
    return {
        'status': read('status'),
        'percent': number('capacity', 0, 100),
        'temperature_deci_c': number('temp', -500, 1000),
        'voltage_uv': number('voltage_now', 1, 12000000),
        'current_ua': number('current_now', -30000000, 30000000),
        'cycles': number('cycle_count', 0, 65534) if gauge else None,
        'soh_percent': number('state_of_health', 1, 100) if gauge else None,
        'legacy': not gauge,
    }


def display(data):
    def fmt(key, factor, suffix, precision=0):
        value = data[key]
        return '—' if value is None else f'{value / factor:.{precision}f}{suffix}'

    status = {'Full': '已充满', 'Charging': '充电中', 'Discharging': '放电中',
              'Not charging': '未充电'}.get(data['status'], '状态未知')
    note = '双电芯整包读数，循环次数不按电芯数累加。'
    if data['legacy']:
        note = '当前内核缺少一加电量计支持，已隐藏未经确认的健康度和循环次数。'
    elif data['cycles'] is None or data['soh_percent'] is None:
        note = '电量计暂未返回有效数据。'
    return [fmt('percent', 1, '%') + '  ·  ' + status,
            fmt('soh_percent', 1, '%'), fmt('cycles', 1, ' 次'),
            fmt('temperature_deci_c', 10, ' °C', 1), fmt('voltage_uv', 1e6, ' V', 3),
            fmt('current_ua', 1000, ' mA'), note]


def window():
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk
    win = Gtk.Window(title='电池详情')
    win.set_default_size(340, 420)
    win.set_border_width(20)
    grid = Gtk.Grid(column_spacing=12, row_spacing=16)
    win.add(grid)
    values = []
    for row, title in enumerate(['', '电池健康度', '循环次数', '电池温度', '上报电压', '瞬时电流', '']):
        label = Gtk.Label(xalign=1 if title else 0, hexpand=True)
        if title:
            grid.attach(Gtk.Label(label=title, xalign=0), 0, row, 1, 1)
        else:
            label.set_line_wrap(True)
            label.set_max_width_chars(20)
        grid.attach(label, 1 if title else 0, row, 1 if title else 2, 1)
        values.append(label)

    def refresh(*_):
        for index, (label, value) in enumerate(zip(values, display(read_pack()))):
            if index == 0:
                label.set_markup(f'<span size="x-large" weight="bold">{value}</span>')
            else:
                label.set_text(value)

    refresh()
    button = Gtk.Button(label='刷新')
    button.connect('clicked', refresh)
    grid.attach(button, 0, len(values), 2, 1)
    return win


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    if parser.parse_args().json:
        print(json.dumps(read_pack()))
    else:
        view = window()
        from gi.repository import Gtk
        view.connect('destroy', Gtk.main_quit)
        view.show_all()
        Gtk.main()
