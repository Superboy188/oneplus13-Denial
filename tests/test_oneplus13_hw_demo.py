# SPDX-License-Identifier: GPL-2.0-only
import array
import contextlib
import importlib.util
import io
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch, Mock

TOOLS = Path(__file__).resolve().parents[1] / 'tools/oneplus13'
spec = importlib.util.spec_from_file_location('demo', TOOLS / 'hw-test-demo.py')
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


class Demo(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = io.StringIO()
        redirect = contextlib.redirect_stdout(self.out)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def test_dry_menu_and_all(self):
        action = Mock(side_effect=AssertionError)
        with patch.dict(demo.TESTS, {k: (action, k) for k in demo.TESTS}):
            self.assertEqual(demo.main(['--dry-run', '--all']), 0)
            self.assertEqual(self.out.getvalue().count('[dry-run]'), 6)
            with patch('builtins.input', return_value='2'):
                self.assertEqual(demo.main(['--dry-run']), 0)
            self.assertEqual(demo.main(['receiver', '--dry-run']), 0)
            action.assert_not_called()

    def test_desktop_action_only_for_explicit_single_request(self):
        with patch.object(demo, 'has_capability', return_value=False), patch.object(demo.os, 'access', return_value=True), \
                patch.object(demo.subprocess, 'run', return_value=Mock(returncode=0, stdout='[]', stderr='')) as run, \
                patch.object(demo, 'check_only'), patch.dict(demo.TESTS, {k: (Mock(), k) for k in demo.TESTS}):
            for args in (['flash', '--check'], ['nfc', '--dry-run'], ['--all']):
                self.assertEqual(demo.main(args), 0)
            run.assert_not_called()
            self.assertEqual(demo.main(['flash']), 0)
            run.assert_not_called()
            self.assertEqual(demo.main(['nfc']), 0)
            self.assertEqual(run.call_args.args[0], [demo.HELPER])

    def test_helper_rejects_other_commands_and_policy_is_local(self):
        import subprocess
        import xml.etree.ElementTree as ET
        action = ET.parse(TOOLS / 'org.oneplus13.nfc.policy').find('action')
        self.assertEqual(action.get('id'), demo.POLICY)
        self.assertEqual(action.findtext('annotate'), demo.HELPER)
        self.assertEqual({e.tag: e.text for e in action.find('defaults')},
                         {'allow_active': 'yes', 'allow_inactive': 'no', 'allow_any': 'no'})
        for args in (['flash', '100'], ['nfc', '--all'], ['health']):
            p = subprocess.run(['/usr/bin/python3', '-I', TOOLS / 'oneplus13-nfc-poll', *args], capture_output=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(b'usage: oneplus13-nfc-poll', p.stderr)

    def test_ufs(self):
        for suffix in list('abcdef') + ['a' + str(i) for i in range(1, 140)]:
            d = self.root / ('sd' + suffix)
            d.mkdir()
            (d / 'ro').write_text('1')
            (d / 'stat').write_text('0 ' * 17)
        self.assertTrue(demo.storage(self.root))
        for n in (4, 6, 11, 13):
            values = ['0'] * 17
            values[n] = '1'
            (self.root / 'sdb/stat').write_text(' '.join(values))
            self.assertFalse(demo.storage(self.root))
        (self.root / 'sdb/stat').write_text('0 ' * 17)
        (self.root / 'sda1/ro').write_text('0')
        self.assertFalse(demo.storage(self.root))
        (self.root / 'sda1').rename(self.root / 'sdg')
        self.assertFalse(demo.storage(self.root))

    def test_partition_write_is_not_hidden_by_clean_disk_stats(self):
        for name in ['sd' + c for c in 'abcdef'] + ['sda' + str(i) for i in range(1, 140)]:
            node = self.root / name
            node.mkdir()
            (node / 'ro').write_text('1')
            (node / 'stat').write_text('0 ' * 17)
        stats = ['0'] * 17
        stats[6] = '1'
        (self.root / 'sda3/stat').write_text(' '.join(stats))
        data = demo.storage_snapshot(self.root)
        self.assertFalse(data['ok'])
        self.assertEqual(data['dirty'], ['sda3'])

    def test_thermal(self):
        for i in range(20):
            zone = self.root / f'thermal_zone{i}'
            zone.mkdir()
            (zone / 'type').write_text(('cpu-' if i < 16 else 'cpuss-') + str(i))
            for n, t in enumerate((105, 115, 95)):
                (zone / f'trip_point_{n}_temp').write_text(str(t * 1000))
                (zone / f'trip_point_{n}_type').write_text('critical' if n == 1 else 'passive')
        self.assertTrue(demo.thermal(self.root))
        (zone / 'trip_point_1_type').write_text('hot')
        self.assertFalse(demo.thermal(self.root))

    def test_audio(self):
        for i in range(2):
            pcm = array.array('h', demo.tone(i))
            self.assertEqual(max(pcm[1-i::2]), 0)
            self.assertTrue(0 < max(pcm[i::2]) <= 1800)
        with patch.object(demo.subprocess, 'check_output',
                          return_value='1 alsa_output.Mic.monitor\n2 alsa_input.HiFi__Mic__source'):
            self.assertEqual(demo.endpoint(True), 'alsa_input.HiFi__Mic__source')
            with self.assertRaises(RuntimeError):
                demo.endpoint(receiver=True)

    def test_capture(self):
        with patch.object(demo.subprocess, 'Popen') as popen, \
                patch.object(demo.select, 'select', return_value=([1], [], [])), \
                patch.object(demo.os, 'read', return_value=b'\xff\x7f' * 288000) as reader:
            proc = popen.return_value.__enter__.return_value
            proc.poll.return_value = None
            samples = array.array('h', demo.capture('mic'))
            self.assertEqual(len(samples), 288000)
            self.assertLessEqual(max(samples), 2400)
            reader.return_value = b''
            with self.assertRaises(RuntimeError):
                demo.capture('mic')
            self.assertEqual(proc.terminate.call_count, 2)

    def test_pcm_levels_and_no_amplification(self):
        self.assertEqual(demo.pcm_levels(array.array('h', [0, 0])), (0, 0))
        self.assertEqual(demo.pcm_levels(array.array('h', [30, -30])), (30, 30))
        with self.assertRaisesRegex(RuntimeError, 'empty microphone'):
            demo.pcm_levels(array.array('h'))
        with patch.object(demo.subprocess, 'Popen') as popen, \
                patch.object(demo.select, 'select', return_value=([1], [], [])), \
                patch.object(demo.os, 'read', return_value=array.array('h', [30] * 288000).tobytes()):
            proc = popen.return_value.__enter__.return_value
            proc.poll.return_value = 0
            samples = array.array('h', demo.capture('mic'))
            self.assertEqual(max(samples), 30)
            self.assertIn('RMS 30.00', self.out.getvalue())
            self.assertIn('no automatic amplification', self.out.getvalue())

    def test_stereo_preserves_phase_and_warns_about_unverified_channels(self):
        for frame, warning in [([30, -30], ''), ([0, -30], '全静音'), ([30, 30], '完全相同')]:
            raw = array.array('h', frame * 144000).tobytes()
            with self.subTest(frame=frame), patch.object(demo.subprocess, 'Popen') as popen, \
                    patch.object(demo.select, 'select', return_value=([1], [], [])), \
                    patch.object(demo.os, 'read', side_effect=[raw[:3], raw[3:7], raw[7:]]):
                updates = Mock()
                rec = demo.capture_recording('mic', updates)
                self.assertIn('--channels=2', popen.call_args.args[0])
                self.assertEqual(rec['pcm'], raw)
                self.assertEqual(rec['levels'], ((frame[0], frame[0]), (30, 30)))
                self.assertEqual(rec['seconds'], 3)
                self.assertEqual(len(rec['envelope']), 300)
                self.assertEqual(bool(rec['warning']), bool(warning))
                self.assertIn(warning, rec['warning'])
                self.assertEqual([call.args[1] for call in updates.call_args_list], [30, 30])

    def test_audio_under_desktop_user(self):
        with patch.object(demo.os, 'geteuid', return_value=0), \
                patch.object(demo.subprocess, 'run') as run:
            with self.assertRaisesRegex(RuntimeError, 'without sudo'):
                demo.audio(mic=True)
            run.assert_not_called()

    def test_check_mode_never_calls_actions(self):
        action = Mock(side_effect=AssertionError('hardware action'))
        with patch.dict(demo.TESTS, {k: (action, k) for k in demo.TESTS}), \
                patch.object(demo, 'check_only') as check:
            self.assertEqual(demo.main(['--check', '--all']), 0)
            self.assertEqual(check.call_count, 6)
            action.assert_not_called()

    def test_capability(self):
        for value, expected in [('1000', True), ('0', False), ('1', False)]:
            with patch.object(demo.Path, 'read_text', return_value='CapEff:\t'+value+'\n'):
                self.assertEqual(demo.has_capability(12), expected)
        with patch.object(demo.Path, 'read_text', side_effect=OSError):
            self.assertFalse(demo.has_capability(12))

    def test_nfc_permission_before_socket_or_power(self):
        (self.root / 'nfc/nfc0').mkdir(parents=True)
        with patch.object(demo, 'SYS', self.root), \
                patch.object(demo.shutil, 'which', return_value=None), \
                patch.object(demo, 'has_capability', return_value=False), \
                patch.object(demo.socket, 'socket') as sock:
            with self.assertRaisesRegex(RuntimeError, 'CAP_NET_ADMIN'):
                demo.nfc()
            sock.assert_not_called()

    def test_nec(self):
        frames = demo.nec_frames()
        self.assertEqual(len(frames[0]), 67)
        self.assertEqual(sum(x == 1690 for x in frames[0]), 16)
        self.assertLessEqual(sum(sum(f[::2]) for f in frames), 110000)
        writer = io.BytesIO()
        with patch.object(demo.time, 'sleep'), patch.object(demo.time, 'monotonic', return_value=1):
            demo.send_nec(writer)
            self.assertEqual(len(writer.getvalue()), 4 * (67 + 8 * 3))
            with patch.object(demo, 'nec_frames', return_value=[[9001]]):
                with self.assertRaises(RuntimeError):
                    demo.send_nec(writer)

    def test_flash_limits_and_cleanup(self):
        led = self.root / 'leds/white:flash-0'
        led.mkdir(parents=True)
        saved = dict(brightness='0', flash_timeout='200000', flash_brightness='400000', flash_strobe='0')
        for name, value in saved.items():
            (led / name).write_text(value)
        with patch.object(demo, 'SYS', self.root), patch.object(demo.time, 'sleep', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                demo.flash()
            self.assertEqual({p.name: demo.read(p) for p in led.iterdir()}, saved)
            real_read = demo.read
            def clipped(p):
                return '50000' if real_read(p) == '25000' else real_read(p)
            with patch.object(demo, 'read', side_effect=clipped):
                with self.assertRaises(RuntimeError):
                    demo.flash()
            self.assertEqual({p.name: demo.read(p) for p in led.iterdir()}, saved)
            (led / 'brightness').write_text('1')
            with self.assertRaises(RuntimeError):
                demo.flash()

    def test_flash_permission_preflight_changes_nothing(self):
        led = self.root / 'leds/white:flash-0'
        led.mkdir(parents=True)
        saved = dict(brightness='0', flash_timeout='200000',
                     flash_brightness='400000', flash_strobe='0')
        for name, value in saved.items():
            (led / name).write_text(value)
        with patch.object(demo, 'SYS', self.root), \
                patch.object(demo.os, 'access', return_value=False), \
                patch.object(demo, 'put') as put:
            with self.assertRaisesRegex(RuntimeError, 'No flash settings were changed'):
                demo.flash()
            put.assert_not_called()
            self.assertEqual({p.name: demo.read(p) for p in led.iterdir()}, saved)

    def test_flash_20ms_timer_verified_before_strobe_and_restored(self):
        led = self.root / 'leds/white:flash-0'
        led.mkdir(parents=True)
        saved = dict(brightness='0', flash_timeout='200000',
                     flash_brightness='400000', flash_strobe='0')
        for name, value in saved.items():
            (led / name).write_text(value)
        writes = []
        real_put = demo.put
        def put(path, value):
            writes.append((path.name, value))
            real_put(path, value)
        with patch.object(demo, 'SYS', self.root), patch.object(demo, 'put', side_effect=put), \
                patch.object(demo.time, 'sleep'):
            demo.flash()
        self.assertEqual(writes[:3], [('flash_timeout', 20000),
                                    ('flash_brightness', 25000), ('flash_strobe', 1)])
        self.assertEqual(writes[3:], [('flash_strobe', 0),
                                    ('flash_brightness', 400000), ('flash_timeout', 200000)])
        self.assertEqual({p.name: demo.read(p) for p in led.iterdir()}, saved)

    def test_ir_cooldown_before_open(self):
        with patch.object(demo, '_last_ir', -float('inf')):
            self.assertEqual(demo.ir_cooldown_remaining(), 0)
        with patch.object(demo, '_last_ir', 10), \
                patch.object(demo.time, 'monotonic', return_value=11), \
                patch.object(demo.os, 'open') as opening:
            self.assertEqual(demo.ir_cooldown_remaining(), 4)
            with self.assertRaisesRegex(RuntimeError, 'cooling down'):
                demo.ir()
            opening.assert_not_called()

    def test_shared_snapshot_has_no_hardware_actions(self):
        with patch.object(demo, 'SYS', self.root / 'class'), \
                patch.object(demo, 'DEV', self.root / 'dev'), \
                patch.object(demo.shutil, 'which', return_value=None), \
                patch.object(demo, 'put') as put, \
                patch.object(demo.subprocess, 'run') as run, \
                patch.object(demo.socket, 'socket') as socket:
            data = demo.snapshot()
            self.assertFalse(data['storage']['ok'])
            self.assertEqual(data['usb']['devices'], [])
            put.assert_not_called()
            run.assert_not_called()
            socket.assert_not_called()

    def test_dbus_reads_without_service_activation(self):
        with patch.object(demo.shutil, 'which', return_value='/usr/bin/busctl'), \
                patch.object(demo.subprocess, 'run') as run:
            run.return_value = Mock(returncode=0, stdout='b true\n')
            self.assertTrue(demo.dbus_boolean('org.bluez', '/org/bluez/hci0',
                                             'org.bluez.Adapter1', 'Powered'))
            self.assertIn('--auto-start=no', run.call_args.args[0])
            run.return_value = Mock(returncode=1, stdout='')
            self.assertIsNone(demo.dbus_boolean('missing', '/', 'interface', 'property'))

    def test_nfc_protocol_and_identifier_formats(self):
        for attr, raw, expected in [(7, b'\x01\x02', 'UID 01:02'),
                                    (27, b'\x0a\x0b', 'UID 0a:0b'),
                                    (8, bytes(range(12)), 'PUPI 00:01:02:03'),
                                    (9, bytes(range(18)), 'IDm 01:02:03:04:05:06:07:08')]:
            target = demo.nfc_target({4: struct.pack('I', 2), 3: struct.pack('I', 16), attr: raw})
            self.assertEqual(target['identifier'], expected.split()[1])
            text = demo.format_target(target)
            self.assertIn('protocol ISO14443-A', text)
            self.assertIn(expected, text)

    def test_netlink(self):
        self.assertEqual(demo.attributes(demo.attr(7, b'abc') + demo.attr(1, 2))[7], b'abc')
        with self.assertRaises(RuntimeError):
            demo.attributes(b'\0' * 4)
        n = object.__new__(demo.Nfc)
        n.seq, n.family, n.found, n.sock = 1, 32, set(), Mock()
        event = struct.pack('IHHIIBBH', 28, 32, 0, 0, 0, 9, 1, 0) + demo.attr(1, 5)
        n.sock.recvfrom.return_value = (event, (0, 0))
        list(n.receive(demo.time.monotonic() + 1))
        self.assertEqual(n.found, {5})

    def test_nfc_uid_busy_and_timeout(self):
        n = object.__new__(demo.Nfc)
        dev = {1: bytes(4), 2: b'nfc0\0', 3: b'\xfe\0\0\0', 12: b'\0'}
        n.found = {0}
        n.request = Mock(side_effect=[[dev], [], [], [{4: bytes(4), 7: b'\xab\xcd'}], [], []])
        n.poll()
        self.assertIn('ab:cd', self.out.getvalue())
        self.assertEqual([c.args[0] for c in n.request.call_args_list], [1, 2, 6, 8, 7, 3])
        n.found.clear()
        n.receive = Mock(side_effect=TimeoutError)
        n.request = Mock(side_effect=[[dev], [], [], [], []])
        n.poll()
        self.assertEqual([c.args[0] for c in n.request.call_args_list], [1, 2, 6, 7, 3])
        dev[12] = b'\1'
        n.request = Mock(return_value=[dev])
        with self.assertRaises(RuntimeError):
            n.poll()
        n.request.assert_called_once()

    def test_sshd(self):
        text = (TOOLS / 'build-arch-plasma.sh').read_text()
        conf = text.split("10-oneplus13.conf <<'CFG'\n")[1].split('\nCFG')[0]
        settings = dict(row.split(maxsplit=1) for row in conf.splitlines())
        self.assertEqual(settings['ListenAddress'], '0.0.0.0')
        self.assertEqual(settings['AuthenticationMethods'], 'publickey')
        self.assertEqual(settings['AllowUsers'], 'superboy')
        for k in ['PermitRootLogin', 'PasswordAuthentication', 'KbdInteractiveAuthentication']:
            self.assertEqual(settings[k], 'no')
