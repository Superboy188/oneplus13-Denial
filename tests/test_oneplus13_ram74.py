# SPDX-License-Identifier: GPL-2.0-only
import importlib
import importlib.util
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/oneplus13'))
spec = importlib.util.spec_from_file_location('ram74', ROOT / 'tools/oneplus13/build-ram-7.4.py')
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)


class TestRam74(unittest.TestCase):
    def test_module_archive_metadata(self):
        root = f'lib/modules/{boot.RELEASE}'
        directory = tarfile.TarInfo(root)
        directory.type, directory.mode = tarfile.DIRTYPE, 0o755
        boot.check_module_member(directory)
        for path in ('lib', 'lib/modules', root + '/../../other', 'lib/modules/other'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                boot.check_module_member(directory.replace(name=path))
        member = tarfile.TarInfo(root + '/sample.ko')
        boot.check_module_member(member)
        for entry in (directory, member):
            for values in ({'uid': 1000}, {'gid': 1000}, {'uname': 'user'},
                           {'gname': 'user'}, {'mode': 0o777}):
                with self.subTest(values=values), self.assertRaises(ValueError):
                    boot.check_module_member(entry.replace(**values))
        member.type = tarfile.SYMTYPE
        with self.assertRaises(ValueError):
            boot.check_module_member(member)

    def test_private_serdev_address(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'input'
            path.write_text('02:11:22:33:44:55\n')
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                boot.private_address(path)
            path.chmod(0o600)
            expected = bytes.fromhex('021122334455')
            self.assertEqual(boot.private_address(path), expected)
            node = {}
            boot.provision_bluetooth(node, expected)
            self.assertEqual(node['local-bd-address'], bytes.fromhex('554433221102'))
            for props in (node, {'qcom,local-bd-address-broken': b''}):
                with self.assertRaises(ValueError):
                    boot.provision_bluetooth(props, expected)
            for bad in ('00:00:00:00:00:00', 'ff:ff:ff:ff:ff:ff',
                        '01:11:22:33:44:55', '02:11:22:33:44', '02:11:22:33:44:zz'):
                path.write_text(bad)
                with self.assertRaises(ValueError):
                    boot.private_address(path)

    def test_wifi_uses_network_order_and_preserves_firmware(self):
        node = {}
        addr = bytes.fromhex('001122334455')
        boot.provision_wifi(node, addr)
        self.assertEqual(node, {'local-mac-address': addr})
        for existing in (node, {'nvmem-cells': b'x'}, {'mac-address': addr}):
            with self.assertRaises(ValueError):
                boot.provision_wifi(existing, addr)
        for invalid in (bytes(6), bytes(5), bytes.fromhex('021122334455'), b'\xff' * 6):
            with self.assertRaises(ValueError):
                boot.provision_wifi({}, invalid)

    def test_wifi_local_unicast_is_opt_in(self):
        addr = bytes.fromhex('de1122334455')
        node = {}
        boot.provision_wifi(node, addr, local=True)
        self.assertEqual(node, {'local-mac-address': addr})
        for invalid in (bytes(6), addr[:-1], bytes.fromhex('001122334455'), b'\xff' * 6):
            with self.assertRaises(ValueError):
                boot.provision_wifi({}, invalid, local=True)
        with self.assertRaises(ValueError):
            boot.provision_wifi(node, addr, local=True)
        args = ['--kernel-dir', '.', '--base-initramfs', '.', '--root', '.', '--output', '.',
                '--dtbo', 'a', 'b', '--bt-address-file', 'bt', '--wifi-address-file', 'factory',
                '--wifi-local-address-file', 'local']
        result = subprocess.run([sys.executable, boot.__file__, *args], capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b'not allowed with argument', result.stderr)

    def test_pas_modular_or_legacy(self):
        init = (ROOT / 'devices/oneplus13/standard/legacy-rootfs.sh').read_text()
        start = init.index('    # With modular PAS')
        stop = len(init)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = 'run() {\n' + init[start:stop].replace('/newroot/', tmp + '/') + '\n}\nrun'
            units = root / 'units'
            (units / 'multi-user.target.wants').mkdir(parents=True)
            module = root / 'usr/lib/modules' / subprocess.check_output(
                ['uname', '-r'], text=True).strip() / 'kernel/drivers/remoteproc/qcom_q6v5_pas.ko'
            module.parent.mkdir(parents=True)
            module.touch()
            link = units / 'multi-user.target.wants/oneplus13-adsp-start.service'
            for modular in (True, False):
                if not modular:
                    module.unlink()
                subprocess.run(['sh', '-ec', 'units="$1"\n' + script, 'init', str(units)], check=True)
                self.assertEqual(link.is_file(), not modular)

    def test_reject_old_graph(self):
        with self.assertRaises((ValueError, KeyError)):
            boot.board((boot.QUALIFIED / 'calibrated.dtb').read_bytes(), [])

    def test_adsp_accel_adds_a_tag_without_relaxing_access(self):
        rules = (ROOT / 'devices/oneplus13/standard/70-oneplus13-peripherals.rules').read_text()
        rule, = [line for line in rules.splitlines() if 'ssc-accel' in line]
        self.assertIn('KERNEL=="fastrpc-adsp-secure"', rule)
        self.assertIn('ENV{IIO_SENSOR_PROXY_TYPE}+="ssc-accel"', rule)
        self.assertIn('SUBSYSTEM=="misc"', rule)
        self.assertIn('ENV{ACCEL_MOUNT_MATRIX}="-1,0,0; 0,-1,0; 0,0,1"', rule)
        self.assertEqual(rules.count('ACCEL_MOUNT_MATRIX'), 1)
        for field in ('MODE', 'GROUP', 'uaccess', 'RUN', 'SYSTEMD_WANTS'):
            self.assertNotIn(field, rule)

    def test_ram_only(self):
        args = boot.CMDLINE.split()
        self.assertIn('oneplus13.ram=1', args)
        self.assertIn('oneplus13.ram_port=8017', args)
        self.assertIn('oneplus13.native_power_key=1', args)
        self.assertEqual([a for a in args if a.startswith('mem_sleep_default=')],
                         ['mem_sleep_default=s2idle'])
        self.assertFalse(any('root=' in a for a in args))

    def test_iris_requires_full_frame_and_correct_luma(self):
        check = importlib.import_module('ram-iris-frame')
        frame = bytearray(bytes(val for val in [81, 145, 41, 235] for _ in range(80)) * 240)
        frame.extend(bytes(320 * 120))
        check.verify(frame)
        with self.assertRaises(ValueError):
            check.verify(frame[:-1])
        frame[320 * 9 + 8] += 7
        with self.assertRaises(ValueError):
            check.verify(frame)

    def test_iris_sequence_requires_all_timestamps_and_pixels(self):
        check = importlib.import_module('ram-iris-frame')
        frame = ('IRIS_FIRMWARE_SESSION_OPENED\n'
                 'IRIS_FRAME_RESULT {"frame_verified":true,"streams_stopped":true,'
                 '"software_fallback":false,"frame_width":320,"frame_height":240}\n')
        with patch.object(check, 'encode', return_value=b'fixture'), \
                patch.object(check.subprocess, 'run') as run, patch('builtins.print'):
            for count in ('', 'IRIS_SEQUENCE 15/16 verified\n'):
                run.return_value = subprocess.CompletedProcess([], 0, frame + count, '')
                with self.assertRaises(RuntimeError):
                    check.direct(Path('client'), Path('/dev/video0'), b'', series=True)
            run.reset_mock()
            run.return_value = subprocess.CompletedProcess([], 0, frame + 'IRIS_SEQUENCE 16/16 verified\n', '')
            check.direct(Path('client'), Path('/dev/video0'), b'', series=True)
            self.assertEqual([c.args[0][2] for c in run.call_args_list], ['h264', 'hevc', 'vp9', 'av1'])
            self.assertTrue(all(c.args[0][1] == '--desktop-series' for c in run.call_args_list))

    def test_player_rejects_empty_short_stale_or_extra_frames(self):
        compare = importlib.import_module('ram-iris-frame').compare_frames
        compare(b'aabb', b'aabb', 2, 2)
        for bad in (b'', b'aa', b'aaaa', b'aabbcc'):
            with self.assertRaises(ValueError):
                compare(b'aabb', bad, 2, 2)
        with self.assertRaises(ValueError):
            compare(b'aa', b'aa', 2, 2)

    def test_iris_clip_boundaries_and_inter_frames(self):
        pack = importlib.import_module('ram-iris-frame').pack_clip
        for ivf in (False, True):
            raw = bytearray(b'DKIF' + bytes(4) + b'VP90' + bytes(20) if ivf else b'')
            packets = []
            expected = bytearray()
            for i in range(16):
                packets.append(dict(pos=str(len(raw)), size='2', flags='K__' if not i else '___'))
                if ivf:
                    raw += (2).to_bytes(4, 'little') + bytes(8)
                raw += bytes([i, i])
                expected += (2).to_bytes(4, 'little') + bytes([i, i])
            self.assertEqual(pack(raw, packets, ivf), expected)
            for bad in (raw[:-1], raw + b'x'):
                with self.assertRaises(ValueError):
                    pack(bad, packets, ivf)
            for key, value in [('pos', '100'), ('flags', 'K__'), ('size', '-1'), ('size', '16385')]:
                invalid = packets.copy()
                invalid[-1] = {**invalid[-1], key: value}
                with self.assertRaises(ValueError):
                    pack(raw, invalid, ivf)
            with self.assertRaises(ValueError):
                pack(raw, packets[:-1], ivf)
            if ivf:
                raw[32] = 0
                with self.assertRaises(ValueError):
                    pack(raw, packets, True)

    def test_scan_counts_no_network_names(self):
        check = importlib.import_module('ram-peripherals')
        with patch.object(check.subprocess, 'run') as run:
            run.return_value = subprocess.CompletedProcess([], 0, '2412 MHz\n5180 MHz\n5955 MHz\n')
            self.assertEqual(check.scan_counts('wlan0'),
                             {'2.4GHz': 1, '5GHz': 1, '6GHz': 1, 'bss': 3})
            self.assertNotIn('SSID', ' '.join(run.call_args.args[0]))
            run.return_value = subprocess.CompletedProcess([], 10, 'ignore')
            self.assertEqual(check.scan_counts('wlan0'), {'nmcli_exit': 10})

    def test_no_peripherals(self):
        check = importlib.import_module('ram-peripherals')
        with tempfile.TemporaryDirectory() as tmp:
            report = check.check_devices(Path(tmp), Path(tmp))
            self.assertEqual(report['wifi'], {})
            self.assertEqual(report['leds'], {})
            self.assertEqual(report['ufs'], {})
            self.assertIsNone(report['battery']['cycle_count'])

    def test_portable_files_have_no_services_or_modem(self):
        package = importlib.import_module('build-device-data')
        files = package.contents(Path('test.tplg'))
        self.assertEqual(len(files), 78)
        self.assertTrue(all(name.startswith(('usr/lib/firmware/', 'usr/share/alsa/ucm2/',
                                             'usr/lib/udev/rules.d/')) for name in files))
        self.assertTrue(all('modem' not in name and '..' not in name for name in files))
        for name in ('firmware/../../etc/shadow', 'firmware/qca/other.bin',
                     'firmware/qcom/sm8750/erhai/adsp.b00/evil', 'firmware/secret'):
            self.assertIsNone(package.ALLOWED.fullmatch(name))

    def test_portable_bundle_rejects_unpinned_topology(self):
        package = importlib.import_module('build-device-data')
        with tempfile.TemporaryDirectory() as tmp:
            topology = Path(tmp) / 'different.tplg'
            topology.write_bytes(b'test')
            out = Path(tmp) / 'data.tar.zst'
            with self.assertRaisesRegex(ValueError, 'tplg'):
                package.build(topology, out)
            self.assertFalse(out.exists())

class TestSliderZram(unittest.TestCase):
    def test_zram_policy(self):
        import configparser
        cfg = configparser.ConfigParser()
        cfg.read(ROOT / 'devices/oneplus13/arch/zram-generator.conf')
        self.assertEqual(cfg.sections(), ['zram0'])
        self.assertEqual(dict(cfg['zram0']), {'zram-size': 'ram * 0.8', 'compression-algorithm': 'lz4'})
        script = (ROOT / 'tools/oneplus13/build-denial-ram.sh').read_text()
        self.assertIn('bluedevil zram-generator', script)
        self.assertIn('root/etc/systemd/zram-generator.conf', script)

    def test_slider_only(self):
        check = importlib.import_module('ram-peripherals')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i, name in enumerate(['power', 'OnePlus 13 Alert Slider', 'touchscreen']):
                path = root / f'class/input/event{i}/device'
                path.mkdir(parents=True)
                (path / 'name').write_text(name + '\n')
            self.assertEqual(check.check_devices(root, root)['slider'], ['event1'])
