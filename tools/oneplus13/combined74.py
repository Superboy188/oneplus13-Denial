#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compose the v7.4 board at source level and check cross-device links."""
import argparse
import importlib
import json
from pathlib import Path
import shutil
from stock import Fdt, cells

BOARD = Path(__file__).resolve().parents[2] / 'devices/oneplus13'
NAME = 'sm8750-oneplus-dodge'


def compose(directory):
    source = BOARD / 'kernel-patches-7.4'
    shutil.copyfile(source / 'combined.dtsi', directory / f'{NAME}-combined.dtsi')
    for suffix in ('combined.dts', 'power.dtsi'):
        shutil.copyfile(source / f'{NAME}-{suffix}', directory / f'{NAME}-{suffix}')


def cpu_zones():
    for cluster, cores in enumerate((6, 2)):
        leader = f'/cpus/cpu@{cluster << 16:x}'
        for core in range(cores):
            for sensor in range(2):
                yield f'/thermal-zones/cpu-{cluster}-{core}-{sensor}-thermal', leader
        for sensor in range(2):
            yield f'/thermal-zones/cpuss-{cluster}-{sensor}-thermal', leader


BT = '/soc@0/geniqup@8c0000/serial@898000/bluetooth'
TOUCH = '/soc@0/geniqup@ac0000/spi@a90000/touchscreen@0'
ADSP = '/soc@0/remoteproc@6800000'
L11 = '/soc@0/rsc@16500000/regulators-0/ldo11'
PORTS = '/pmic-glink/connector@0/ports'
USB = '/soc@0/usb@a600000'
USBSS = '/soc@0/geniqup@ac0000/i2c@a8c000/typec-mux@e'
DP = '/soc@0/display-subsystem@ae00000/displayport-controller@af54000'
PHY = '/soc@0/phy@88e8000'
PCIE = '/soc@0/pcie@1c00000'
DISABLED = ('/soc@0/crypto@1dfa000', '/soc@0/tn@109ab000')
REPEATER = '/soc@0/spmi@c400000/pmic@7/phy@fd00'
TUNING = {'qcom,tune-usb2-amplitude': bytes([14]), 'qcom,tune-usb2-disc-thres': bytes([7]),
          'qcom,tune-usb2-preem': bytes([4]),
          'qcom,squelch-detector-bp': (-2000).to_bytes(4, 'big', signed=True)}
SPI5 = '/soc@0/geniqup@ac0000/spi@a94000'
IR = SPI5 + '/ir@0'
L9 = '/soc@0/rsc@16500000/regulators-0/ldo9'
HUB9 = '/soc@0/geniqup@9c0000/i2c@9a4000'
HAP_SDAM = '/soc@0/spmi@c400000/pmic@0/nvram@9d00'
HAPTICS = '/soc@0/spmi@c400000/pmic@7/hv-haptics@f000'
SLIDER = HUB9 + '/slider@10'
L1B = '/soc@0/rsc@16500000/regulators-0/ldo1'
NFC = '/soc@0/geniqup@ac0000/i2c@a80000/nfc@28'
SPEAKER = '/sound/oneplus13-speaker-playback-dai-link'
WCD = '/audio-codec'
CAPTURE = '/sound/wcd-capture-dai-link'
SWR_RX = '/soc@0/soundwire@6ad0000/codec@0,4'
TX_MASTER = '/soc@0/soundwire@7630000'
SWR_TX = TX_MASTER + '/codec@0,3'
TX_PORTS = {
    'sinterval-low': bytes([0, 1, 1, 3, 3]),
    'offset1': bytes([0, 0, 0, 1, 1]),
    'offset2': bytes(5),
    'lane-control': bytes([255, 1, 2, 0, 0]),
    **{key: bytes([255]) * 5 for key in ('hstart', 'hstop', 'word-length',
                                         'block-pack-mode', 'block-group-count')},
}
VA_MACRO = '/soc@0/codec@7660000'
TX_MACRO = '/soc@0/codec@6ae0000'
PX = '/soc@0/rsc@16500000/regulators-4/ldo2'
AMP = '/soc@0/geniqup@9c0000/i2c@990000/audio-codec@'
APM = ADSP + '/glink-edge/gpr/service@1'
IRIS = '/soc@0/video-codec@aa00000'
VIDEO_POOL = '/reserved-memory/video@9c300000'
VPU_FW = 'qcom/sm8750/oneplus/dodge/vpu35_4v.mbn'
FLASH = '/soc@0/spmi@c400000/pmic@1/led-controller@ee00'
TLMM = '/soc@0/pinctrl@f100000'


def cpu_trips(zone):
    critical = zone.rsplit('/', 1)[-1].removesuffix('-thermal') + '-critical'
    return {'cpu-passive': (b'passive\0', 95000, 5000),
            'trip-point0': (b'passive\0', 105000, 5000),
            critical: (b'critical\0', 115000, 0)}


def gpu_zones():
    for i in range(8):
        yield f'/thermal-zones/gpuss{i}-thermal', i + 1


def gpu_trips(zone):
    name = zone.rsplit('/', 1)[-1].removesuffix('-thermal')
    return {name + '-alert0': (b'passive\0', 95000, 5000),
            name + '-hot': (b'hot\0', 105000, 5000),
            name + '-critical': (b'critical\0', 115000, 0)}


def usb_links():
    for port, controller in enumerate((USB, PHY, USBSS)):
        yield f'{PORTS}/port@{port}/endpoint', controller + '/ports/port@0/endpoint'
    yield USBSS + '/ports/port@1/endpoint', WCD + '/port/endpoint'
    yield DP + '/ports/port@1/endpoint', PHY + '/ports/port@2/endpoint'


def inspect(blob):
    for component in ('native', 'gpu', 'wlan'):
        check = importlib.import_module(f'check-{component}-dtb')
        check.inspect(blob, combined=True, **({'upstream74': True} if component == 'gpu' else {}))
    tree = Fdt(blob)
    nodes = tree.nodes

    def require(condition, path):
        if not condition:
            raise ValueError(f'Unexpected combined DT wiring at {path}')

    def active(path):
        while path:
            require(nodes[path].get('status', b'okay\0') in (b'okay\0', b'ok\0'), path)
            path = path.rsplit('/', 1)[0]

    def link(path, prop, target, *args):
        data = cells(nodes[path][prop])
        require(data and tree.phandles.get(data[0]) == target and data[1:] == list(args), path + '/' + prop)
        active(target)

    for cpu in (0, 0x100, 0x200, 0x300, 0x400, 0x500, 0x10000, 0x10100):
        path = f'/cpus/cpu@{cpu:x}'
        require(cells(nodes[path]['capacity-dmips-mhz']) == [1024], path)
    def check_zone(zone, leader, trips, names, wall_minimum):
        active(zone)
        require(cells(nodes[zone]['polling-delay-passive']) == [250] and
                nodes[zone]['critical-action'] == b'shutdown\0', zone)
        for parent, expected in (('trips', trips), ('cooling-maps', ('map0', 'map1'))):
            prefix = f'{zone}/{parent}/'
            require({p[len(prefix):] for p in nodes if p.startswith(prefix)} == set(expected), prefix)
        for name, (kind, temp, hyst) in trips.items():
            trip = f'{zone}/trips/{name}'
            active(trip)
            require(nodes[trip]['type'] == kind and
                    cells(nodes[trip]['temperature']) == [temp] and
                    cells(nodes[trip]['hysteresis']) == [hyst], trip)
        for index, name in enumerate(names):
            minimum = wall_minimum if index else 0xffffffff
            mapping = f'{zone}/cooling-maps/map{index}'
            active(mapping)
            link(mapping, 'trip', zone + '/trips/' + name)
            link(mapping, 'cooling-device', leader, minimum, 0xffffffff)

    for zone, leader in cpu_zones():
        check_zone(zone, leader, cpu_trips(zone), ('cpu-passive', 'trip-point0'), 15)
    for zone, sensor in gpu_zones():
        link(zone, 'thermal-sensors', '/soc@0/thermal-sensor@c22a000', sensor)
        require(cells(nodes[zone].get('polling-delay', bytes(4))) == [0], zone)
        trips = gpu_trips(zone)
        check_zone(zone, '/soc@0/gpu@3d00000', trips, tuple(trips)[:2], 0xffffffff)

    require(cells(nodes['/']['qcom,msm-id']) == [0x0100026a, 0x20000] and
            cells(nodes['/']['qcom,board-id']) == [0, 0], '/')
    require(nodes[USB]['role-switch-default-mode'] == b'device\0', USB)
    for path, compat in ((BT, b'qcom,wcn7860-bt'), (TOUCH, b'oneplus,dodge-s3910-lbp'),
                         (ADSP, b'qcom,sm8750-adsp-pas'), ('/pmic-glink', b'qcom,sm8750-pmic-glink')):
        active(path)
        require([p for p, v in nodes.items() if compat in v.get('compatible', b'').split(b'\0')] == [path], path)
    require(nodes[ADSP]['firmware-name'].split(b'\0') ==
            [b'qcom/sm8750/erhai/adsp.mdt', b'qcom/sm8750/erhai/adsp_dtb.mdt', b''], ADSP)
    require(nodes[L11]['regulator-name'] == b'vreg_l11b_1p0\0' and
            all(nodes[L11].get(k) == b'' for k in ('regulator-boot-on', 'regulator-always-on')), L11)
    require(cells(nodes[TOUCH]['spi-max-frequency']) == [19000000] and
            cells(nodes[TOUCH]['interrupts']) == [162, 8], TOUCH)
    link(TOUCH, 'interrupt-parent', TLMM)
    link(TOUCH, 'reset-gpios', TLMM, 161, 1)
    link(TOUCH, 'avdd-gpios', '/soc@0/spmi@c400000/pmic@9/gpio@8800', 3, 0)
    link(TOUCH, 'vdd-supply', '/soc@0/rsc@16500000/regulators-0/ldo4')
    require(cells(nodes[BT]['max-speed']) == [3200000] and 'local-bd-address' not in nodes[BT], BT)
    pins = [tree.phandles[n] for n in cells(nodes[BT.rsplit('/', 1)[0]]['pinctrl-0'])]
    require([nodes[p]['pins'] for p in pins] == [b'gpio26\0gpio27\0', b'gpio24\0gpio25\0']
            and all(nodes[p]['function'] == b'qup2_se6\0' for p in pins), BT)
    for supply, index in zip(('vddrfacmn', 'vddaon', 'vddwlcx', 'vddwlmx', 'vddrfa0p8',
                              'vddrfa1p2', 'vddrfa1p8'), (0, 1, 2, 3, 5, 6, 7)):
        link(BT, supply + '-supply', f'/wcn7860-pmu/regulators/ldo{index}')
    active(IRIS)
    link(IRIS, 'memory-region', VIDEO_POOL)
    require(tree.text(IRIS, 'compatible') == ['qcom,sm8750-iris'] and
            tree.text(IRIS, 'firmware-name') == [VPU_FW] and
            tree.ranges(VIDEO_POOL) == [[0x9c300000, 0x800000]] and
            nodes[VIDEO_POOL].get('no-map') == b'' and 'reusable' not in nodes[VIDEO_POOL], IRIS)
    require(tree.text(FLASH, 'compatible') == ['qcom,pm8550-flash-led', 'qcom,spmi-flash-led'] and
            {p for p in nodes if p.startswith(FLASH + '/')} ==
            {FLASH + '/led-0', FLASH + '/led-1'}, FLASH)
    for index, sources in enumerate(([1, 4], [2, 3])):
        led = f'{FLASH}/led-{index}'
        active(led)
        require(tree.text(led, 'function') == ['flash'] and
                cells(nodes[led]['function-enumerator']) == [index] and
                cells(nodes[led]['color']) == [0] and
                cells(nodes[led]['led-sources']) == sources and
                cells(nodes[led]['led-max-microamp']) == [100000] and
                cells(nodes[led]['flash-max-microamp']) == [400000] and
                cells(nodes[led]['flash-max-timeout-us']) == [200000] and
                'linux,default-trigger' not in nodes[led] and
                'default-state' not in nodes[led], led)
    active(IR)
    require(nodes[IR]['compatible'] == b'oneplus,dodge-ir-experimental\0' and
            cells(nodes[IR]['spi-max-frequency']) == [5000000] and
            nodes[SPI5.replace('spi@', 'i2c@')]['status'] == b'disabled\0', IR)
    link(SPI5, 'pinctrl-0', TLMM + '/dodge-ir-mosi-active-state')
    link(SPI5, 'pinctrl-1', TLMM + '/dodge-ir-mosi-sleep-state')
    require(nodes[TLMM + '/dodge-ir-mosi-active-state']['pins'] == b'gpio53\0', SPI5)
    link(IR, 'irda_regulator-supply', L9)
    require(cells(nodes[L9]['regulator-min-microvolt']) == [2960000] and
            cells(nodes[L9]['regulator-max-microvolt']) == [3104000], L9)
    # The 7.2 voltage allowance does not cover additional consumers.
    users = [(path, key) for path, props in nodes.items() for key, value in props.items()
             if key.endswith('-supply') and value == nodes[L9]['phandle']]
    require(users == [(IR, 'irda_regulator-supply')], L9)
    require(nodes[TOUCH]['wakeup-source'] == b'', TOUCH)
    link('/pmic-glink', 'monitored-battery', '/battery')
    require(nodes['/battery']['compatible'] == b'simple-battery\0' and
            cells(nodes['/battery']['charge-full-design-microamp-hours']) == [6000000], '/battery')
    hap = nodes[HAPTICS]
    require(hap['status'] == b'disabled\0' and
            hap['compatible'] == b'qcom,pmih0108-haptics\0qcom,spmi-haptics\0' and
            cells(hap['reg']) == [0xf000, 0xf100] and hap['reg-names'] == b'cfg\0ptn\0' and
            cells(hap['interrupts']) == [7, 0xf0, 1, 1] and
            hap['interrupt-names'] == b'fifo-empty\0' and
            cells(hap['qcom,lra-period-us']) == [7690] and
            cells(hap['qcom,vmax-microvolt']) == [2400000] and
            hap['nvmem-names'] == b'hap_cfg_sdam\0' and
            cells(hap['qcom,vbat-low-soc']) == [5] and
            cells(hap['qcom,vbat-low-soc-cold']) == [20] and
            cells(hap['qcom,vbat-low-temp']) == [0xffffffce], HAPTICS)
    sdam = nodes[HAP_SDAM]
    require(sdam['status'] == b'disabled\0' and sdam['read-only'] == b'' and
            cells(sdam['reg']) == [0x9d00] and
            sdam['compatible'] == b'qcom,spmi-sdam\0' and
            hap['nvmem'] == sdam['phandle'], HAP_SDAM)
    link(HAPTICS, 'power-supplies', '/pmic-glink')
    link(HAPTICS, 'qcom,flash-controller', FLASH)
    active(SLIDER)
    require(cells(nodes[HUB9]['clock-frequency']) == [400000] and
            nodes[SLIDER]['compatible'] == b'oneplus,dodge-ak09970\0' and
            cells(nodes[SLIDER]['reg']) == [16] and
            cells(nodes[SLIDER]['interrupts']) == [97, 8], SLIDER)
    link(SLIDER, 'vdd-supply', L1B)
    link(SLIDER, 'interrupt-parent', TLMM)
    pin = TLMM + '/slider-irq-state'
    link(SLIDER, 'pinctrl-0', pin)
    require(nodes[pin]['pins'] == b'gpio97\0' and nodes[pin]['function'] == b'gpio\0' and
            'bias-pull-up' in nodes[pin] and cells(nodes[pin]['drive-strength']) == [2], pin)
    require(cells(nodes[L1B]['regulator-min-microvolt']) ==
            cells(nodes[L1B]['regulator-max-microvolt']) == [1800000], L1B)
    active(NFC)
    require(nodes[NFC]['compatible'] == b'nxp,nxp-nci-i2c\0' and
            cells(nodes[NFC]['interrupts']) == [75, 1] and 'wakeup-source' in nodes[NFC], NFC)
    link(NFC, 'interrupt-parent', TLMM)
    link(NFC, 'enable-gpios', TLMM, 34, 0)
    active(WCD)
    active(CAPTURE)
    require(tree.text(WCD, 'compatible') == ['qcom,wcd9395-codec', 'qcom,wcd9390-codec'], WCD)
    link(WCD, 'reset-gpios', TLMM, 101, 1)
    link(WCD, 'pinctrl-0', TLMM + '/wcd-reset-n-active-state')
    link(WCD, 'vdd-px-supply', PX)
    require(all(cells(nodes[PX][f'regulator-{bound}-microvolt']) == [1200000]
                for bound in ('min', 'max')), PX)
    for rail in ('buck', 'rxtx', 'io'):
        link(WCD, f'vdd-{rail}-supply', '/soc@0/rsc@16500000/regulators-0/ldo15')
    link(WCD, 'vdd-mic-bias-supply', '/soc@0/rsc@16500000/regulators-0/bob1')
    for index in range(1, 5):
        require(cells(nodes[WCD][f'qcom,micbias{index}-microvolt']) == [2700000], WCD)
    for direction, path, addr, ports in [('rx', SWR_RX, 4, [1, 2, 3, 4, 5, 9]),
                                         ('tx', SWR_TX, 3, [2, 2, 3, 4])]:
        link(WCD, f'qcom,{direction}-device', path)
        require(tree.text(path, 'compatible') == ['sdw20217010e00'] and
                cells(nodes[path]['reg']) == [0, addr] and
                cells(nodes[path][f'qcom,{direction}-port-mapping']) == ports, path)
    link(CAPTURE + '/cpu', 'sound-dai', APM + '/bedais', 120)
    link(CAPTURE + '/platform', 'sound-dai', APM)
    active(VA_MACRO)
    require(cells(nodes[VA_MACRO]['qcom,dmic-sample-rate']) == [4800000], VA_MACRO)
    active(TX_MACRO)
    endpoints = cells(nodes[CAPTURE + '/codec']['sound-dai'])
    require(cells(nodes[TX_MASTER]['qcom,dout-ports']) == [1] and
            cells(nodes[TX_MASTER]['qcom,din-ports']) == [4], TX_MASTER)
    for key, expected in TX_PORTS.items():
        require(nodes[TX_MASTER]['qcom,ports-' + key] == expected, key)
    require(endpoints[1::2] == [1, 1, 0] and
            [tree.phandles[h] for h in endpoints[::2]] ==
            [WCD, SWR_TX.rsplit('/', 1)[0], TX_MACRO], CAPTURE)
    require(cells(nodes[CAPTURE]['convert-rate']) == [48000] and
            cells(nodes[CAPTURE]['convert-channels']) == [2] and
            tree.text(CAPTURE, 'convert-sample-format') == ['s24_le'], CAPTURE)
    routes = tree.text('/sound', 'audio-routing')
    pairs = [(f'AMIC{i}', f'MIC BIAS{b}') for i, b in enumerate((1, 2, 4, 3, 1), 1)]
    pairs += [(f'TX SWR_INPUT{i}', f'ADC{i+1}_OUTPUT') for i in range(4)]
    require(routes == [name for pair in pairs for name in pair], CAPTURE)
    active(SPEAKER)
    require(tree.text('/sound', 'compatible') ==
            ['oneplus,dodge-sndcard', 'qcom,sm8750-sndcard', 'qcom,sm8450-sndcard'], '/sound')
    require(nodes['/sound']['model'] == b'OnePlus13-Audio-Probe\0' and
            cells(nodes[SPEAKER]['convert-rate']) == [48000] and
            cells(nodes[SPEAKER]['convert-channels']) == [2] and
            nodes[SPEAKER]['convert-sample-format'] == b's16_le\0', SPEAKER)
    link(SPEAKER + '/cpu', 'sound-dai', APM + '/bedais', 18)
    link(SPEAKER + '/platform', 'sound-dai', APM)
    link(APM + '/bedais/dai@12', 'clocks', ADSP + '/glink-edge/gpr/service@2/clock-controller', 3, 1)
    require([tree.phandles[h] for h in cells(nodes[SPEAKER + '/codec']['sound-dai'])] ==
            [AMP + '34', AMP + '35'], SPEAKER)
    for channel, reset in enumerate((2, 164)):
        path = AMP + str(34 + channel)
        active(path)
        require(nodes[path]['compatible'] == b'awinic,aw88461\0' and
                cells(nodes[path]['reg']) == [0x34 + channel] and
                cells(nodes[path]['awinic,audio-channel']) == [channel] and
                nodes[path]['firmware-name'] == b'awinic/oneplus13/aw88461_acf.bin\0', path)
        link(path, 'reset-gpios', TLMM, reset, 1)
    link('/sound', 'pinctrl-0', TLMM + '/oneplus13-mi2s-active')
    link('/sound', 'pinctrl-1', TLMM + '/oneplus13-mi2s-sleep')
    require(nodes[USB]['dr_mode'] == b'otg\0' and 'usb-role-switch' in nodes[USB], USB)
    for path in DISABLED:
        require(tree.text(path, 'status') == ['disabled'], path)
    require(cells(nodes[PCIE]['ranges']) == [
        0x01000000, 0, 0, 0, 0x40200000, 0, 0x100000,
        0x02000000, 0, 0x40300000, 0, 0x40300000, 0, 0x23d00000,
        0x43000000, 4, 0, 4, 0, 3, 0], PCIE)
    active(REPEATER)
    for key, expected in TUNING.items():
        require(nodes[REPEATER][key] == expected, key)
    require(tree.text(USBSS, 'compatible') == ['qcom,wcd9395-usbss', 'qcom,wcd9390-usbss']
            and cells(nodes[USBSS]['reg']) == [14] and 'reset-gpios' not in nodes[USBSS], USBSS)
    link(USBSS, 'vdd-supply', '/soc@0/rsc@16500000/regulators-0/ldo15')
    for path in (USBSS, WCD):
        for key in ('mode-switch', 'orientation-switch'):
            require(nodes[path][key] == b'', path)
    require(tree.text(DP, 'status') == ['okay'], DP)
    for a, b in usb_links():
        for endpoint in (a, b):
            port = endpoint.rsplit('/', 1)[0]
            if '/port@' in port:
                require(cells(nodes[port]['reg']) == [int(port.split('@')[-1])], port)
        link(a, 'remote-endpoint', b)
        link(b, 'remote-endpoint', a)


def verify(blob):
    inspect(blob)
    controls = [('/', 'qcom,msm-id'), (USB, 'role-switch-default-mode'),
                ('/sound', 'compatible'), (IR, 'irda_regulator-supply'), (L9, 'regulator-max-microvolt'),
                (NFC, 'interrupts'), (NFC, 'enable-gpios'),
                (VA_MACRO, 'qcom,dmic-sample-rate'), (AMP + '34', 'reset-gpios'), (AMP + '35', 'firmware-name'),
                (SPEAKER + '/codec', 'sound-dai'), (APM + '/bedais/dai@12', 'clocks'),
                (BT, 'vddaon-supply'), (BT, 'max-speed'), (TOUCH, 'avdd-gpios'),
                (TOUCH, 'interrupts'), (L11, 'regulator-always-on'), (ADSP, 'firmware-name'),
                (PORTS + '/port@0/endpoint', 'remote-endpoint'), (USB, 'dr_mode'),
                ('/soc@0/gmu@3d6c000', 'reg'), ('/wcn7860-pmu', 'wlan-enable-gpios')]
    controls.extend((path, 'status') for path in (*DISABLED, DP))
    controls.extend([(PCIE, 'ranges'), (USBSS, 'reg'), (USBSS, 'vdd-supply'), (USBSS, 'compatible')])
    controls.extend((path, key) for path in (USBSS, WCD) for key in ('mode-switch', 'orientation-switch'))
    controls.extend((REPEATER, key) for key in TUNING)
    controls.extend((end, 'remote-endpoint') for pair in usb_links() for end in pair
                    if (end, 'remote-endpoint') not in controls)
    controls.extend((TX_MASTER, 'qcom,ports-' + key) for key in TX_PORTS)
    controls.extend([(TX_MASTER, 'qcom,din-ports'), (TX_MASTER, 'qcom,dout-ports')])
    controls.extend([(WCD, 'vdd-px-supply'), (PX, 'regulator-max-microvolt'),
                     (WCD, 'reset-gpios'), (WCD, 'qcom,tx-device'), (WCD, 'qcom,rx-device'),
                     (SWR_RX, 'qcom,rx-port-mapping'), (SWR_TX, 'qcom,tx-port-mapping'),
                     (CAPTURE + '/cpu', 'sound-dai'), (CAPTURE + '/codec', 'sound-dai'),
                     (CAPTURE, 'convert-sample-format'), ('/sound', 'audio-routing')])
    controls.extend((WCD, f'qcom,micbias{i}-microvolt') for i in range(1, 5))
    controls.append((TOUCH, 'wakeup-source'))
    controls.extend([('/pmic-glink', 'monitored-battery'), ('/battery', 'compatible'),
                     ('/battery', 'charge-full-design-microamp-hours')])
    controls.extend((HAPTICS, key) for key in ('status', 'compatible', 'reg', 'reg-names', 'interrupts',
                    'interrupt-names', 'qcom,lra-period-us', 'qcom,vmax-microvolt', 'nvmem',
                    'nvmem-names', 'power-supplies', 'qcom,flash-controller', 'qcom,vbat-low-soc',
                    'qcom,vbat-low-soc-cold', 'qcom,vbat-low-temp'))
    controls.extend((HAP_SDAM, key) for key in ('status', 'read-only', 'reg', 'compatible'))
    controls.extend((SLIDER, key) for key in ('interrupts', 'reg', 'vdd-supply', 'pinctrl-0'))
    controls.extend([(IRIS, 'memory-region'), (IRIS, 'firmware-name'), (VIDEO_POOL, 'no-map')])
    controls.extend((f'{FLASH}/led-{i}', key) for i in range(2) for key in
                    ('led-sources', 'led-max-microamp', 'flash-max-microamp', 'flash-max-timeout-us'))
    controls.append(('/cpus/cpu@10100', 'capacity-dmips-mhz'))
    for zone, _ in (*cpu_zones(), *gpu_zones()):
        controls.extend((zone, prop) for prop in ('polling-delay-passive', 'critical-action'))
        for trip in (gpu_trips(zone) if '/gpuss' in zone else cpu_trips(zone)):
            controls.extend((zone + '/trips/' + trip, prop)
                            for prop in ('type', 'temperature', 'hysteresis'))
        for index in (0, 1):
            controls.extend((f'{zone}/cooling-maps/map{index}', prop)
                            for prop in ('trip', 'cooling-device'))
    for path, prop in controls:
        damaged = Fdt(blob)
        del damaged.nodes[path][prop]
        try:
            inspect(damaged.to_blob())
        except (KeyError, ValueError):
            continue
        raise ValueError(f'Negative control accepted: {path}/{prop}')
    for path, key, value in (
            (HAPTICS, 'status', b'okay\0'),
            (HAPTICS, 'qcom,vmax-microvolt', (3600000).to_bytes(4, 'big')),
            (HAPTICS, 'nvmem', b''),
            (USBSS, 'reset-gpios', b''),
            (REPEATER, 'qcom,squelch-detector-bp', (4).to_bytes(4, 'big')),
            (REPEATER, 'qcom,tune-usb2-amplitude', (14).to_bytes(4, 'big')),
            (PCIE, 'ranges', Fdt(blob).nodes[PCIE]['ranges'].replace(
                bytes.fromhex('43000000'), bytes.fromhex('03000000')))):
        damaged = Fdt(blob)
        damaged.nodes[path][key] = value
        try:
            inspect(damaged.to_blob())
        except ValueError:
            continue
        raise ValueError(f'Invalid property accepted: {path}/{key}')
    return {'hardware_tested': False, 'boot_ready': False, 'negative_controls': len(controls) + 7,
            'scope': 'CPU and GPU 95/105/115 C, AA569, S3910, Adreno, WLAN, BT, ADSP, AW88461, WCD9395, AK09970, PMIH0108 (disabled), NFC, IR, Iris, PM8550 flash, PMIC GLINK, PCIe, DP, USBSS and eUSB2 DT wiring'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--compose', type=Path)
    group.add_argument('--dtb', type=Path)
    args = parser.parse_args()
    if args.compose:
        compose(args.compose)
    else:
        print(json.dumps(verify(args.dtb.read_bytes()), indent=2))
