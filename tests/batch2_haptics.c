// SPDX-License-Identifier: GPL-2.0-only
#include "batch2_bus.h"
#include <stddef.h>
#define usleep_range(a,b) ((void)0)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x) = (v))
#define spin_lock_irqsave(l,f) ((f) = 1)
#define spin_unlock_irqrestore(l,f) ((void)(f))
#define dev_err_ratelimited(...) ((void)0)
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define to_delayed_work(w) ((struct delayed_work *)(w))
#define HRTIMER_MODE_REL 0
#define ms_to_ktime(t) (t)
#define msecs_to_jiffies(t) (t)
#define FF_RUMBLE 80
#define min_t(t,a,b) min((t)(a),(t)(b))
#define DIV_ROUND_UP(a,b) (((a)+(b)-1)/(b))
#define input_get_drvdata(d) ((d)->data)
#define mod_delayed_work(q,w,t) ((w)->pending = 1 + (t))
typedef int spinlock_t;
struct work_struct;
enum hrtimer_restart { HRTIMER_NORESTART };
struct hrtimer { int ms; };
#define hrtimer_start(h,d,m) ((h)->ms = (d))
#define hrtimer_cancel(h) ((h)->ms = 0)
struct ff_rumble_effect { unsigned short strong_magnitude, weak_magnitude; };
struct ff_effect {
	int type;
	struct { unsigned int delay, length; } replay;
	union { struct ff_rumble_effect rumble; } u;
};
struct ff_device { struct ff_effect effects[1]; };
struct input_dev { void *data; struct ff_device *ff; };
static unsigned int corrupt, swr_at, fault_at;
static int regmap_update_bits(struct regmap *m, unsigned int a, u8 mask, u8 v)
{
	int ret = regmap_write(m, a, (m->reg[a] & ~mask) | v);
	if (a == corrupt)
		m->reg[a] ^= mask;
	if (a == swr_at)
		m->reg[0xf04e] = 0x20;
	if (a == fault_at)
		m->reg[0xf00c] = 4;
	return ret;
}
static void before_write(unsigned int a, unsigned int v)
{
	assert(a == 0xf046 || a == 0xf048 || a == 0xf049 || a == 0xf04c ||
	       a == 0xf050 || a == 0xf05c || a == 0xf05d || a == 0xf063 ||
	       a == 0xf052 || a == 0xf053 || a == 0xf054 || a == 0xf067 ||
	       a == 0xf06f || a == 0xf070 || a == 0xf071 || a == 0xf072 ||
	       a == 0xf0c7 || a == 0xf130 || a == 0xf131 || a == 0xf14a ||
	       a == 0xf168 || a == 0xf169 || a == 0xf126 || (a >= 0xf170 && a < 0xf178));
	if (a == 0xf048)
		assert(v <= 48);
	if (a == 0xf04c && (v & 128)) {
		assert(v == 0x89 && bus.reg[0xf046] == 128);
		assert(bus.reg[0xf048] == 48 && bus.reg[0xf049] == 1);
		assert(bus.reg[0xf05c] == 6 && bus.reg[0xf05d] == 2);
		assert(bus.reg[0xf050] == 1 && bus.reg[0xf063] == 0xba);
		assert(bus.reg[0xf170] == 255 && bus.reg[0xf171] == 63 &&
		       bus.reg[0xf172] == 31 && bus.reg[0xf177] == 0);
		assert(bus.reg[0xf067] == 10 && !bus.reg[0xf06f] && !bus.reg[0xf072]);
		assert(bus.reg[0xf0c7] == 0xc0 && bus.reg[0xf168] && bus.reg[0xf169]);
		assert(!bus.reg[0xf04e] && !bus.reg[0xf00c]);
	}
}
struct device { void *data; };
struct platform_device { void *data; };
#define dev_get_drvdata(d) ((d)->data)
#define platform_get_drvdata(d) ((d)->data)
#define scoped_guard(kind,l) if (1)
#define mutex_lock(l) ((void)(l))
#define mutex_unlock(l) ((void)(l))
#define cancel_delayed_work_sync(w) ((w)->pending = 0)
#define dev_err(...) ((void)0)
#define udelay(n) assert((n) == 5)
struct nvmem_device { u8 bytes[128]; };
static struct nvmem_device factory;
static int read_count, bad_read, battery_error, soc, temp;
static int nvmem_device_read(struct nvmem_device *m, unsigned int off, size_t n, void *data)
{
	assert(off + n <= sizeof(m->bytes));
	assert(off == 0x7e || off == 0x61 || off == 0x78 || off == 0x63 ||
	       off == 0x6e || off == 0x52 || off == 0x75);
	if (++read_count == bad_read)
		return n - 1;
	memcpy(data, m->bytes + off, n);
	return n;
}
static int regmap_bulk_read(struct regmap *m, unsigned int a, void *data, size_t size)
{
	assert(a == 0xf0c8 && size == 4);
	if (++ops == fail)
		return -EIO;
	memcpy(data, m->reg + a, size);
	return 0;
}
struct power_supply;
enum { POWER_SUPPLY_PROP_CAPACITY = 1, POWER_SUPPLY_PROP_TEMP };
union power_supply_propval { int intval; };
static int power_supply_get_property(struct power_supply *psy, int prop, union power_supply_propval *v)
{
	assert(!bus.reg[0xf046]);
	v->intval = prop == POWER_SUPPLY_PROP_CAPACITY ? soc : temp;
	return battery_error == prop ? -EIO : 0;
}
/* DRIVER */
static struct hap_chip h;
static void reset(void)
{
	h = (struct hap_chip){ .map = &bus, .flash = &bus, .sdam = &factory,
		.low_soc = 5, .cold_soc = 20, .cold = -50, .uv = 2400000, .open = true };
	memset(&bus, 0, sizeof(bus));
	factory = (struct nvmem_device){ .bytes = {
		[0x61]=7, [0x62]=8, [0x63]=9, [0x64]=10, [0x78]=11,
		[0x79]=12, [0x6e]=13, [0x6f]=14, [0x52]=1, [0x53]=42, [0x75]=32 } };
	read_count = bad_read = battery_error = 0;
	soc = 84;
	temp = 243;
	assert(!hap_read_cal(&h) && h.nominal == 8000);
	bus.reg[0xf146] = 128;
	bus.reg[0xf00a] = 4;
	bus.reg[0xf0c9] = 5; /* 1000 mV */
	bus.reg[0xf0cb] = 2; /* 125 mA */
	writes = ops = fail = corrupt = swr_at = fault_at = 0;
}
static void stopped(void)
{
	assert(!(bus.reg[0xf04c] & 128) && !bus.reg[0xf046] && !bus.reg[0xf126]);
}
static void work(void)
{
	hap_work((struct work_struct *)&h.work);
}
int main(void)
{
	struct ff_device ff = {};
	struct input_dev dev = { &h, &ff };
	struct ff_effect *e = ff.effects;
	unsigned int n, i, m, a;
	const unsigned int regs[] = { 0xf046, 0xf067, 0xf06f, 0xf14a, 0xf048, 0xf06f,
		0xf14a, 0xf054, 0xf052, 0xf130, 0xf131, 0xf170, 0xf053, 0xf072,
		0xf072, 0xf071, 0xf070, 0xf071, 0xf070, 0xf168, 0xf169, 0xf0c7, 0xf049, 0xf05c, 0xf05d, 0xf050,
		0xf170, 0xf171, 0xf172, 0xf173, 0xf174, 0xf175, 0xf176, 0xf177,
		0xf063, 0xf126, 0xf046, 0xf04c };

	reset();
	assert(h.rnat == 7 && h.rcal == 8 && h.wind_hi == 9 && h.wind_lo == 10);
	factory.bytes[0x7e] = 128;
	assert(!hap_read_cal(&h) && h.rnat == 11 && h.rcal == 12 &&
	       h.wind_hi == 13 && h.wind_lo == 14 && h.brake0 == 42);
	for (i = 1; i <= 5; i++) {
		read_count = 0;
		bad_read = i;
		assert(hap_read_cal(&h) == -EIO && !writes);
	}
	reset();
	factory.bytes[0x75] = 0;
	assert(hap_read_cal(&h) == -EINVAL);
	for (temp = -51; temp <= -49; temp++)
		for (soc = 0; soc <= 100; soc++)
			assert(!hap_battery_ok(&h) == (soc >= (temp < -50 ? 20 : 5)));
	for (battery_error = 1; battery_error <= 2; battery_error++)
		assert(hap_battery_ok(&h));
	for (i = 0; i < 4; i++) {
		reset();
		bus.reg[(unsigned[]){0xf146,0xf00a,0xf00b,0xee46}[i]] =
			(unsigned[]){0,0,1,128}[i];
		assert(hap_start(&h, 1));
		stopped();
	}
	reset();
	assert(!hap_impedance(&h));
	bus.reg[0xf0cb] = 0;
	assert(hap_impedance(&h) == -ENODATA);
	bus.reg[0xf0cb] = 9;
	assert(hap_impedance(&h) == -ERANGE);
	bus.reg[0xf0cb] = 1;
	bus.reg[0xf0c9] = 10;
	assert(hap_impedance(&h) == -ERANGE);
	assert(hap_validate(0x9d00, 0xf100, 2400000, 7690));
	assert(hap_validate(0xf000, 0xf200, 2400000, 7690));
	assert(hap_validate(0xf000, 0xf100, 2400000, 7692));
	for (i = 0; i < 8000000; i += 50000)
		assert(!hap_validate(0xf000, 0xf100, i, 7690) == (i > 0 && i <= 2400000));
	reset();
	h.uv = 2399999;
	assert(hap_start(&h, 1) && !writes);
	for (i = 1; i <= 128; i *= 2) {
		reset();
		bus.reg[0xf04e] = i;
		assert(hap_start(&h, 1) && !writes);
		reset();
		bus.reg[0xf00c] = i;
		assert(hap_start(&h, 1) && !writes);
	}
	reset();
	bus.reg[0xf04c] = 128;
	assert(hap_start(&h, 1) && !writes);
	reset();
	assert(!hap_start(&h, 255) && writes == ARRAY_SIZE(regs));
	assert(!memcmp(regs, logreg, sizeof(regs)));
	n = ops;
	assert(!hap_stop(&h, true));
	m = ops;
	stopped();
	for (i = 1; i <= m; i++) {
		reset();
		fail = i;
		if (i <= n)
			assert(hap_start(&h, 255));
		else {
			assert(!hap_start(&h, 255));
			assert(hap_stop(&h, true) && h.failed);
		}
		stopped();
	}
	for (i = 0; i < ARRAY_SIZE(regs) - 1; i++) {
		reset();
		corrupt = regs[i];
		assert(hap_start(&h, 50));
		stopped();
	}
	for (a = 0; a < 2; a++) {
		reset();
		if (a)
			swr_at = 0xf126;
		else
			fault_at = 0xf126;
		assert(hap_start(&h, 255));
		stopped();
	}
	reset();
	e->type = FF_RUMBLE;
	assert(hap_upload(&dev, e, NULL));
	e->replay.length = 65535;
	e->u.rumble.strong_magnitude = 65535;
	assert(!hap_upload(&dev, e, NULL));
	assert(!hap_playback(&dev, 0, 1));
	work();
	assert(h.watchdog.ms == 250 && bus.reg[0xf126] == 255);
	work();
	assert(h.busy && bus.reg[0xf046]);
	assert(hap_playback(&dev, 0, 1) == -EBUSY);
	hap_timeout(&h.watchdog);
	work();
	stopped();
	assert(!h.busy && !h.watchdog.ms);
	for (i = 0; i < 8; i++) {
		reset();
		assert(!hap_playback(&dev, 0, 1));
		work();
		if (!i)
			bus.reg[0xf00c] = 4;
		else if (i == 1)
			bus.reg[0xf04e] = 128;
		else if (i == 2)
			fail = ops + 1;
		else if (i == 4)
			bus.reg[0xee46] = 128;
		else if (i == 5)
			bus.reg[0xf0cb] = 0;
		else if (i == 6)
			bus.reg[0xf00c] = 2;
		else if (i == 7)
			fail = ops + 4;
		else
			assert(!hap_playback(&dev, 0, 0));
		work();
		stopped();
	}
	for (i = 0; i < 4; i++) {
		struct device pm = { &h };
		struct platform_device pdev = { &h };

		reset();
		assert(!hap_playback(&dev, 0, 1));
		if (i != 3)
			work();
		if (!i)
			hap_close(&dev);
		else if (i == 1)
			assert(!hap_suspend(&pm));
		else
			hap_shutdown(&pdev);
		assert(!h.busy && !h.watchdog.ms && !h.work.pending);
		assert(hap_playback(&dev, 0, 1) == -EBUSY);
		assert(!hap_resume(&pm) && !hap_open(&dev));
		stopped();
		if (i >= 2)
			assert(hap_playback(&dev, 0, 1) == -EBUSY);
	}
	reset();
	assert(!hap_playback(&dev, 0, 1));
	work();
	fail = ops + 1;
	hap_close(&dev);
	assert(!hap_open(&dev) && hap_playback(&dev, 0, 1) == -EIO);
	stopped();
	reset();
	temp = -51;
	soc = 19;
	assert(!hap_playback(&dev, 0, 1));
	work();
	assert(!writes && !h.busy && !h.watchdog.ms);
	printf("HAP530: exact DIRECT_PLAY, %u I/O faults, readback, SWR and watchdog passed\n", m);
}
