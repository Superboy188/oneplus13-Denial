// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>

#define WCD_MBHC_DEF_BUTTONS 8
#define WCD939X_ANA_MBHC_BTN0 0x301a
#define WCD939X_MBHC_BTN0_VTH 0xfc
struct device_node {
	int count;
	int uv[8];
};
struct device { struct device_node *of_node; };
struct wcd_mbhc_config {
	int hs_thr, hph_thr, btn_high[8];
	bool hphl_swh, gnd_swh;
};
struct snd_soc_component { int fields[8]; };
static int errors;
#define dev_dbg(...) ((void)0)
#define dev_err(...) (++errors)
#define of_property_read_bool(...) false
#define of_property_read_u32(...) (-1)

static int of_property_read_u32_array(struct device_node *np, const char *name,
				      int *values, int count)
{
	assert(!strcmp(name, "qcom,mbhc-buttons-vthreshold-microvolt"));
	assert(count == 8);
	if (np->count < count)
		return -1;
	memcpy(values, np->uv, sizeof(np->uv));
	return 0;
}

static void snd_soc_component_write_field(struct snd_soc_component *component,
					  int reg, unsigned int mask, int val)
{
	int i = reg - WCD939X_ANA_MBHC_BTN0;

	assert(i >= 0 && i < 8 && mask == 0xfc);
	assert(val >= 0 && val <= 63);
	component->fields[i] = val;
}

/* PARSE */
/* PROGRAM */

int main(void)
{
	struct device_node node = {
		.uv = { 130000, 131000, 253000, 425000, 426000, 426000, 426000, 426000 },
	};
	const int fields[8] = { 10, 10, 20, 34, 34, 34, 34, 34 };
	struct device dev = { .of_node = &node };

	for (int n = 0; n <= 8; n++) {
		struct snd_soc_component hw = {0};
		struct wcd_mbhc_config cfg = { .hs_thr = 1700, .hph_thr = 50 };

		node.count = n;
		errors = 0;
		assert(!wcd_dt_parse_mbhc_data(&dev, &cfg));
		assert(errors == (n != 8));
		assert(cfg.hs_thr == 1700 && cfg.hph_thr == 50);
		wcd939x_mbhc_program_btn_thr(&hw, NULL, cfg.btn_high, 8, false);
		for (int i = 0; i < 8; i++) {
			assert(cfg.btn_high[i] == (n < 8 ? 500 : node.uv[i] / 1000));
			assert(hw.fields[i] == (n < 8 ? 40 : fields[i]));
		}
	}
	return 0;
}
