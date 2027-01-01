// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <errno.h>
struct dpu_kms { int bandwidth_ref; } kms;
struct dpu_crtc_state {
    int num_mixers, encoder_mask, clone;
    bool self_refresh_active, bw_control, bw_split_vote, event, active;
} state;
#define drm_crtc_state dpu_crtc_state
struct dpu_crtc { int frame_pending, frame_done_comp, frame_done_wq, play_count, enabled; } dpu;
struct drm_crtc { struct dpu_crtc_state *state; } crtc = { &state };
struct drm_atomic_commit { int unused; } commit;
struct drm_encoder { int encoder_type; } encoders[2] = {{0},{1}};
struct kthread_work { int unused; };
struct dpu_crtc_frame_event { struct kthread_work work; struct drm_crtc *crtc; int event; };
enum { DRM_MODE_ENCODER_VIRTUAL=1, DPU_ENCODER_FRAME_EVENT_DONE=1,
       DPU_ENCODER_FRAME_EVENT_ERROR=2, DPU_ENCODER_FRAME_EVENT_PANEL_DEAD=4,
       INTF_MODE_VIDEO=1 };
static int immediate, invalid, arm_during_release, waiting_event, video;
static int dispatch_event(void);
#define container_of(ptr,type,field) ((type *)(ptr))
#define to_dpu_crtc(c) (&dpu)
#define _dpu_crtc_get_kms(c) (&kms)
#define to_dpu_crtc_state(s) (s)
#define unlikely(x) (x)
#define atomic_inc(x) (++*(x))
#define atomic_inc_return atomic_inc
#define atomic_read(x) (*(x))
static int atomic_dec_if_positive(int *x) { return *x > 0 ? --*x : -1; }
static int atomic_xchg(int *x, int v) { int old = *x; *x = v; return old; }
#define complete_all(x) (*(x)=1)
#define reinit_completion(x) (*(x)=0)
#define wake_up_all(x) (++*(x))
/* Dispatch a queued event between predicate checks, or model a timeout. */
#define wait_event_timeout(wq, cond, timeout) ((cond) || (dispatch_event() && (cond)))
#define wait_for_completion_timeout(x, timeout) (*(x) || (dispatch_event() && *(x)))
#define spin_lock_irqsave(l,f) ((f)=0)
#define spin_unlock_irqrestore(l,f) ((void)(f))
#define DPU_ATRACE_BEGIN(...)
#define DPU_ATRACE_END(...)
#define DRM_DEBUG_ATOMIC(...)
#define DRM_DEBUG_KMS(...)
#define DRM_ERROR(...) ((void)0)
#define DPU_ERROR(...) ((void)0)
#define list_add_tail(...)
#define trace_dpu_crtc_frame_event_done(...)
#define trace_dpu_crtc_frame_event_more_pending(...)
#define trace_dpu_crtc_disable(...)
#define trace_dpu_crtc_disable_frame_pending(...)
#define drm_for_each_encoder_mask(e,dev,m) for ((e)=encoders;(e)<encoders+(m);++(e))
#define drm_crtc_in_clone_mode(s) ((s)->clone)
#define drm_atomic_get_old_crtc_state(s,c) ((c)->state)
#define drm_crtc_vblank_off(c) ((void)0)
#define drm_crtc_send_vblank_event(c,e) ((void)0)
#define pm_runtime_put_sync(d) ((void)0)
#define dpu_encoder_get_intf_mode(e) (video)
#define dpu_encoder_assign_crtc(e,c) ((void)0)
#define dpu_encoder_is_valid_for_commit(e) (!invalid)
#define dpu_encoder_prepare_for_kickoff(e) ((void)0)
#define dpu_encoder_start_frame_done_timer(e) ((void)0)
#define dpu_vbif_clear_errors(k) ((void)(k))
#define dpu_core_perf_crtc_update(c,v) ((void)0)
void dpu_crtc_commit_kickoff(struct drm_crtc *c);
static void dpu_core_perf_crtc_release_bw(struct drm_crtc *c) {
    assert(--kms.bandwidth_ref >= 0);
    if (arm_during_release) {
        arm_during_release = 0;
        dpu_crtc_commit_kickoff(c);
    }
}
static void dpu_encoder_kickoff(struct drm_encoder *e);
/* DRIVER */
static void finish(int event) {
    struct dpu_crtc_frame_event f = {.crtc=&crtc, .event=event};
    dpu_crtc_frame_event_work(&f.work);
}
static int dispatch_event(void) {
    int event = waiting_event;
    waiting_event = 0;
    if (event) finish(event);
    return event;
}
static void dpu_encoder_kickoff(struct drm_encoder *e) {
    /* One terminal CRTC event per registered commit in both kickoff paths. */
    if (immediate && e->encoder_type != DRM_MODE_ENCODER_VIRTUAL) finish(immediate);
}
static void reset(int clone) {
    immediate = invalid = arm_during_release = waiting_event = video = 0;
    state = (struct dpu_crtc_state){.num_mixers=1, .encoder_mask=1+clone, .clone=clone};
    dpu = (struct dpu_crtc){.enabled=1};
    kms.bandwidth_ref = 0;
}
static void idle(void) { assert(!kms.bandwidth_ref && !dpu.frame_pending); }
static int overlap(int clone, int event, int rearm) {
    reset(clone);
    dpu_crtc_commit_kickoff(&crtc);
    if (rearm) {
        /* The next kickoff races the last decrement and its wakeup. */
        arm_during_release = 1;
    } else {
        dpu_crtc_commit_kickoff(&crtc);
        assert(dpu.frame_pending == 2 && kms.bandwidth_ref == 1);
    }
    finish(event);
    assert(dpu.frame_pending == 1 && kms.bandwidth_ref == 1);
    int ret = _dpu_crtc_wait_for_frame_done(&crtc);
    assert(ret == 0 || ret == -ETIMEDOUT);
#ifndef PRE_DRAIN
    assert(dpu.frame_done_wq == rearm);
#endif
    finish(event);
    idle();
    return ret == 0;
}
int main(void) {
    int early = 0;
    for (int clone=0; clone<2; clone++) {
        for (int event=1; event<=2; event++) {
            reset(clone);
            immediate = event;
            dpu_crtc_commit_kickoff(&crtc);
            idle();
            assert(dpu.frame_done_comp || dpu.frame_done_wq);
            reset(clone);
            dpu_crtc_commit_kickoff(&crtc);
            assert(dpu.frame_pending == 1 && !dpu.frame_done_comp && !dpu.frame_done_wq);
            waiting_event = event;
            assert(!_dpu_crtc_wait_for_frame_done(&crtc));
            idle();
            assert(dpu.frame_done_comp || dpu.frame_done_wq);
            early += overlap(clone, event, 0);
            early += overlap(clone, event, 1);
        }
#ifndef PRE_DRAIN
        reset(clone);
        dpu_crtc_commit_kickoff(&crtc);
        arm_during_release = 1;
        waiting_event = DPU_ENCODER_FRAME_EVENT_DONE;
        assert(_dpu_crtc_wait_for_frame_done(&crtc) == -ETIMEDOUT);
        assert(dpu.frame_pending == 1 && dpu.frame_done_wq == 1);
        waiting_event = DPU_ENCODER_FRAME_EVENT_PANEL_DEAD;
        assert(!_dpu_crtc_wait_for_frame_done(&crtc));
        idle();
        assert(dpu.frame_done_wq == 2);
#endif
        for (int mode=0; mode<2; mode++) {
            reset(clone);
            video = mode;
            kms.bandwidth_ref = mode; /* Extra reference held in video mode. */
            dpu_crtc_commit_kickoff(&crtc);
            dpu_crtc_commit_kickoff(&crtc);
            dpu_crtc_disable(&crtc, &commit); /* Timed out, claim the vote once. */
            idle();
            assert(!dpu.enabled);
            finish(DPU_ENCODER_FRAME_EVENT_ERROR);
            finish(DPU_ENCODER_FRAME_EVENT_DONE);
            idle();
            assert(!dpu.frame_done_wq);
        }
        reset(clone); invalid=1; dpu_crtc_commit_kickoff(&crtc); idle(); assert(!dpu.play_count);
        reset(clone); state.num_mixers=0; dpu_crtc_commit_kickoff(&crtc); idle(); assert(!dpu.play_count);
    }
    reset(1); state.encoder_mask=1; dpu_crtc_commit_kickoff(&crtc); idle(); assert(!dpu.play_count);
#ifdef PRE_DRAIN
    assert(early == 8);
    printf("DPU completion control: %d/8 premature disables\n", early);
#else
    assert(!early);
    printf("DPU frame drain: %d/8 premature disables, bandwidth and timeout cases passed\n", early);
#endif
}
