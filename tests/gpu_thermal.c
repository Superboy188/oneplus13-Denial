// SPDX-License-Identifier: GPL-2.0-only
/* Host fixture. Trip thresholds are supplied after thermal core hysteresis. */
#include <assert.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>

#define THERMAL_NO_TARGET ULONG_MAX
#define THERMAL_TEMP_INVALID INT_MIN
#define min(a,b) ((a) < (b) ? (a) : (b))
#define clamp(x,l,h) ((x) < (l) ? (l) : min(x,h))
#define trace_cdev_update(...) ((void)0)
#define trace_thermal_zone_trip(tz,id,kind) ((void)(id), (void)(kind))
#define dev_dbg(...) ((void)0)
#define lockdep_assert_held(...) ((void)0)
#define scoped_guard(...) if (1)
#define thermal_zone_trip_id(tz,t) 0
#define list_empty(head) (!(head)->n)
#define list_for_each_entry(i,head,node) \
	for (unsigned j = 0; j < (head)->n && ((i) = (head)->items[j]); ++j)
#define for_each_trip_desc(tz,t) for ((t) = (tz)->td; (t) < (tz)->td + 3; (t)++)
#define get_tz_trend(tz,trip) ((tz)->trend)

enum thermal_trend { THERMAL_TREND_STABLE, THERMAL_TREND_RAISING, THERMAL_TREND_DROPPING };
enum { THERMAL_TRIP_PASSIVE, THERMAL_TRIP_HOT, THERMAL_TRIP_CRITICAL };
struct thermal_trip { int type, temperature; };
struct instances { unsigned n; struct thermal_instance *items[16]; };
struct thermal_trip_desc { struct thermal_trip trip; int threshold; struct instances thermal_instances; };
struct thermal_zone_device { int temperature; enum thermal_trend trend; struct thermal_trip_desc td[3]; };
struct thermal_cooling_device {
	struct instances thermal_instances;
	struct ops { void (*get_cur_state)(struct thermal_cooling_device *, unsigned long *); } *ops;
	bool updated;
	unsigned long state, max_state;
};
struct thermal_instance {
	struct thermal_cooling_device *cdev;
	const struct thermal_trip *trip;
	unsigned long lower, upper, target;
	bool initialized;
};
static void read_state(struct thermal_cooling_device *c, unsigned long *state) { *state = c->state; }
static void thermal_cdev_set_cur_state(struct thermal_cooling_device *c, unsigned long state)
{
	assert(state <= c->max_state);
	c->state = state;
}
#define thermal_cdev_update __thermal_cdev_update
/* DRIVER */

static void sample(struct thermal_zone_device *z, int temp)
{
	z->trend = temp > z->temperature ? THERMAL_TREND_RAISING :
		temp < z->temperature ? THERMAL_TREND_DROPPING : THERMAL_TREND_STABLE;
	z->temperature = temp;
	for (int i = 0; i < 2; ++i) {
		struct thermal_trip_desc *td = &z->td[i];
		td->threshold = td->trip.temperature - (temp >= td->threshold ? 5000 : 0);
	}
	step_wise_manage(z);
}

int main(int argc, char **argv)
{
	struct ops ops = { read_state };
	struct thermal_cooling_device c = { .ops = &ops, .max_state = argc - 2 };
	struct thermal_instance votes[8][2] = {0};
	struct thermal_zone_device z[8] = {0};

	for (int i = 0; i < 8; i++) {
		for (int j = 0; j < 3; j++) {
			struct thermal_trip_desc *td = &z[i].td[j];
			td->trip.type = j;
			td->threshold = td->trip.temperature = 95000 + j * 10000;
			if (j == 2)
				continue;
			struct thermal_instance *v = &votes[i][j];
			*v = (struct thermal_instance){ &c, &td->trip, 0, c.max_state, THERMAL_NO_TARGET };
			td->thermal_instances.items[td->thermal_instances.n++] = v;
			c.thermal_instances.items[c.thermal_instances.n++] = v;
		}
		sample(&z[i], 94999);
	}
	assert(!c.state);
	sample(z, 95000);
	assert(c.state == 1);
	sample(z, 97000);
	assert(c.state == 2);
	sample(z, 105000);
	assert(c.state == c.max_state && atol(argv[c.state + 1]) == 160000000);
	sample(z, 105000);
	sample(z, 100000);
	assert(c.state == c.max_state);
	sample(z + 7, 107000);
	sample(z, 99999);
	assert(votes[0][1].target == THERMAL_NO_TARGET && c.state == c.max_state);
	sample(z + 7, 89000);
	assert(c.state < c.max_state && c.state > 0);
	sample(z, 89999);
	assert(!c.state);
	for (int i = 0; i < 8; ++i) {
		sample(z + i, 106000);
		assert(c.state == c.max_state);
		sample(z + i, 88000);
		assert(!c.state);
	}
	printf("GPU max_state=%lu, wall=160 MHz, hysteresis and shared votes passed\n", c.max_state);
}
