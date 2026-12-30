// SPDX-License-Identifier: GPL-2.0-only
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#include <linux/videodev2.h>
typedef uint64_t u64;
typedef uint32_t u32;
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define NSEC_PER_SEC 1000000000L
#define NSEC_PER_USEC 1000L
#define do_div(n,d) ((n)/=(d))
enum iris_inst_sub_state {
	IRIS_INST_SUB_DRAIN=1, IRIS_INST_SUB_DRAIN_LAST=2, IRIS_INST_SUB_DRC=4,
	IRIS_INST_SUB_DRC_LAST=8, IRIS_INST_SUB_FIRST_IPSC=16,
	IRIS_INST_SUB_INPUT_PAUSE=32, IRIS_INST_SUB_OUTPUT_PAUSE=64
};
enum { IRIS_INST_DEINIT, IRIS_INST_STREAMING, IRIS_INST_ERROR };
enum { BUF_ATTR_QUEUED=1, BUF_ATTR_DEQUEUED=2, BUF_INPUT=3, BUF_OUTPUT=4 };
enum { HFI_BUF_FW_FLAG_LAST=1, HFI_BUF_FW_FLAG_PSC_LAST=2 };
enum { HFI_GEN2_PICTURE_IDR=1, HFI_GEN2_PICTURE_I=2, HFI_GEN2_PICTURE_CRA=4,
       HFI_GEN2_PICTURE_BLA=8, HFI_GEN2_PICTURE_P=16, HFI_GEN2_PICTURE_B=32,
       HFI_GEN2_PICTURE_NOSHOW=64 };
enum { VB2_BUF_STATE_ERROR=1, VB2_BUF_STATE_DONE=2 };
struct vb2_queue { bool streaming, last; };
struct vb2_buffer { u64 timestamp; u32 payload; };
struct vb2_v4l2_buffer {
	struct vb2_buffer vb2_buf;
	u32 flags, sequence;
	struct v4l2_timecode timecode;
};
struct iris_buffer { u32 index, device_addr, data_offset, data_size, flags, attr, type; u64 timestamp; };
struct iris_hfi_buffer { u32 index, base_address, data_offset, data_size, flags; u64 timestamp; };
struct v4l2_m2m_buffer { struct iris_buffer vb; };
struct v4l2_m2m_ctx {
	struct vb2_queue src, dst;
	bool stopped;
	struct v4l2_m2m_buffer slot;
};
struct iris_inst;
typedef int (*command)(struct iris_inst *, u32);
struct iris_hfi_session_ops { command session_drain, session_resume_drc, session_resume_drain; };
struct iris_inst {
	struct v4l2_m2m_ctx *m2m_ctx;
	const struct iris_hfi_session_ops *hfi_session_ops;
	u32 metadata_idx, sequence_cap, sequence_out, state, sub_state;
	bool capture_setup_pending, last_buffer_dequeued, src_change_pending, stopping;
	struct { u64 ts_ns, ts_us; u32 flags; struct v4l2_timecode tc; } tss[VIDEO_MAX_FRAME];
	struct { u32 picture_type, data_corrupt, overflow; } hfi_frame_info;
};
#define iris_inst_hfi_gen2 iris_inst
#define to_iris_inst_hfi_gen2(x) (x)
#define to_iris_buffer(x) (x)
#define v4l2_m2m_for_each_dst_buf_safe(ctx,b,n) \
	for ((b)=&(ctx)->slot,(n)=NULL; (b); (b)=(n))
#define v4l2_m2m_get_src_vq(c) (&(c)->src)
#define v4l2_m2m_get_dst_vq(c) (&(c)->dst)
#define vb2_is_streaming(q) ((q)->streaming)
#define v4l2_m2m_has_stopped(c) ((c)->stopped)
#define v4l2_m2m_clear_state(c) ((c)->stopped=false)
#define v4l2_m2m_mark_stopped(c) ((c)->stopped=true)
#define vb2_clear_last_buffer_dequeued(q) ((q)->last=false)
#define vb2_set_plane_payload(b,n,v) ((b)->payload=(v))
#define dev_err(...) ((void)0)
#define mutex_lock(...) ((void)0)
#define mutex_unlock(...) ((void)0)
#define iris_get_inst(f) ((f)->inst)
#define iris_free_retired_dpbs(i) ((void)0)
struct file { struct iris_inst *inst; };
static int eos, changes, recycled, commands, failure, done;
static struct vb2_v4l2_buffer out;
#define v4l2_event_queue_fh(f,e) do { assert((e)->type==V4L2_EVENT_EOS); eos++; } while(0)
#define v4l2_m2m_buf_done(v,s) (done=(s))
#define iris_helper_find_buf(i,t,n) (&out)
static int send_cmd(struct iris_inst *i, u32 port) { commands++; return failure; }
static int iris_queue_buffer(struct iris_inst *i, struct iris_buffer *b) { recycled++; return 0; }
static int iris_vdec_setup_pending_capture(struct iris_inst *i) { return -EINVAL; }
static void iris_vdec_src_change(struct iris_inst *i) { changes++; }
static int iris_inst_change_sub_state(struct iris_inst *i, u32 clear, u32 set)
{
	i->sub_state = (i->sub_state & ~clear) | set;
	return 0;
}
static int iris_inst_change_state(struct iris_inst *i, u32 state) { i->state=state; return 0; }
/* DRIVER */
int main(void)
{
	struct v4l2_m2m_ctx ctx = {0};
	struct iris_hfi_session_ops ops = { send_cmd, send_cmd, send_cmd };
	struct iris_inst i = {.m2m_ctx=&ctx, .hfi_session_ops=&ops, .state=IRIS_INST_STREAMING};
	struct file f = { &i };
	struct v4l2_decoder_cmd stop = {.cmd=V4L2_DEC_CMD_STOP}, start = {.cmd=V4L2_DEC_CMD_START};
	struct vb2_v4l2_buffer in = { .flags=V4L2_BUF_FLAG_TIMECODE };
	struct iris_buffer *b = &ctx.slot.vb;
	struct iris_hfi_buffer h = { .base_address=1, .index=2 };
	struct v4l2_buffer pts = {.timestamp.tv_usec=-500000};

	assert(v4l2_buffer_get_timestamp(&pts)==4294467296000ULL);
	pts.timestamp.tv_sec=-1;
	pts.timestamp.tv_usec=500000;
	assert((int64_t)v4l2_buffer_get_timestamp(&pts)==-500000000);
	for (u32 j=0; j<VIDEO_MAX_FRAME; j++) {
		in.vb2_buf.timestamp = (u64)j << 34;
		in.timecode.frames = j;
		iris_set_ts_metadata(&i, &in);
	}
	iris_get_ts_metadata(&i, UINT64_MAX, &out);
	assert(!out.flags && !out.timecode.frames);
	iris_get_ts_metadata(&i, 3ULL << 34, &out);
	assert(out.timecode.frames==3);
	in.vb2_buf.timestamp = 3ULL << 34;
	in.timecode.frames = 42;
	iris_set_ts_metadata(&i,&in);
	iris_get_ts_metadata(&i,3ULL << 34,&out);
	assert(out.timecode.frames==42);
	for (int mask=0;mask<3;mask++) {
		ctx.src.streaming=mask&1;
		ctx.dst.streaming=mask&2;
		assert(!iris_dec_cmd(&f,NULL,&stop) && !commands && !i.sub_state);
	}
	ctx.src.streaming=ctx.dst.streaming=true;
	failure=-EIO;
	assert(iris_dec_cmd(&f,NULL,&stop)==-EIO && !i.sub_state);
	failure=0;
	for (int pass=1;pass<=2;pass++) {
		*b=(struct iris_buffer){.device_addr=1,.index=2,.type=BUF_OUTPUT,.attr=BUF_ATTR_QUEUED};
		out=(struct vb2_v4l2_buffer){0};
		assert(!iris_dec_cmd(&f,NULL,&stop));
		assert(iris_dec_cmd(&f,NULL,&stop)==-EBUSY);
		assert(iris_dec_cmd(&f,NULL,&start)==-EBUSY);
		h.flags=0;
		assert(!iris_hfi_gen2_handle_output_buffer(&i,&h) && recycled==pass);
		h.flags=HFI_BUF_FW_FLAG_LAST;
		h.index=3;
		assert(iris_hfi_gen2_handle_output_buffer(&i,&h)==-EINVAL && !iris_drain_pending(&i));
		h.index=2;
		assert(!iris_hfi_gen2_handle_output_buffer(&i,&h) && iris_drain_pending(&i));
		assert(!iris_vb2_buffer_done(&i,b) && done==VB2_BUF_STATE_DONE);
		assert(ctx.stopped && i.last_buffer_dequeued && eos==pass);
		assert(iris_hfi_gen2_handle_output_buffer(&i,&h)==-EINVAL);
		ctx.dst.last=true;
		failure=-EIO;
		assert(iris_dec_cmd(&f,NULL,&start)==-EIO && ctx.dst.last && ctx.stopped);
		failure=0;
		assert(!iris_dec_cmd(&f,NULL,&start));
		assert(!ctx.dst.last && !ctx.stopped && !i.sub_state && !i.last_buffer_dequeued);
	}
	i.src_change_pending=true;
	i.sub_state=IRIS_INST_SUB_DRC|IRIS_INST_SUB_INPUT_PAUSE;
	b->attr=BUF_ATTR_QUEUED;
	h.flags=HFI_BUF_FW_FLAG_PSC_LAST;
	out=(struct vb2_v4l2_buffer){0};
	assert(!iris_hfi_gen2_handle_output_buffer(&i,&h) && changes==1);
	assert(b->flags==V4L2_BUF_FLAG_LAST && !iris_vb2_buffer_done(&i,b));
	assert(done==VB2_BUF_STATE_DONE && eos==2 && !ctx.stopped);
	assert(!iris_dec_cmd(&f,NULL,&start) && !i.last_buffer_dequeued);
	b->attr=BUF_ATTR_QUEUED;
	h.flags=0;
	h.data_size=99;
	h.timestamp=3ULL<<34;
	out=(struct vb2_v4l2_buffer){0};
	assert(!iris_hfi_gen2_handle_output_buffer(&i,&h) && !iris_vb2_buffer_done(&i,b));
	assert(out.vb2_buf.timestamp==h.timestamp && out.timecode.frames==42);
	i.hfi_frame_info.data_corrupt=true;
	b->attr=BUF_ATTR_QUEUED;
	assert(!iris_hfi_gen2_handle_output_buffer(&i,&h) && (b->flags & V4L2_BUF_FLAG_ERROR));
	puts("Iris timestamps, STOP/START, recycle, stale LAST, EOS and DRC passed");
}
