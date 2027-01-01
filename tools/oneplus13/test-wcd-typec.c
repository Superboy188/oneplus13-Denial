// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#define BIT(i) (1U << (i))
#define GENMASK(h,l) ((~0U << (l)) & (~0U >> (31 - (h))))
#define FIELD_PREP(m,v) (((v) << __builtin_ctz(m)) & (m))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(*(a)))
#define USB_TYPEC_DP_SID 0xff01
#define TYPEC_ORIENTATION_REVERSE 2
#define IS_ENABLED(x) 1
#define IS_ERR_OR_NULL(p) (!(p) || (uintptr_t)(p) >= (uintptr_t)-4095)
#define smp_load_acquire(p) (*(p))
#define guard(x) (void)
#define mutex_lock(p) ((void)0)
#define mutex_unlock(p) ((void)0)
#define dev_get_drvdata(p) (p)
#define typec_mux_get_drvdata(p) ((p)->priv)
#define typec_mux_set wcd939x_typec_mux_set
#define usleep_range(a,b) ((void)0)
/* ENUMS */
struct alt { unsigned int svid; };
struct typec_mux_dev { void *priv; };
struct typec_mux_state { struct alt *alt; unsigned long mode; };
struct snd_soc_component { void *dev; };
struct snd_soc_jack { int n; };
struct cfg { bool typec_analog_mux; };
struct cb { void (*clk_setup)(void *, bool); };
struct wcd_mbhc {
	bool started;
	struct cfg *cfg;
	struct snd_soc_jack *jack;
	struct cb *mbhc_cb;
	void *component;
};
struct wcd939x_priv {
	struct wcd_mbhc *wcd_mbhc;
	struct snd_soc_jack *jack;
	struct cfg mbhc_cfg;
	int mbhc_lock;
	bool typec_audio;
};
static int reports, start_error;
#define wcd_mbhc_write_field(...) ((void)0)
#define schedule_work(p) (++reports)
#define wcd_mbhc_stop(m) ((m)->started = false)
static int wcd_mbhc_start(struct wcd_mbhc *m, struct cfg *cfg, struct snd_soc_jack *jack)
{
	m->cfg = cfg;
	m->jack = jack;
	m->started = !start_error;
	return start_error;
}
static unsigned int regs[0x500], calls, fail, protect;
static int update(unsigned int reg, unsigned int mask, unsigned int value)
{
	assert(reg < ARRAY_SIZE(regs));
	if (++calls == fail)
		return -EIO;
	regs[reg] = (regs[reg] & ~mask) | (value & mask);
	return 0;
}
static int checked(unsigned int, unsigned int, unsigned int);
#define regmap_clear_bits(p,r,m) checked(r,m,0)
#define regmap_set_bits(p,r,m) checked(r,m,m)
#define regmap_update_bits(p,r,m,v) checked(r,m,v)
#define regmap_write_bits regmap_update_bits
#define regmap_write(p,r,v) checked(r,~0U,v)
struct wcd939x_usbss {
	unsigned int orientation, svid;
	unsigned long mode;
	bool configured, usb_connected;
	struct typec_mux_dev *codec;
};
/* FUNCTIONS */
#define LANES (WCD_USBSS_SWITCH_SETTINGS_ENABLE_DNL_SWITCHES | WCD_USBSS_SWITCH_SETTINGS_ENABLE_DPR_SWITCHES)
static int checked(unsigned int reg, unsigned int mask, unsigned int value)
{
	if (protect && reg == WCD_USBSS_SWITCH_SETTINGS_ENABLE)
		assert(!(mask & LANES));
	if (protect && reg == WCD_USBSS_SWITCH_SELECT0)
		assert(!(mask & (WCD_USBSS_SWITCH_SELECT0_DNL_SWITCHES | WCD_USBSS_SWITCH_SELECT0_DPR_SWITCHES)));
	return update(reg, mask, value);
}
int main(void)
{
	struct cb cb = {};
	struct wcd_mbhc m = { .mbhc_cb = &cb };
	struct wcd939x_priv priv = { .mbhc_cfg.typec_analog_mux = true };
	struct snd_soc_component component = { &priv };
	struct snd_soc_jack jack = {};
	struct typec_mux_dev codec = { &priv };
	struct wcd939x_usbss usb = { .codec = &codec };
	struct typec_mux_dev mux = { &usb };
	struct alt dp = { USB_TYPEC_DP_SID }, other = { 1 };
	struct typec_mux_state st = { .mode = TYPEC_STATE_SAFE };

	assert(TYPEC_MODE_AUDIO == (int)TYPEC_DP_STATE_D);
	assert(wcd_mbhc_typec_report_plug(NULL) == -EINVAL);
	assert(wcd_mbhc_typec_report_unplug((void *)-1) == -EINVAL);
	assert(wcd939x_codec_set_jack(&component, &jack, NULL) == -ENODEV);
	priv.wcd_mbhc = &m;
	m.started = true;
	assert(wcd_mbhc_typec_report_plug(&m) == -EINVAL);
	m.cfg = &priv.mbhc_cfg;
	assert(wcd_mbhc_typec_report_unplug(&m) == -EINVAL);
	m.started = false;
	assert(!wcd939x_usbss_mux_set(&mux, &st) && usb.usb_connected);
	assert((regs[WCD_USBSS_SWITCH_SETTINGS_ENABLE] & LANES) == LANES);
	protect = 1;
	st.mode = TYPEC_STATE_USB;
	assert(!wcd939x_usbss_mux_set(&mux, &st));
	st.alt = &dp;
	st.mode = TYPEC_DP_STATE_D;
	fail = calls + 2;
	assert(wcd939x_usbss_mux_set(&mux, &st) == -EIO && !usb.configured);
	assert(!wcd939x_usbss_mux_set(&mux, &st) && usb.configured);
	assert(!priv.typec_audio && !reports);
	st.alt = &other;
	assert(wcd939x_usbss_mux_set(&mux, &st) == -EOPNOTSUPP);
	protect = 0;
	st.alt = NULL;
	assert(!wcd939x_usbss_mux_set(&mux, &st) && priv.typec_audio && !reports);
	assert(!usb.usb_connected);
	start_error = -EIO;
	assert(wcd939x_codec_set_jack(&component, &jack, NULL) == -EIO && !priv.jack);
	assert(wcd_mbhc_typec_report_plug(&m) == -EINVAL);
	start_error = 0;
	assert(!wcd939x_codec_set_jack(&component, &jack, NULL) && reports == 1);
	assert(!wcd939x_usbss_mux_set(&mux, &st) && reports == 1);
	st.alt = &dp;
	assert(!wcd939x_usbss_mux_set(&mux, &st) && reports == 2 && !priv.typec_audio);
	assert(!wcd939x_codec_set_jack(&component, NULL, NULL) && !m.started);
	st.alt = NULL;
	assert(!wcd939x_usbss_mux_set(&mux, &st) && reports == 2);
	puts("WCD939x: DP/audio alias, jack lifetime, USB2 continuity and retry OK");
}
