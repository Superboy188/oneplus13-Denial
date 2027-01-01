# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import math
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock

TOOLS = Path(__file__).resolve().parents[1] / 'tools/oneplus13'
spec = importlib.util.spec_from_file_location('hw_ui', TOOLS / 'hw-test-ui.py')
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)


class HardwareUI(unittest.TestCase):
    def session(self):
        backend = Mock()
        session = ui.Session(backend)
        self.addCleanup(lambda: session.close())
        return session, backend

    def test_import_without_gtk(self):
        self.assertEqual(ui.dbfs(32768), 0)
        self.assertAlmostEqual(ui.dbfs(3276.8), -20)
        self.assertEqual(ui.dbfs(0), -math.inf)

    def test_show_both_channels_and_warning(self):
        text = ui.recording_text(dict(levels=((0, 0), (32768, 16384)), warning='一路全静音'))
        self.assertIn('通道 1 · RMS -inf dBFS', text)
        self.assertIn('通道 2 · RMS -6.0 dBFS', text)
        self.assertIn('一路全静音', text)

    def test_loads_single_shared_backend(self):
        backend = ui.load_backend()
        self.assertEqual(backend.FLASH_TIMEOUT_US, 20000)
        self.assertTrue(callable(backend.capture_recording))

    def test_initial_session_does_not_test_hardware(self):
        session, backend = self.session()
        self.assertFalse(session.busy)
        self.assertIsNone(session.recording)
        self.assertFalse(backend.mock_calls)

    def test_snapshot_only_reads_and_optional_receiver_discovery_once(self):
        session, backend = self.session()
        backend.snapshot.return_value = {}
        backend.endpoint.side_effect = RuntimeError('no receiver')
        self.assertIsNone(session.perform('snapshot')['receiver'])
        session.perform('snapshot')
        backend.endpoint.assert_called_once_with(receiver=True)
        self.assertEqual([c[0] for c in backend.mock_calls], ['snapshot', 'endpoint', 'snapshot'])

    def test_audio_actions_reuse_backend(self):
        session, backend = self.session()
        session.perform('left')
        backend.play_channel.assert_called_with(0, receiver=False)
        session.perform('right')
        backend.play_channel.assert_called_with(1, receiver=False)
        session.perform('receiver')
        backend.play_channel.assert_called_with(0, receiver=True)
        recording = dict(pcm=b'in-memory', peak=30, rms=20)
        backend.record_microphone.return_value = recording
        self.assertIs(session.perform('mic'), recording)
        session.perform('play')
        backend.playback_recording.assert_called_once_with(recording)

    def test_ir_nfc_flash_delegate_without_extra_controls(self):
        session, backend = self.session()
        for action in ('ir', 'nfc', 'flash'):
            session.perform(action)
        self.assertEqual([(c[0], c[1]) for c in backend.mock_calls],
                         [('ir', ()), ('desktop_nfc', ()), ('flash', ())])

    def test_microphone_failure_drops_previous_recording(self):
        session, backend = self.session()
        session.recording = dict(pcm=b'previous')
        backend.record_microphone.side_effect = RuntimeError('mic timeout')
        with self.assertRaisesRegex(RuntimeError, 'mic timeout'):
            session.perform('mic')
        self.assertIsNone(session.recording)

    def test_close_waits_for_cleanup_and_blocks_further_jobs(self):
        session, backend = self.session()
        entered, release = threading.Event(), threading.Event()
        def ir():
            entered.set()
            release.wait(3)
        backend.ir.side_effect = ir
        self.assertTrue(session.start('ir'))
        self.assertTrue(entered.wait(2))
        self.assertFalse(session.start('flash'))
        self.assertFalse(session.close())
        release.set()
        event = session.events.get(timeout=3)
        self.assertEqual(event[:2], ('done', 'ir'))
        session.finish()
        self.assertFalse(session.start('nfc'))
        self.assertTrue(session.close())
        backend.flash.assert_not_called()
        backend.desktop_nfc.assert_not_called()

    def test_exception_is_visible_and_not_pass(self):
        session, backend = self.session()
        backend.flash.side_effect = PermissionError('read only')
        session._run('flash')
        event = session.events.get_nowait()
        self.assertEqual(event[:2], ('done', 'flash'))
        self.assertIn('PermissionError', event[3])

    def test_click_during_read_snapshot_runs_after_reading(self):
        session, backend = self.session()
        entered, release = threading.Event(), threading.Event()
        def snapshot():
            entered.set()
            release.wait(3)
            return {}
        backend.snapshot.side_effect = snapshot
        backend.endpoint.side_effect = RuntimeError('no receiver')
        self.assertTrue(session.start('snapshot'))
        self.assertTrue(entered.wait(2))
        self.assertTrue(session.start('ir'))
        self.assertFalse(session.start('flash'))
        backend.ir.assert_not_called()
        release.set()
        self.assertEqual(session.events.get(timeout=3)[:2], ('done', 'snapshot'))
        session.finish()
        self.assertEqual(session.events.get(timeout=3)[:2], ('done', 'ir'))
        session.finish()
        backend.ir.assert_called_once()
        backend.flash.assert_not_called()
        backend.desktop_nfc.assert_not_called()

    def test_permissions_distinguish_presence_and_access(self):
        state = dict(ir=[dict(path='/dev/lirc0', writable=True)], nfc=['nfc0'],
                     cap_net_admin=False, flash=[dict(name='white:flash-0', writable=False,
                     present=True, timeout='200000', current='400000', strobe='0', fault='0')])
        access = ui.access_state(state)
        self.assertTrue(access['ir'][0])
        self.assertFalse(access['nfc'][0])
        self.assertIn('CAP_NET_ADMIN', access['nfc'][1])
        self.assertFalse(access['flash'][0])
        self.assertIn('无写权限', access['flash'][1])
        access = ui.access_state(dict(state, desktop_allowed=True))
        self.assertTrue(access['nfc'][0])
        self.assertFalse(access['flash'][0])

    def test_waveform_zero_and_low_level_visualization(self):
        envelope = [0, 0.0001, 0.0002, 0]
        before = envelope[:]
        pixels = ui.waveform_pixels(envelope)
        self.assertEqual(len(pixels), 264 * 64 * 3)
        self.assertEqual(envelope, before)
        self.assertNotEqual(pixels, ui.waveform_pixels([]))
        self.assertEqual(ui.waveform_pixels([0] * 10), ui.waveform_pixels([]))

    def test_log_output_is_bounded_and_flushed(self):
        events = []
        writer = ui.LogWriter(events.append)
        writer.write('Tag ISO14443 UID ab:cd\npartial')
        self.assertEqual(events, [('log', 'Tag ISO14443 UID ab:cd')])
        writer.flush()
        self.assertEqual(events[-1], ('log', 'partial'))

    def test_unknown_action_is_rejected(self):
        session, backend = self.session()
        with self.assertRaises(ValueError):
            session.start('reboot')
        with self.assertRaises(ValueError):
            session.perform('anything')
        self.assertFalse(backend.mock_calls)


if __name__ == '__main__':
    unittest.main()
