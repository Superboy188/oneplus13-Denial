/* SPDX-License-Identifier: GPL-2.0-only */
/* Host self-test included after the extracted DPU functions. */
static void fractional_votes(void)
{
	struct dpu_perf_cfg cfg = { .max_bw_high = 28500000, .min_prefill_lines = 35,
		.bw_inefficiency_factor = 120, .clk_inefficiency_factor = 105 };
	struct dpu_caps caps = { 4096 };
	struct dpu_mdss_cfg catalog = { &cfg, &caps };
	struct drm_plane plane = { .catalog = &catalog };
	struct msm_format fmt = { 4, 1440, 3168 };
	struct dpu_plane_state p = { .base = { .plane = &plane, .visible = true, .fb = &fmt,
		.src = {0, 0, 1440 << 16, 3168 << 16}, .dst = {0, 0, 1440, 2112} } };
	struct dpu_crtc_state cs = { .base = { .enable = true, .num_mixers = 2,
		.adjusted_mode = {1440, 3168, 3200, 3184, 3188}, .planes = {&p.base} } };
	struct drm_display_mode *mode = &cs.base.adjusted_mode;
	struct drm_crtc crtc = {0};
	struct dpu_sw_pipe_cfg *pipe = p.pipe_cfg;
	struct dpu_kms saved = kms;
	u64 bw, clk;

	kms.perf.perf_cfg = &cfg;
	kms.perf.max_core_clk_rate = kms.perf.max_opp_clk_rate = ACTUAL_MDP_OPP;
	kms.aa569_spr = &kms;
	CHECK(!dpu_plane_split(&plane, &p.base, &cs.base));
	CHECK(drm_rect_width(&pipe[0].src_rect) == 720 && drm_rect_width(&pipe[1].src_rect) == 720);
	CHECK(old_plane_bw(&catalog, &fmt, mode, pipe) == 1209600000);
	CHECK(_dpu_plane_calc_bw(&catalog, &fmt, mode, pipe) == 1814400000);
	CHECK(!dpu_plane_calc_aa569_perf(&p.base, mode, &bw, &clk));
	CHECK(bw == 3628800000ULL && clk == 414720000);
	CHECK(!dpu_core_perf_crtc_check(&crtc, &cs.base));
	CHECK(cs.new_perf.bw_ctl == 5336470589ULL && cs.new_perf.core_clk_rate == 533647059);
	CHECK(cs.new_perf.max_per_pipe_ib == 5336471);
	cfg.max_bw_high = 5336470;
	CHECK(dpu_core_perf_crtc_check(&crtc, &cs.base) == -E2BIG);
	cfg.max_bw_high = 28500000;
	p.base.dst.y2 = 1900;
	CHECK(!dpu_plane_split(&plane, &p.base, &cs.base));
	CHECK(dpu_core_perf_crtc_check(&crtc, &cs.base) == -E2BIG);

	/* Exercise independent widths, short, equal and long blanking, and
	 * all the rounding boundaries around 1x, 1.5x, 2x and 4x.
	 */
	for (unsigned blank = 1; blank <= 70; blank++) {
		mode->vtotal = 3168 + blank;
		mode->vsync_start = 3168 + blank / 4;
		mode->vsync_end = 3168 + blank / 2;
		for (unsigned h = 1; h <= 4 * 37; h++) {
			u64 pixels = (u64)mode->vtotal * 120;
			u64 height = h > 37 ? h : 37;
			u64 fetch = (pixels * 719 * 4 * height + 36) / 37;
			u64 clock = (pixels * 721 * height + 36) / 37;

			pipe->src_rect = (struct drm_rect){0, 0, 719, h};
			pipe->dst_rect = (struct drm_rect){0, 0, 721, 37};
			if (blank < 35)
				fetch = fetch * 35 / blank;
			CHECK(_dpu_plane_calc_bw(&catalog, &fmt, mode, pipe) == fetch);
			CHECK(_dpu_plane_calc_clk(mode, pipe) == clock);
			if (h <= 37 || !(h % 37))
				CHECK(old_plane_bw(&catalog, &fmt, mode, pipe) == fetch);
		}
	}
	mode->vtotal = 65535;
	pipe->src_rect = pipe->dst_rect = (struct drm_rect){0, 0, 8192, 16};
	CHECK(_dpu_plane_calc_clk(mode, pipe) == 8192ULL * 65535 * 120);
	CHECK(_dpu_plane_calc_bw(&catalog, &fmt, mode, pipe) == 8192ULL * 65535 * 120 * 4);
	pipe->src_rect.y2 = INT32_MAX;
	CHECK(dpu_plane_calc_aa569_perf(&p.base, mode, &bw, &clk) == -EOVERFLOW);
	pipe->src_rect.y2 = 16;
	mode->vtotal = mode->vdisplay;
	CHECK(dpu_plane_calc_aa569_perf(&p.base, mode, &bw, &clk) == -EOVERFLOW);
	pipe->dst_rect.y2 = 0;
	CHECK(dpu_plane_calc_aa569_perf(&p.base, mode, &bw, &clk) == -EINVAL);
	kms = saved;
	puts("3:2 dual-pipe fetch 2419200000 -> 3628800000 B/s, 10360 scale/prefill cases passed");
}
