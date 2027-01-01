# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/oneplus13/ram-s2idle-check.py'
spec = importlib.util.spec_from_file_location('bounded_s2idle', SCRIPT)
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


class BoundedS2idleTests(unittest.TestCase):
    def test_deep_and_long_sleeps_rejected_before_access(self):
        for stage, seconds in (('deep', 10), ('none', 4), ('none', 13)):
            with self.subTest(stage=stage, seconds=seconds):
                with patch.object(helper, 'preflight') as preflight:
                    with self.assertRaises(AssertionError):
                        helper.enter(stage, seconds, False)
                    preflight.assert_not_called()

    def test_platform_and_sleep_refuse_missing_persistent_trace(self):
        for stage in ('platform', 'none'):
            with self.subTest(stage=stage), patch.object(helper, 'preflight'), \
                    patch.object(helper.Path, 'is_file', return_value=False), \
                    patch.object(helper, 'read', return_value='platform none'), \
                    patch.object(helper.os, 'open') as watchdog:
                with self.assertRaisesRegex(AssertionError, 'persistent callback'):
                    helper.enter(stage, 5, False)
                watchdog.assert_not_called()

    def test_failed_irq_validation_clears_alarm(self):
        with tempfile.TemporaryDirectory() as directory:
            rtc = Path(directory)
            (rtc / 'since_epoch').write_text('100')
            (rtc / 'wakealarm').write_text('')
            with (patch.object(helper, 'RTC', rtc), patch.object(helper, 'preflight'),
                  patch.object(helper, 'rtc_count', return_value=4),
                  patch.object(helper.time, 'sleep')):
                with self.assertRaises(AssertionError):
                    helper.rtc_awake()
            self.assertEqual((rtc / 'wakealarm').read_text(), '0')

    def test_failed_entry_clears_one_shot_alarm_and_disarms_watchdog(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            pm, rtc, wd = (base / name for name in ('pm', 'rtc', 'wd'))
            for d in (pm, rtc, wd / 'device'):
                d.mkdir(parents=True)
            for name, value in dict(pm_async='1', pm_print_times='0', pm_debug_messages='0',
                                    pm_test='[none] devices').items():
                (pm / name).write_text(value)
            (wd / 'device/hypervisor_status').write_text('result=0 enabled=1 expired=0 elapsed_raw=0')
            once = base / 'once'
            once.write_text('N')
            console = Path('/sys/module/printk/parameters/console_suspend')
            original_read = helper.read
            original_write = helper.write

            def read(path):
                return 'Y' if path == console else original_read(path)

            def write(path, value):
                if path == console:
                    return
                if path == pm / 'state':
                    raise OSError('injected suspend failure')
                if path == once:
                    value = 'Y' if value else 'N'
                original_write(path, value)

            with (patch.multiple(helper, PM=pm, RTC=rtc, WD=wd, ONCE=once),
                  patch.object(helper, 'preflight'), patch.object(helper, 'stats', return_value={}),
                  patch.object(helper, 'read', side_effect=read),
                  patch.object(helper, 'write', side_effect=write),
                  patch.object(helper, 'ioctl', return_value=32),
                  patch.object(helper.os, 'open', return_value=123),
                  patch.object(helper.os, 'write') as magic,
                  patch.object(helper.os, 'close') as close):
                with self.assertRaisesRegex(OSError, 'injected'):
                    helper.enter('devices', 10, True)
            magic.assert_called_once_with(123, b'V')
            close.assert_called_once_with(123)
            self.assertEqual(once.read_text(), 'N')
            self.assertEqual((rtc / 'wakealarm').read_text(), '0')
            self.assertEqual((pm / 'pm_test').read_text(), 'none')
            self.assertEqual((pm / 'pm_async').read_text(), '1')
            self.assertEqual((pm / 'pm_print_times').read_text(), '0')


if __name__ == '__main__':
    unittest.main()
