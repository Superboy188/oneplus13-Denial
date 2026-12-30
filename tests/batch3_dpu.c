// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdio.h>
typedef uint32_t u32;
typedef uint64_t u64;
struct drm_rect { int x1, y1, x2, y2; };
#define drm_mode_rect drm_rect
#define drm_rect_width(r) ((r)->x2 - (r)->x1)
#define drm_rect_height(r) ((r)->y2 - (r)->y1)
#define drm_rect_visible(r) (drm_rect_width(r)>0 && drm_rect_height(r)>0)
#define drm_plane_state_src(s) ((s)->src)
#define min(a,b) ((a)<(b)?(a):(b))
#define mul_u32_u32(a,b) ((u64)(a)*(b))
#define DIV_ROUND_UP_ULL(a,b) (((a)+(b)-1)/(b))
#define DIV_ROUND_DOWN_ULL(a,b) ((a)/(b))
#define DRM_DEBUG_ATOMIC(...) ((void)0)
#define DRM_BLEND_ALPHA_OPAQUE 65535
enum { DRM_MODE_BLEND_PIXEL_NONE, DRM_MODE_BLEND_PREMULTI, DRM_MODE_BLEND_COVERAGE };
enum { DPU_BLEND_FG_ALPHA_FG_CONST=1, DPU_BLEND_BG_ALPHA_BG_CONST=2,
       DPU_BLEND_BG_ALPHA_FG_PIXEL=4, DPU_BLEND_BG_MOD_ALPHA=8,
       DPU_BLEND_BG_INV_MOD_ALPHA=16, DPU_BLEND_BG_INV_ALPHA=32,
       DPU_BLEND_FG_ALPHA_FG_PIXEL=64, DPU_BLEND_FG_MOD_ALPHA=128,
       DPU_BLEND_FG_INV_MOD_ALPHA=256 };
enum { DPU_SSPP_RECT_SOLO, DPU_SSPP_RECT_0, DPU_SSPP_RECT_1 };
enum { DPU_SSPP_MULTIRECT_NONE, DPU_SSPP_MULTIRECT_PARALLEL };
enum { DPU_SSPP_SMART_DMA_V1, DPU_SSPP_SMART_DMA_V2 };
#define test_bit(n,v) (*(v)&(1U<<(n)))
#define drm_rotation_90_or_270(r) ((r)&(2|8))
#define MSM_FORMAT_IS_YUV(f) ((f)->yuv)
#define MSM_FORMAT_IS_UBWC(f) ((f)->ubwc)
#define msm_framebuffer_format(f) (f)
struct msm_format { bool yuv, ubwc, alpha_enable; };
struct drm_plane_state {
	struct drm_rect src;
	struct msm_format *fb;
	void *plane;
	u32 alpha, pixel_blend_mode;
};
struct dpu_plane_state { struct drm_plane_state base; int stage; };
struct dpu_cap { u32 features, max_linewidth; };
struct dpu_hw_sspp { struct dpu_cap *cap; };
struct dpu_sw_pipe { struct dpu_hw_sspp *sspp; int multirect_mode, multirect_index; };
struct dpu_sw_pipe_cfg { struct drm_rect src_rect, dst_rect; u32 rotation; };
struct dpu_hw_mixer {
	struct { void (*setup_blend_config)(struct dpu_hw_mixer *, int, u32, u32, u32); } ops;
};
struct dpu_crtc_mixer { struct dpu_hw_mixer *hw_lm; };
struct dpu_mdss_version;
struct drm_crtc;
struct dpu_rm_sspp_requirements;
struct dpu_global_state { int left; };
struct dpu_kms { int rm; struct { struct dpu_cap *caps; } *catalog; };
static struct dpu_kms kms;
static struct dpu_cap cap = { 2, 8192 };
static struct dpu_hw_sspp pipes[] = { {&cap}, {&cap} };
static struct dpu_kms *_dpu_plane_get_kms(void *plane) { return &kms; }
static struct dpu_hw_sspp *dpu_rm_reserve_sspp(int *rm, struct dpu_global_state *g,
		struct drm_crtc *crtc, struct dpu_rm_sspp_requirements *req)
{
	return g->left ? &pipes[--g->left] : NULL;
}
static u32 fg, bg, op;
static void blend(struct dpu_hw_mixer *lm, int stage, u32 a, u32 b, u32 mode)
{
	assert(stage == 2);
	fg = a;
	bg = b;
	op = mode;
}
/* DRIVER */
int main(void)
{
	struct msm_format fmt = { .alpha_enable = true };
	struct dpu_plane_state p = { .base.fb = &fmt, .stage = 2 };
	struct dpu_hw_mixer lm = { .ops.setup_blend_config = blend };
	struct dpu_crtc_mixer m = { &lm };
	struct drm_rect src = {0, 0, 200 << 16, 40 << 16};
	struct drm_rect dst = {-20, 10, 80, 30}, screen = {0, 0, 1440, 3168};
	struct drm_rect clips[] = {{0, 0, 40, 1}, {199, 39, 210, 50}};
	struct dpu_sw_pipe pipe[2] = {0};
	struct dpu_sw_pipe_cfg cfg[2] = {
		{{0,0,720,3168}, {0,0,720,3168}, 1},
		{{720,0,1440,3168}, {720,0,1440,3168}, 1}
	};
	struct dpu_global_state pool = {2};
	typeof(*kms.catalog) catalog = {&cap};
	kms.catalog = &catalog;
	assert(drm_rect_clip_scaled(&src, &dst, &screen));
	assert(src.x1 == 40 << 16 && dst.x1 == 0 && src.x2 == 200 << 16);
	p.base.src = src;
	assert(!drm_dirtyfb_intersects(&p.base, clips, 1));
	assert(drm_dirtyfb_intersects(&p.base, clips, 2));
	assert(drm_dirtyfb_intersects(&p.base, NULL, 0));
	p.base.src.x1--;
	assert(drm_dirtyfb_intersects(&p.base, clips, 1));
	clips[0].x2 = 0;
	assert(drm_dirtyfb_intersects(&p.base, clips, 1));
	dst = (struct drm_rect){1440, 0, 1480, 20};
	assert(!drm_rect_clip_scaled(&src, &dst, &screen));
#define ASSIGN() dpu_plane_assign_resource_in_stage(pipe,cfg,&p.base,&pool,NULL,NULL)
	assert(!ASSIGN() && pool.left == 1 && pipe[0].sspp == pipe[1].sspp);
	assert(pipe[1].multirect_index == DPU_SSPP_RECT_1);
	fmt.yuv = true;
	assert(ASSIGN() == -ENODEV);
	pool.left = 2;
	assert(!ASSIGN() && !pool.left && pipe[0].sspp != pipe[1].sspp);
	fmt.yuv = false;
	for (int i = 0; i < 2; i++) {
		cfg[0].rotation = i ? 8 : 2;
		pool.left = 1;
		assert(ASSIGN() == -ENODEV);
	}
	cfg[0].rotation = 1;
	cfg[0].dst_rect.x2--;
	pool.left = 1;
	assert(ASSIGN() == -ENODEV);
	p.base.alpha = 32768;
	_dpu_crtc_setup_blend_cfg(&m, &p, &fmt, NULL);
	assert(fg == 32768 && bg == 32767 && op == 3);
	p.base.pixel_blend_mode = DRM_MODE_BLEND_PREMULTI;
	_dpu_crtc_setup_blend_cfg(&m, &p, &fmt, NULL);
	assert(bg == fg && op == (1|4|8|16));
	p.base.pixel_blend_mode = DRM_MODE_BLEND_COVERAGE;
	_dpu_crtc_setup_blend_cfg(&m, &p, &fmt, NULL);
	assert(op == (64|4|128|256|8|16));
	fmt.alpha_enable = false;
	_dpu_crtc_setup_blend_cfg(&m, &p, &fmt, NULL);
	assert(op == 3);
	puts("DPU allocation, scaled clips, damage and alpha passed");
}
