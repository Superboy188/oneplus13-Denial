# SPDX-License-Identifier: GPL-2.0-only
import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

script = Path(__file__).resolve().parents[1] / "tools/oneplus13/ram-power-snapshot.py"
spec = importlib.util.spec_from_file_location("power_snapshot", script)
power = importlib.util.module_from_spec(spec)
spec.loader.exec_module(power)


class PowerSnapshotTests(unittest.TestCase):
    def test_drm_split_rectangles_are_one_plane(self):
        state = """plane[43]: plane-0
    crtc=crtc-0
    fb=106
        allocated by = kwin_wayland
        format=AR30 little-endian
    sspp[0]=sspp_8
    sspp[1]=sspp_8
plane[49]: plane-1
    crtc=(null)
    fb=0
plane[55]: plane-2
    crtc=crtc-0
    fb=111
        format=NV12
crtc[103]: crtc-0
    active=1
connector[36]: DSI-1
    crtc=crtc-1
"""
        planes = power.drm_planes(state)
        self.assertEqual([p["id"] for p in planes], [43, 55])
        self.assertEqual(planes[0]["allocator"], "kwin_wayland")
        self.assertEqual(planes[1]["crtc"], "crtc-0")
        self.assertIsNone(power.drm_planes(None))
        self.assertEqual(power.drm_planes("plane[43]: plane-0\n    fb=0"), [])

    def setUp(self):
        self.before = {
            "kernel": "test", "boot_id": "boot", "boottime": 120, "monotonic": 110,
            "suspend": {"success": "2", "fail": "0"}, "wakeups": {"key": 1},
            "sleep": {k: {"count": 4, "ticks": 100} for k in ("aosd", "cxsd", "ddr")},
            "spi_shutdown_errors": 0,
        }
        self.after = copy.deepcopy(self.before)
        self.after.update(boottime=150, monotonic=120, wakeups={"key": 2})
        self.after["suspend"]["success"] = "3"

    def test_forced_links_distinguish_late_binding_and_missing_devices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            late = root / "late/consumer:platform:display"
            late.mkdir(parents=True)
            (late / "status").write_text("active\n")
            gmu = root / "clk/consumer:platform:3d37000.gmu"
            (gmu / "consumer/power").mkdir(parents=True)
            (gmu / "status").write_text("available\n")
            (gmu / "consumer/power/runtime_status").write_text("suspended\n")
            links = power.current_sync_links(["late", "clk", "missing"], root)
            self.assertEqual(links["late"], {})
            self.assertIsNone(links["missing"])
            self.assertEqual(links["clk"]["platform:3d37000.gmu"],
                             {"bound": False, "runtime": "suspended", "status": "available"})

    def test_count_and_duration(self):
        data = "Count: 3\nLast Entered At: 120\nAccumulated Duration: 9876543210"
        self.assertEqual(power.counter(data, "Count"), 3)
        self.assertEqual(power.counter(data, "Accumulated Duration"), 9876543210)
        self.assertIsNone(power.counter(None, "Count"))

    def test_direct_clock_counts_include_prepared_but_disabled_clocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "clk_summary").write_text("display 2 2 0")
            for name, count in (("display", "0"), ("leak", "1")):
                (root / name).mkdir()
                (root / name / "clk_enable_count").write_text("0")
                (root / name / "clk_prepare_count").write_text(count)
            self.assertEqual(power.prepared_clocks(root), [["leak", "0", "1"]])

    def test_spi_delta_reports_lost_log_as_unknown(self):
        self.before["spi_shutdown_errors"] = 3
        self.assertIsNone(power.compare(self.before, self.after)["spi_shutdown_error_delta"])
        self.after["spi_shutdown_errors"] = 5
        self.assertEqual(power.compare(self.before, self.after)["spi_shutdown_error_delta"], 2)

    def test_memory_path_keeps_active_only_and_does_not_sum_hops(self):
        rows = ''' node  tag  avg  peak
llcc_mc@a 0 2188000
  cpu.pmu 3 0 2188000
ebi@a 0 2188000
  cpu.pmu 3 0 2188000
  gpu 7 0 0
  host.pcie 7 0 1969000
other 0 1
  host.pcie 7 0 1'''
        data = power.ddr_requests(rows)
        self.assertEqual(list(data), ['ebi@a'])
        self.assertEqual(data['ebi@a']['peak_kBps'], 2188000)
        self.assertEqual([r['device'] for r in data['ebi@a']['requests']],
                         ['cpu.pmu', 'host.pcie'])
        self.assertEqual(len(power.sleep_votes(rows)), 2)
        self.assertIsNone(power.ddr_requests(rows.replace('ebi@a', 'other')))
        self.assertIsNone(power.ddr_requests(rows.replace('gpu 7', 'gpu ?')))
        self.assertIsNone(power.ddr_requests(None))

    def test_suspend_success_does_not_imply_soc_sleep(self):
        result = power.compare(self.before, self.after)
        self.assertEqual(result["suspended_seconds"], 20)
        self.assertEqual(result["suspend_delta"], {"success": 1, "fail": 0})
        self.assertEqual(result["wakeups"], {"key": 1})
        self.assertFalse(result["soc_counters_and_duration_increased"])
        for stats in self.after["sleep"].values():
            stats.update(count=5, ticks=200)
        self.assertTrue(power.compare(self.before, self.after)["soc_counters_and_duration_increased"])
        for bad in (None, 1, 100):
            self.after["sleep"]["ddr"]["ticks"] = bad
            self.assertFalse(power.compare(self.before, self.after)["soc_counters_and_duration_increased"])

    def test_forced_sync_handles_nested_provider_name_and_duplicates(self):
        msg = "[  11.5] qcom-rpmhpd 16500000.rsc:power-controller: Timed out. Forcing sync_state()\n"
        self.assertEqual(power.forced_sync_providers(msg * 2 + "other: Timed out.\n"),
                         ["16500000.rsc:power-controller"])

    def test_pm_test_success_does_not_reuse_wake_irq(self):
        self.before['pm_test_waits_in_log'] = 1
        self.after.update(pm_test_waits_in_log=2, last_wake_irq={'irq': 23}, monotonic=140)
        result = power.compare(self.before, self.after)
        self.assertEqual(result['pm_test_waits_delta'], 1)
        self.assertEqual(result['suspended_seconds'], 0)
        self.assertIsNone(result['last_wake_irq'])

    def test_only_show_irq_after_new_suspend(self):
        self.after["last_wake_irq"] = {"irq": 23, "actions": "pmic_pwrkey"}
        self.assertEqual(power.compare(self.before, self.after)["last_wake_irq"]["irq"], 23)
        self.after["suspend"]["success"] = "2"
        self.assertIsNone(power.compare(self.before, self.after)["last_wake_irq"])

    def test_ddr_lpm_excludes_frequency_rows_and_handles_missing_modes(self):
        row = "DDR LPM Stat Name:0xd0\tcount:1\tDuration (ticks):"
        self.before["ddr_stats"] = row + "100\n" + row.replace("0xd0", "0xd4") + "0"
        self.after["ddr_stats"] = row + "175\nDDR Freq 200Mhz:\tCP IDX:1\tcount:1\tDuration (ticks):5"
        self.assertEqual(power.compare(self.before, self.after)["ddr_lpm_delta"], {
            "0xd0": {"count": 0, "ticks": 75}, "0xd4": {"count": None, "ticks": None}})

    def test_reboot_and_reversed_samples_are_rejected(self):
        with self.assertRaises(ValueError):
            power.compare(self.after, self.before)
        self.after["boot_id"] = "other"
        with self.assertRaises(ValueError):
            power.compare(self.before, self.after)

    def test_frequency_is_for_whole_sample_and_missing_is_unknown(self):
        row = "DDR Freq 547Mhz:\tCP IDX:2\tcount:1\tDuration (ticks):"
        self.before["ddr_stats"] = row + "100"
        self.after["ddr_stats"] = row + "480000100\n" + row.replace("547", "200") + "123"
        result = power.compare(self.before, self.after)
        self.assertEqual(result["sample_seconds"], 30)
        self.assertEqual(result["suspended_seconds"], 20)
        self.assertEqual(result["ddr_mhz_seconds_in_sample"], {"547": 25, "200": None})

    def test_dark_and_discharging_are_independent_of_system_suspend(self):
        for sample, counter in ((self.before, '4000000'), (self.after, '3998000')):
            sample['battery'] = dict(status='Discharging', charge_counter=counter)
            sample['idle_state'] = dict(dpms={'card1-DSI-1': 'Off'}, power_inputs={
                'qcom-battmgr-usb': '0', 'qcom-battmgr-wls': '0'})
        self.after['suspend']['success'] = '2'
        self.after['monotonic'] = 140
        result = power.compare(self.before, self.after)
        self.assertTrue(result['panel_off_at_both_ends'])
        self.assertEqual(result['charge_drop_uAh'], 2000)
        self.assertEqual(result['suspended_seconds'], 0)
        self.after['idle_state']['dpms'] = {}
        self.assertFalse(power.compare(self.before, self.after)['panel_off_at_both_ends'])
        for wls in ('1', None):
            self.before['idle_state']['power_inputs']['qcom-battmgr-wls'] = wls
            self.assertIsNone(power.compare(self.before, self.after)['charge_drop_uAh'])

    def test_idle_counter_reset_and_missing_runtime_are_not_residency(self):
        self.before['idle_state'] = dict(irqs={'1:timer': 9, '2:gpio': 33},
            runtime={'dsi': {'runtime_active_time': '200'}}, genpd={'mmcx/S0': dict(ms=500)})
        self.after['idle_state'] = dict(irqs={'1:timer': 12, '2:gpio': 2},
            genpd={'mmcx/S0': dict(ms=30500)})
        result = power.compare(self.before, self.after)
        self.assertEqual(result['top_irq_delta'], [('1:timer', 3)])
        self.assertIsNone(result['runtime_delta_ms']['dsi']['runtime_active_time'])
        self.assertEqual(result['genpd_idle_delta']['mmcx/S0'], dict(ms=30000, entries=None))

    def test_ibs_state_and_counter_changes_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ibs = root / 'hci1/ibs'
            ibs.mkdir(parents=True)
            (ibs / 'tx_vote').write_text('N\n')
            (ibs / 'tx_ibs_state').write_text('0')
            (ibs / 'ibs_sent_wakes').write_text('3')
            (ibs / 'ibs_recv_sleeps').write_text('4')
            start = power.ibs_stats(root)
            self.assertEqual(start['hci1']['tx_vote'], 'N')
            self.assertEqual(start['hci1']['tx_ibs_state'], '0')
            (ibs / 'ibs_sent_wakes').write_text('5')
            (ibs / 'ibs_recv_sleeps').write_text('1')
            self.before['idle_state'] = dict(ibs=start, pci_power={'wifi': 'D0'})
            self.after['idle_state'] = dict(ibs=power.ibs_stats(root), pci_power={'wifi': 'D3hot'})
            result = power.compare(self.before, self.after)
            delta = result['ibs_delta']['hci1']
            self.assertEqual(delta['ibs_sent_wakes'], 2)
            self.assertIsNone(delta['ibs_recv_sleeps'])
            self.assertIsNone(delta['rx_votes_on'])
            self.assertNotIn('tx_vote', delta)
            self.assertEqual(result['pci_power_endpoints'], [{'wifi': 'D0'}, {'wifi': 'D3hot'}])

    def test_missing_radio_samples_are_unknown(self):
        self.before['idle_state'] = dict(ibs={'hci0': dict(tx_votes_on='1')})
        result = power.compare(self.before, self.after)
        self.assertIsNone(result['ibs_delta']['hci0']['tx_votes_on'])
        self.assertEqual(result['pci_power_endpoints'], [None, None])

    def test_resume_failure_despite_success_and_stale_last_device(self):
        self.before['suspend']['failed_resume'] = '0'
        self.after['suspend'].update(failed_resume='1', last_failed_dev='a600000.usb',
                                     last_failed_step='resume', last_failed_errno='0')
        result = power.compare(self.before, self.after)
        self.assertEqual(result['suspend_delta'], dict(success=1, fail=0))
        self.assertEqual(result['pm_stage_failure_delta'], dict(failed_resume=1))
        self.assertEqual(result['last_pm_failure']['last_failed_dev'], 'a600000.usb')
        self.before['suspend']['failed_resume'] = '1'
        self.assertIsNone(power.compare(self.before, self.after)['last_pm_failure'])

    def test_no_polling_inside_unplugged_window(self):
        with patch.object(power.Path, 'glob', return_value=['panel']), \
                patch.object(power, 'read', side_effect=['On', 'Off', '1', 'Off', '0', '0']), \
                patch.object(power.time, 'sleep') as sleep, \
                patch.object(power, 'snapshot', side_effect=[self.before, self.after]) as collect:
            pair = power.idle_window(30)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [1, 1, 18, 30])
        self.assertEqual(collect.call_count, 2)
        self.assertEqual(pair['delta']['sample_seconds'], 30)

    def test_trace_decodes_cmd_db_and_records_equal_votes(self):
        db = "0x30000: cx.lvl [00 00]\n0x50000: MC0\n0x41d00: ldob11\n"
        log = """[ 1.0] PM: suspend entry (deep)
[ 1.1] op13-pm icc valid=1 paths=1 truncated=0
[ 1.1] op13-pm path ebi@interconnect-1 1c00000.pcie 7 0 1
[ 1.1] op13-pm rsc attempts=1 ret=0 captured=1 dirty=0 singles=2 batches=1 truncated=0
[ 1.1] op13-pm vote 30000 2 2
[ 1.1] op13-pm vote 41d04 ffffffff 1
[ 1.1] op13-pm batch 50000 0 40000000
[ 1.1] op13-pm end
[ 1.2] PM: suspend exit"""
        result = power.suspend_trace(log, db)
        self.assertTrue(result["complete"])
        self.assertEqual(result["memory_clients"], ["1c00000.pcie"])
        self.assertEqual(result["nonzero_arc_sleep"], ["cx.lvl"])
        self.assertEqual(result["votes"][1]["resource"], "ldob11+0x4")
        self.assertIsNone(result["votes"][1]["sleep"])
        self.assertFalse(result["batches"][0]["valid"])
        self.assertEqual(result["batches"][0]["resource"], "MC0")
        for bad in ("paths=2", "valid=0", "attempts=0", "ret=-16", "truncated=1"):
            key = bad.split("=")[0] + "="
            self.assertFalse(power.suspend_trace(log.replace(key + ("1" if key in
                             ("paths=", "attempts=", "valid=") else "0"), bad), db)["complete"])
        self.assertIsNone(power.suspend_trace(log + "\nPM: suspend entry (deep)", db))
        self.assertFalse(power.suspend_trace(log.split("op13-pm end")[0], db)["complete"])

    def test_trace_not_reused_when_suspend_failed_or_multiple(self):
        self.after["suspend_trace"] = {"complete": True}
        for success, fail in (("2", "0"), ("4", "0"), ("3", "1")):
            self.after["suspend"].update(success=success, fail=fail)
            self.assertIsNone(power.compare(self.before, self.after)["suspend_trace"])
