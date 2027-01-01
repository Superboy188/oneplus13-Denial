#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host regression tests against the prepared Linux 7.4 sources."""
from pathlib import Path
import hashlib
import os
import re
import resource
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PATCHES = ROOT / 'devices/oneplus13/kernel-patches-7.4'
REQUIRED = ('CONFIG_PM=y', 'CONFIG_PM_SLEEP=y', 'CONFIG_SUSPEND=y',
            'CONFIG_CFG80211=y', 'CONFIG_MAC80211=y', 'CONFIG_ATH12K=m',
            'CONFIG_UHID=y', 'CONFIG_HID_BATTERY_STRENGTH=y', 'CONFIG_HID_MICROSOFT=m')


def config_check(config):
    missing = set(REQUIRED).difference(config.splitlines())
    if missing:
        raise ValueError(f'Missing options {sorted(missing)}')


def require(source, *tokens):
    for token in tokens:
        if token not in source:
            raise ValueError(f'Missing {token}')


def wireless(hw, wow, mac):
    wcn = hw.split('.hw_rev = ATH12K_HW_WCN7860_HW20,', 1)[1].split('.hw_rev =', 1)[0]
    require(wcn, 'BIT(NL80211_IFTYPE_AP)', 'BIT(NL80211_IFTYPE_STATION)',
            '.supports_suspend = true', '.single_pdev_only = true')
    require(hw, 'ath12k_wow_op_suspend', 'ath12k_wow_op_resume',
            'ath12k_wow_op_set_wakeup', 'ath12k_mac_op_sta_state')
    require(wow, 'if (!test_bit(WMI_TLV_SERVICE_WOW,', 'WIPHY_WOWLAN_MAGIC_PKT',
            'WIPHY_WOWLAN_DISCONNECT', 'wiphy->wowlan = &ar->wow.wowlan_support;')
    require(mac, 'ath12k_wow_init(ar)', 'if (!READ_ONCE(ar->scan.range_home))',
            'msleep(arg->min_rest_time);', 'ieee80211_wake_queues(hw);')


def extract(source, name):
    match = re.search(r'^(?:static )?(?:inline )?(?:int|void|bool|u32|u64) ' +
                      re.escape(name) + r'\([^;{}]*\)\n\{', source, re.M)
    if not match:
        raise ValueError(f'Function missing {name}')
    return source[match.start():source.index('\n}', match.end()) + 2]


def host(name, functions, mutation):
    code = '\n'.join(functions)
    mutated = code.replace(*mutation, 1)
    if code == mutated:
        raise ValueError(f'Negative control missing for {name}')
    template = (ROOT / 'tests' / f'batch3_{name}.c').read_text()
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / name
        for body in (code, mutated):
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-O1',
                            '-fsanitize=undefined', '-fno-sanitize-recover=all',
                            '-x', 'c', '-', '-o', exe], text=True, check=True,
                           input=template.replace('/* DRIVER */', body))
            if body == code:
                subprocess.run([exe], check=True, timeout=10)
            else:
                result = subprocess.run([exe], timeout=10, stderr=subprocess.PIPE,
                                        preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0)))
                if result.returncode != -signal.SIGABRT:
                    raise ValueError(f'{name} mutation was not rejected')


def frame_controls(crtc):
    names = ('dpu_crtc_frame_event_work', '_dpu_crtc_wait_for_frame_done',
             'dpu_crtc_arm_frame', 'dpu_crtc_kickoff_clone_mode',
             'dpu_crtc_commit_kickoff', 'dpu_crtc_disable')
    require(crtc, 'init_waitqueue_head(&dpu_crtc->frame_done_wq)',
            'msecs_to_jiffies(DPU_CRTC_FRAME_DONE_TIMEOUT_MS)')
    # Recover the actual completion implementation in isolation, even if
    # TMPDIR is inside this repository. Never patch the prepared tree.
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp).resolve()
        path = Path('drivers/gpu/drm/msm/disp/dpu1/dpu_crtc.c')
        target = scratch / path
        target.parent.mkdir(parents=True)
        target.write_text(crtc)
        subprocess.run(['git', 'apply', '--reverse', f'--include={path}',
                        PATCHES / '44-dpu-drain-frames.patch'], cwd=scratch, check=True,
                       env={**os.environ, 'GIT_CEILING_DIRECTORIES': str(scratch.parent)})
        previous = target.read_text()
    require(previous, 'wait_for_completion_timeout(&dpu_crtc->frame_done_comp,')
    mutation = ('dpu_crtc_arm_frame(crtc);', '/* lost registration */')
    host('frame', ['#define PRE_DRAIN', *[extract(previous, f) for f in names]], mutation)
    host('frame', [extract(crtc, f) for f in names], mutation)


def run(src, config):
    config_check(config.read_text())
    ath = src / 'drivers/net/wireless/ath/ath12k'
    wireless(*[(ath / n).read_text() for n in ('wifi7/hw.c', 'wow.c', 'mac.c')])
    require((ath / 'Makefile').read_text(), 'ath12k-$(CONFIG_PM) += wow.o')
    hid = (src / 'drivers/hid/hid-input.c').read_text()
    host('hid', [extract(hid, 'hidinput_query_battery_capacity'),
                 extract(hid, 'hidinput_get_battery_property')],
         ('ret < len', 'ret < len - 1'))
    drm = src / 'drivers/gpu/drm'
    dpu = drm / 'msm/disp/dpu1'
    crtc = (dpu / 'dpu_crtc.c').read_text()
    if 'bandwidth_ref' in extract(crtc, 'dpu_crtc_atomic_check'):
        raise ValueError('Atomic test acquired a bandwidth reference')
    require(extract(crtc, 'dpu_crtc_commit_kickoff'), 'atomic_inc(&dpu_kms->bandwidth_ref)',
            'dpu_core_perf_crtc_release_bw(crtc)')
    frame_controls(crtc)
    plane = (dpu / 'dpu_plane.c').read_text()
    rect = (drm / 'drm_rect.c').read_text()
    host('dpu', [
        extract(rect, 'clip_scaled'), extract(rect, 'drm_rect_clip_scaled'),
        extract((drm / 'drm_damage_helper.c').read_text(), 'drm_dirtyfb_intersects'),
        extract(crtc, '_dpu_crtc_setup_blend_cfg'),
        *[extract(plane, fn) for fn in ('dpu_plane_is_multirect_capable',
          'dpu_plane_is_parallel_capable', 'dpu_plane_is_multirect_parallel_capable',
          'dpu_plane_try_multirect_parallel', 'dpu_plane_assign_resource_in_stage')]],
        ('r->x2 > (src.x1', 'r->x2 >= (src.x1'))
    iris = src / 'drivers/media/platform/qcom/iris'
    irq = (PATCHES / '21-04-iris-irq-power-off.patch').read_bytes()
    if hashlib.sha256(irq).hexdigest() != 'd3bba0df76576c987fd67ed7cab21bce6e09ff3f762c6077e76dc49b8be47afb':
        raise ValueError('Re-audit the Iris IRQ patch')
    deinit = extract((iris / 'iris_core.c').read_text(), 'iris_core_deinit')
    if deinit.index('mutex_unlock(&core->lock)') > deinit.index('synchronize_irq(core->irq)'):
        raise ValueError('IRQ synchronization under core lock')
    require((iris / 'iris_vpu_common.c').read_text(), 'disable_irq_nosync(core->irq)')
    funcs = [extract((src / 'include/media/v4l2-common.h').read_text(), 'v4l2_buffer_get_timestamp')]
    for file, names in (
            ('common', 'iris_set_ts_metadata'),
            ('state', 'iris_inst_sub_state_change_drain_last iris_inst_sub_state_change_drc_last '
                      'iris_drc_pending iris_drain_pending iris_allow_cmd'),
            ('vdec', 'iris_vdec_start_cmd iris_vdec_stop_cmd'),
            ('vidc', 'iris_dec_cmd'),
            ('buffer', 'iris_get_ts_metadata iris_vb2_buffer_done'),
            ('hfi_gen2_response', 'iris_hfi_gen2_get_driver_buffer_flags iris_hfi_gen2_drc_last '
                                  'iris_hfi_gen2_handle_output_buffer')):
        source = (iris / f'iris_{file}.c').read_text()
        funcs.extend(extract(source, fn) for fn in names.split())
    host('iris', funcs, ('inst->last_buffer_dequeued = false;', 'inst->last_buffer_dequeued = true;'))
    print('Batch 3 host controls passed including HID/DPU/Iris mutations and wireless configuration')


if __name__ == '__main__':
    run(*map(Path, sys.argv[1:]))
