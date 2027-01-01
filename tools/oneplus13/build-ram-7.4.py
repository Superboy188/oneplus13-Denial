#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Package the combined Dodge v7.4 DTS for a local, temporary Denial RAM boot."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import importlib
import json
from pathlib import Path
import re
import stat
import subprocess
import tarfile
import tempfile

import combined74
from calibrate import prepare_sink
from common import boot_sections, read_cpio, sha256
from stock import Fdt, cells, dtbo_entries

standard = importlib.import_module('build-standard-boot')
pil = importlib.import_module('review-pil-firmware')
QUALIFIED = combined74.BOARD / 'qualified-data'
DTB = 'sm8750-oneplus-dodge-combined.dtb'
RELEASE = '7.4.0-oneplus13-port74'
CMDLINE = ('rdinit=/init panic=15 fw_devlink=on fw_devlink.sync_state=timeout '
           'oneplus13.standard=1 oneplus13.ram=1 '
           'qcom_battmgr.oneplus13_otg_native=1 oneplus13.native_power_key=1 '
           'oneplus13.ram_port=8017 deferred_probe_timeout=45 mem_sleep_default=s2idle')
SINK = '/oneplus13-abl/overlay-sink'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def reservations(tree):
    # phandle numbers are assigned by the v7.4 compiler.
    return {p: {k: v for k, v in props.items() if k not in ('phandle', 'linux,phandle')}
            for p, props in tree.nodes.items() if p.startswith('/reserved-memory/')}


def private_address(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o077,
            'Address input must be a private regular file')
    value = path.read_bytes().rstrip(b'\n')
    require(re.fullmatch(rb'(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}', value),
            'Invalid device address format')
    address = bytes.fromhex(value.replace(b':', b'').decode())
    require(any(address) and not address[0] & 1, 'Invalid device address')
    return address


def provision_bluetooth(node, address):
    require('qcom,local-bd-address-broken' not in node and 'local-bd-address' not in node,
            'Review Bluetooth firmware address and byte order')
    # HCI reads bdaddr_t directly from the serdev firmware node.
    node['local-bd-address'] = address[::-1]


def wifi_node(tree):
    matches = [node for node in tree.nodes.values()
               if b'pci17cb,110e' in node.get('compatible', b'').split(b'\0')]
    require(len(matches) == 1, 'Expected one WCN7860 PCI endpoint')
    return matches[0]


def provision_wifi(node, address, *, local=False):
    require(not any(prop in node for prop in ('mac-address', 'local-mac-address', 'nvmem-cells')),
            'Review existing Wi-Fi provisioning')
    require(len(address) == 6 and any(address) and (address[0] & 3) == (2 if local else 0),
            'Expected a locally administered unicast address' if local else
            'Expected a globally assigned unicast factory address')
    node['local-mac-address'] = address


def board(blob, overlays, address=None, wifi=None, *, wifi_local=False, cmdline=CMDLINE):
    combined74.inspect(blob)
    tree = Fdt(blob)
    source = QUALIFIED / 'calibrated.dtb'
    require(sha256(source) == '2a2ca49e0002ae4a80c0f35aad00a2efd282be6b640a684abb01ac72866f6b91',
            'Unknown memory calibration')
    ref = Fdt(source.read_bytes())
    for key in ('qcom,msm-id', 'qcom,board-id', '#address-cells', '#size-cells', 'compatible'):
        require(tree.nodes['/'][key] == ref.nodes['/'][key], key)
    expected = reservations(ref)
    # v7.4 dedicates the dynamic 12 MiB FastRPC pool to the DSP.
    heap = expected['/reserved-memory/adsp-rpc-remote-heap']
    del heap['reusable']
    heap['no-map'] = b''
    require(reservations(tree) == expected and tree.reservations == ref.reservations,
            'Unexpected v7.4 reserved memory layout')
    memory = '/memory@a0000000'
    require([p for p, n in tree.nodes.items() if n.get('device_type') == b'memory\0'] == [memory],
            'Unexpected RAM node')
    tree.nodes[memory]['reg'] = ref.nodes[memory]['reg']
    # No old peripheral nodes or phandles are imported. ABL can resolve stock
    # overlay labels only under the disabled container.
    require('/__symbols__' not in tree.nodes, 'Unexpected active overlay symbols')
    base, count = prepare_sink(tree, [ref], overlays, ref)
    require(count == len(ref.nodes['/__symbols__']), 'New overlay symbol requires review')
    final = Fdt(standard.harden_standard_dtb(base, native_power_key=True, legacy_cpu_power=False))
    require(set(final.nodes['/__symbols__'].values()) == {SINK.encode() + b'\0'}, 'Unsafe targets')
    require(final.nodes['/soc@0/remoteproc@4080000']['status'] == b'disabled\0', 'Modem enabled')
    key = final.nodes['/soc@0/spmi@c400000/pmic@0/pon@1300/pwrkey']
    require(cells(key['linux,code']) == [116] and 'linux,short-press-code' not in key, 'Power key')
    final.nodes['/chosen']['bootargs'] = cmdline.encode() + b'\0'
    if address is not None:
        provision_bluetooth(final.nodes[combined74.BT], address)
    if wifi is not None:
        provision_wifi(wifi_node(final), wifi, local=wifi_local)
    return final.to_blob()


def check_overlays(blob, entries, temp):
    original = Fdt(blob)
    base = temp / 'base.dtb'
    # Reserve merge space only in fdtoverlay's scratch copy. Large stock
    # overlays otherwise trigger repeated reallocations in 64 KiB steps.
    # The packaged DTB, structure, strings and overlay bytes stay identical.
    extra = max(len(entry['tree'].blob) for entry in entries)
    scratch = bytearray(original.blob)
    scratch.extend(bytes(extra))
    scratch[4:8] = len(scratch).to_bytes(4, 'big')
    expanded = Fdt(bytes(scratch))
    require(expanded.nodes == original.nodes and expanded.reservations == original.reservations,
            'Invalid overlay workspace')
    base.write_bytes(scratch)

    def protected(tree):
        return {p: n for p, n in tree.nodes.items()
                if p not in ('/__symbols__', SINK) and not p.startswith(SINK + '/')}

    expected = protected(original)
    def check_one(index):
        entry = entries[index]
        overlay = temp / f'{index}.dtbo'
        merged = temp / f'{index}.dtb'
        overlay.write_bytes(entry['tree'].blob)
        subprocess.run(['fdtoverlay', '-i', base, '-o', merged, overlay], check=True, timeout=120)
        result = Fdt(merged.read_bytes())
        require(protected(result) == expected and result.reservations == original.reservations,
                'Stock overlay affects operational devices')

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(check_one, range(len(entries))))


def check_module_member(member):
    root = f'lib/modules/{RELEASE}'
    require(member.name.startswith(root + '/') or (member.isdir() and member.name == root),
            'Unexpected module archive path')
    require('..' not in Path(member.name).parts and (member.isdir() or member.isfile()),
            'Unexpected module archive entry')
    require(member.uid == member.gid == 0 and member.uname in ('', 'root') and
            member.gname in ('', 'root'), 'Unexpected module archive owner')
    require(member.mode == (0o755 if member.isdir() else 0o644), 'Unexpected module archive mode')


def check_modules(archive):
    prefix = f'lib/modules/{RELEASE}/'
    count = 0
    with tarfile.open(archive) as modules:
        for member in modules:
            check_module_member(member)
            if member.isdir():
                continue
            if member.name.endswith('.ko'):
                data = modules.extractfile(member).read()
                require(b'vermagic=' + RELEASE.encode() + b' ' in data, member.name)
                count += 1
        for name in ('modules.dep.bin', 'modules.alias.bin', 'kernel/drivers/remoteproc/qcom_q6v5_pas.ko'):
            require(modules.getmember(prefix + name).size > 0, name)
        aliases = modules.extractfile(prefix + 'modules.alias').read()
        for name in (b'qcom,sm8750-adsp-pas', b'oneplus,dodge-sndcard', b'awinic,aw88461',
                     b'oneplus,dodge-aa569', b'oneplus,dodge-s3910-lbp', b'oneplus,dodge-ak09970',
                     b'alias spi:dodge-ir-experimental ir_dodge_spi', b'qcom,sm8750-iris',
                     b'qcom,spmi-flash-led', b'pci:v000017CBd0000110E'):
            require(name in aliases, name)
    return count


def check_firmware(root, blob):
    firmware = root / 'usr/lib/firmware'
    tree = Fdt(blob)
    for path, props in tree.nodes.items():
        if 'firmware-name' in props:
            for name in props['firmware-name'].rstrip(b'\0').split(b'\0'):
                require((firmware / name.decode()).stat().st_size > 0, path)
    for fn, digest in (
        ('ath12k/WCN7860/hw2.0/qdss.cfg',
         '4683d8683437a11172723dc5820801aaaf5eb082336875a7664142582cc90cbb'),
        (combined74.VPU_FW,
         'e1b2cb6de867893537fe6a1ffba312c2a2949402ca9892d393e2f40de255690a'),
        ('qcom/sm8750/OnePlus13-Audio-Probe-tplg.bin',
         '22672b87e08bd51cc7e6cff5130d71a43222ee1994f1ef959d526505fdce8261'),
        ('awinic/oneplus13/aw88461_acf.bin',
         '941f23e9e315820a01170a97dbb0c88382c46a548993e5d2ca98c7619b1b1847'),
    ):
        require(sha256(firmware / fn) == digest, fn)
    regions = cells(tree.nodes[combined74.ADSP]['memory-region'])
    for stem, handle in zip(('adsp', 'adsp_dtb'), regions, strict=True):
        region = tree.phandles[handle]
        require('no-map' in tree.nodes[region], region)
        pil.inspect_split(firmware / 'qcom/sm8750/erhai', stem, *tree.ranges(region)[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('kernel-dir', 'base-initramfs', 'root', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--ram-rootfs', type=Path, help='Verify this final squashfs before RAM mount')
    parser.add_argument('--dtbo', nargs=2, type=Path, required=True, metavar=('A', 'B'))
    parser.add_argument('--bt-address-file', type=Path, required=True,
                        help='Private device address. Do not distribute the resulting image.')
    identity = parser.add_mutually_exclusive_group()
    identity.add_argument('--wifi-address-file', type=Path,
                          help='Verified factory Wi-Fi address for this phone only')
    identity.add_argument('--wifi-local-address-file', type=Path,
                          help='Private, stable, locally administered unicast address for this phone')
    args = parser.parse_args()
    d = args.kernel_dir
    checks = {name: digest for digest, name in
              (line.split() for line in (d / 'SHA256SUMS').read_text().splitlines())}
    for name in ('Image.gz', 'modules.tar.gz', 'kernel.config', DTB):
        require(sha256(d / name) == checks[name], name)
    require(sha256(args.base_initramfs) == '3a616f6fdfbc2cba1fa86088db253503eccc98b061da68da889c45ef1924c51f',
            'Unexpected base initramfs')
    kernel, modules = d / 'Image.gz', d / 'modules.tar.gz'
    require(b'Linux version ' + RELEASE.encode() + b' ' in gzip.decompress(kernel.read_bytes()),
            'Wrong kernel')
    config = (d / 'kernel.config').read_text().splitlines()
    for line in (combined74.BOARD / 'kernel-patches-7.4/peripherals.config').read_text().splitlines():
        if line.startswith('CONFIG_'):
            require(line in config, line)
    for name in ('SUSPEND', 'SUSPEND_FREEZER',
                 'USB_CONFIGFS_NCM', 'USB_CONFIGFS_ACM', 'USB_DWC3_QCOM', 'USB_DWC3_DUAL_ROLE',
                 'PHY_QCOM_M31_EUSB', 'PHY_QCOM_QMP_COMBO', 'BLK_DEV_LOOP', 'SQUASHFS_ZSTD',
                 'OVERLAY_FS', 'PSTORE_RAM', 'PSTORE_CONSOLE', 'PSTORE_PMSG', 'BATTERY_QCOM_BATTMGR'):
        require(f'CONFIG_{name}=y' in config, name)
    count = check_modules(modules)
    tables = [dtbo_entries(slot.read_bytes()) for slot in args.dtbo]
    require(all(tables), 'Missing DTBO entries')
    overlays = tables[0] + tables[1]
    address = private_address(args.bt_address_file)
    wifi_path = args.wifi_address_file or args.wifi_local_address_file
    wifi = private_address(wifi_path) if wifi_path else None
    cmdline = CMDLINE + (' oneplus13.ram_verify=1' if args.ram_rootfs is not None else '')
    tree = board((d / DTB).read_bytes(), overlays, address, wifi,
                 wifi_local=args.wifi_local_address_file is not None, cmdline=cmdline)
    check_firmware(args.root, tree)
    regdb = args.root / 'usr/lib/firmware'
    for option in ('CFG80211_REQUIRE_SIGNED_REGDB', 'CFG80211_USE_KERNEL_REGDB_KEYS'):
        require(f'CONFIG_{option}=y' in config, option)
    power = 'etc/systemd/logind.conf.d/80-oneplus13-standard-power.conf'
    require((args.root / power).is_file(), power)
    ram_digest = None
    if args.ram_rootfs is not None:
        rootfs = args.ram_rootfs.lstat()
        require(stat.S_ISREG(rootfs.st_mode) and 1024**2 <= rootfs.st_size <= 3 * 1024**3,
                'Expected a regular RAM image of 1 MiB to 3 GiB')
        ram_digest = sha256(args.ram_rootfs)
    initrd = standard.build_standard_initramfs(args.base_initramfs, modules,
                                              legacy_rootfs=False, regdb_dir=regdb,
                                              ram_digest=ram_digest)
    geometry = json.loads((QUALIFIED / 'boot-geometry.json').read_text())
    with tempfile.TemporaryDirectory(prefix='dodge74-') as path:
        tmp = Path(path)
        ram, img = tmp / 'ramdisk.gz', tmp / 'boot.img'
        ram.write_bytes(initrd)
        standard.make_boot_image(standard.extract_mkbootimg(tmp), kernel, ram, tree, cmdline, img, geometry)
        sections = boot_sections(img.read_bytes())
        require(img.read_bytes()[64:576].split(b'\0')[0] == cmdline.encode(), 'Header cmdline')
        require(sections == {'kernel': kernel.read_bytes(), 'ramdisk': initrd, 'dtb': tree},
                'Unexpected boot sections')
        files = read_cpio(gzip.decompress(sections['ramdisk']))
        require(files['init']['data'] == (combined74.BOARD / 'standard/init').read_bytes(), 'init')
        if ram_digest is not None:
            require(files['ram-rootfs.sha256']['data'] == (ram_digest + '\n').encode('ascii'),
                    'RAM image checksum not preserved')
        public = Fdt(sections['dtb'])
        require(public.nodes['/chosen']['bootargs'] == cmdline.encode() + b'\0', 'DT cmdline')
        require(public.nodes[combined74.BT].pop('local-bd-address')[::-1] == address,
                'Bluetooth address did not survive packaging')
        for name in ('regulatory.db', 'regulatory.db.p7s'):
            require(files['lib/firmware/' + name]['data'] == (regdb / name).read_bytes(), name)
        for name in ('legacy-rootfs.sh', 'oneplus13-auto-otg.py', 'battery-refresh.py',
                     'oneplus13-battery-refresh.service'):
            require(name not in files, name)
        rules = '70-oneplus13-peripherals.rules'
        require(files[rules]['data'] == (combined74.BOARD / 'standard' / rules).read_bytes(), rules)
        require(files['op13-modules.tar.gz']['data'] == modules.read_bytes(), 'Embedded modules')
        require(files['op13-aa569-spr-v1.bin']['data'] == (QUALIFIED / 'display-profile.bin').read_bytes(),
                'Display calibration')
        if wifi is not None:
            require(wifi_node(public).pop('local-mac-address') == wifi, 'Wi-Fi address byte order')
        combined74.inspect(public.to_blob())
        check_overlays(tree, overlays, tmp)
        digest = sha256(img)
        args.output.mkdir(parents=True, exist_ok=True)
        target = args.output / f'boot-denial-74-{digest[:8]}.img'
        if not target.exists():
            with target.open('xb') as output:
                target.chmod(0o600)
                output.write(img.read_bytes())
        require(sha256(target) == digest, 'Output checksum')
        report = dict(kernel=RELEASE, modules=count, overlays=len(overlays), sha256=digest,
                      inputs=checks, hardware_tested=False, image=target.name)
        target.with_suffix('.json').write_text(json.dumps(report, indent=2) + '\n')
        print(target, digest, count, 'modules,', len(overlays), 'overlays')


if __name__ == '__main__':
    main()
