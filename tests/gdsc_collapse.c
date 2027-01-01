// SPDX-License-Identifier: GPL-2.0-only
/* Host callbacks for tools/oneplus13/check-gdsc-collapse.py */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint32_t u32;
enum gdsc_status { GDSC_OFF, GDSC_ON };
#define VOTABLE 1
#define SW_COLLAPSE_MASK 1
#define TIMEOUT_US 500
#define WARN(...) ((void)0)
struct gdsc {
	int *rsupply, *icc_path;
	u32 collapse_mask, collapse_ctrl, gdscr, flags;
	bool gds_hw_ctrl;
};
static int enable_err, icc_err, collapse_err, poll_err, drop_err, supply_err;
static int supply, vote, cases;
static char events[24];

static void mark(char event)
{
	size_t n = strlen(events);
	assert(n + 1 < sizeof(events));
	events[n] = event;
}

static int regulator_enable(int *p)
{
	mark('R');
	if (!enable_err) (*p)++;
	return enable_err;
}

static int regulator_disable(int *p)
{
	mark('r');
	assert(*p == 1);
	if (!supply_err) (*p)--;
	return supply_err;
}

static int icc_set_bw(int *p, int avg, int peak)
{
	if (!p) return 0;
	mark(avg ? 'I' : 'i');
	assert(avg == peak && avg == !*p);
	int rc = avg ? icc_err : drop_err;
	if (!rc) *p = avg;
	return rc;
}

static int update(u32 reg, u32 mask, u32 value)
{
	assert((reg == 4 && mask == SW_COLLAPSE_MASK) || (reg == 8 && mask == 16));
	assert(!value || value == mask);
	mark(value ? '-' : '+');
	return collapse_err;
}
#define regmap_update_bits(map, reg, mask, value) update(reg, mask, value)
#define udelay(us) mark((us) == TIMEOUT_US ? 'V' : 'D')
#define gdsc_poll_status(sc, status) (mark('P'), poll_err)

/* FUNCTIONS */

static void test(struct gdsc *sc, enum gdsc_status target, bool wait, int rc,
		 const char *order, int end_supply, int end_vote)
{
	memset(events, 0, sizeof(events));
	supply = !target && sc->rsupply;
	vote = !target && sc->icc_path;
	assert(gdsc_toggle_logic(sc, target, wait) == rc);
	assert(!strcmp(events, order));
	assert(supply == end_supply && vote == end_vote);
	cases++;
}

int main(void)
{
	struct gdsc sc = { .gdscr = 4, .gds_hw_ctrl = true };

	/* A matching status from another master must not hide a regmap error. */
	collapse_err = -EIO;
	for (int votable = 0; votable < 2; votable++) {
		sc.flags = votable ? VOTABLE : 0;
		sc.collapse_mask = votable ? 16 : 0;
		sc.collapse_ctrl = 8;
		for (int r = 0; r < 2; r++) for (int i = 0; i < 2; i++) {
			sc.rsupply = r ? &supply : NULL;
			sc.icc_path = i ? &vote : NULL;
			test(&sc, GDSC_ON, false, -EIO, r ? (i ? "RI+ir" : "R+r") :
			     (i ? "I+i" : "+"), 0, 0);
			test(&sc, GDSC_OFF, false, -EIO, "-", r, i);
			test(&sc, GDSC_OFF, true, -EIO, "-", r, i);
		}
	}
	/* Rollback itself can fail. Both cleanups must be attempted. */
	drop_err = supply_err = -EBUSY;
	test(&sc, GDSC_ON, false, -EIO, "RI+ir", 1, 1);
	drop_err = supply_err = collapse_err = 0;
	enable_err = -ENODEV;
	test(&sc, GDSC_ON, false, -ENODEV, "R", 0, 0);
	enable_err = 0;
	icc_err = -EAGAIN;
	test(&sc, GDSC_ON, false, -EAGAIN, "RIr", 0, 0);
	icc_err = 0;
	test(&sc, GDSC_ON, false, 0, "RI+DP", 1, 1);
	test(&sc, GDSC_OFF, true, 0, "-DPir", 0, 0);
	/* The SM8750 votable clocks have neither an ICC path nor a supply. */
	sc.rsupply = sc.icc_path = NULL;
	test(&sc, GDSC_OFF, false, 0, "-V", 0, 0);
	sc.flags = 0;
	sc.rsupply = &supply;
	sc.icc_path = &vote;
	poll_err = -ETIMEDOUT;
	test(&sc, GDSC_OFF, false, -ETIMEDOUT, "-DP", 1, 1);
	test(&sc, GDSC_ON, false, -ETIMEDOUT, "RI+DP", 1, 1);
	poll_err = 0;
	sc.gds_hw_ctrl = false;
	drop_err = -EAGAIN;
	test(&sc, GDSC_OFF, true, -EAGAIN, "-Pi", 1, 1);
	drop_err = 0;
	supply_err = -EBUSY;
	test(&sc, GDSC_OFF, true, -EBUSY, "-Pir", 1, 0);
	supply_err = 0;
	collapse_err = -EACCES;
	poll_err = -ETIMEDOUT;
	test(&sc, GDSC_ON, true, -EACCES, "RI+ir", 0, 0);
	test(&sc, GDSC_OFF, true, -EACCES, "-", 1, 1);
	printf("GDSC: %d collapse, rollback and poll cases passed\n", cases);
}
