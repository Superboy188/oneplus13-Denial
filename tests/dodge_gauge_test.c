// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <endian.h>
#include "oneplus13-otg-protocol.h"

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint32_t __le32;
enum power_supply_property {
	POWER_SUPPLY_PROP_CYCLE_COUNT, POWER_SUPPLY_PROP_STATE_OF_HEALTH,
	POWER_SUPPLY_PROP_CHARGE_FULL_DESIGN, POWER_SUPPLY_PROP_POWER_NOW,
	POWER_SUPPLY_PROP_CHARGE_CONTROL_START_THRESHOLD,
	POWER_SUPPLY_PROP_CHARGE_CONTROL_END_THRESHOLD,
	POWER_SUPPLY_PROP_CAPACITY, POWER_SUPPLY_PROP_CHARGE_FULL, POWER_SUPPLY_PROP_CHARGE_COUNTER,
};
union power_supply_propval { int intval; };
struct qcom_battmgr {
	bool op13_gauge, op13_gauge_valid, op13_gauge_pending, op13_gauge_blocked;
	bool service_up, op13_otg_stopping, op13_otg_auto_notifications_ready;
	int lock, op13_otg_lock, op13_gauge_ack, quirks;
	unsigned long op13_gauge_expires;
	u32 op13_cycles, op13_soh, op13_fcc, op13_rm;
	struct qcom_battmgr *client;
};
#define PMIC_GLINK_OWNER_BATTMGR 32778
#define PMIC_GLINK_REQ_RESP 1
#define QCOM_BATTMGR_QUIRK_NO_BATT_POWER_NOW 2
#define QCOM_BATTMGR_QUIRK_NO_CHARGE_CONTROL 4
#define cpu_to_le32 htole32
#define dev_warn(...) ((void)0)
#define READ_ONCE(x) (x)
#define HZ 1000
#define time_before(a,b) ((long)((a)-(b))<0)
#define spin_lock_irqsave(l,f) do { (f)=1; assert(!(*(l))++); } while (0)
#define spin_unlock_irqrestore(l,f) do { assert(f); assert(--(*(l))==0); } while (0)
#define mutex_lock(l) assert(!(*(l))++)
#define mutex_unlock(l) assert(--(*(l))==0)
#define complete(c) assert(!(*(c))++)
#define reinit_completion(c) (*(c)=0)
#define msecs_to_jiffies(ms) (ms)
#define wait_for_completion_timeout(c,t) do { assert((t)==500); } while (0)
static unsigned long jiffies = 1;
static int pmic_glink_send(struct qcom_battmgr *, void *, size_t);
/* DRIVER */

static int sent, generic_ack, mode;
static u8 wire[529];
static u8 *frame = wire + 1; /* deliberately unaligned */

static void respond(struct qcom_battmgr *battmgr, const void *data, size_t len)
{
	unsigned long flags;
	u32 opcode = op13_otg_le32((const u8 *)data + 8);
	/* REPLY */
	generic_ack++;
}

static int pmic_glink_send(struct qcom_battmgr *b, void *data, size_t size)
{
	const u8 request[] = {10,128,0,0, 1,0,0,0, 0,0,1,0, 0,2,0,0};
	assert(b->lock && !b->op13_otg_lock && b->op13_gauge_pending);
	assert(size == sizeof(request) && !memcmp(data, request, size));
	sent++;
	if (mode == 1)
		return 0;
	if (mode == 2)
		return -EIO;
	respond(b, frame, 528);
	respond(b, frame, 528); /* duplicate must not complete twice */
	return 0;
}

static void put(unsigned offset, u32 value)
{
	u32 le = htole32(value);
	memcpy(frame + offset, &le, sizeof(le));
}

#ifdef TEST_NATIVE_EVENTS
static void test_readiness(void)
{
	struct qcom_battmgr b = {0};
	int (*getters[])(struct qcom_battmgr *) = {bat_get, usb_get, wls_get};

	for (unsigned i = 0; i < sizeof(getters) / sizeof(getters[0]); i++) {
		b.op13_gauge = false;
		b.service_up = false;
		assert(getters[i](&b) == -EAGAIN);
		b.op13_gauge = true;
		assert(getters[i](&b) == -ENODATA);
		assert(bat_set(&b) == -EAGAIN);
		b.service_up = true;
		assert(getters[i](&b) == 0);
		assert(bat_set(&b) == 0);
	}
}

#endif

int main(void)
{
#ifdef TEST_NATIVE_EVENTS
	test_readiness();
#endif
	struct qcom_battmgr b = {.op13_gauge=true, .service_up=true, .client=&b};
	union power_supply_propval v = {.intval=-1};
	u32 cc = 888, soh = 77;
	put(0, 32778); put(4, 1); put(8, 0x10000);
	put(28, 1834); put(36, 2191); put(40, 391); put(44, 92); put(524, 512);
	assert(OP13_GAUGE_READ == 0x10000 && OP13_GAUGE_BYTES == 512);
	for (unsigned i = 0; i < 528; i++)
		assert(!op13_gauge_decode(frame, i, &cc, &soh));
	assert(!op13_gauge_decode(frame, 529, &cc, &soh));
	const u32 invalid[][2] = {{0,32779},{4,2},{8,0x10006},{524,0},{524,32},
		{524,37},{524,516},{40,65535},{40,UINT32_MAX},{44,0},{44,101}};
	for (unsigned i = 0; i < sizeof(invalid)/sizeof(invalid[0]); i++) {
		unsigned off = invalid[i][0], old = op13_otg_le32(frame+off);
		put(off, invalid[i][1]);
		assert(!op13_gauge_decode(frame, 528, &cc, &soh));
		put(off, old);
	}
	assert(cc==888 && soh==77);
#ifdef TEST_NATIVE_EVENTS
	struct qcom_battmgr legacy = { .quirks = QCOM_BATTMGR_QUIRK_NO_BATT_POWER_NOW };
	apply_gauge_quirks(&legacy);
	assert(legacy.quirks == QCOM_BATTMGR_QUIRK_NO_BATT_POWER_NOW);
	assert(!qcom_battmgr_bat_prop_hidden(&legacy, POWER_SUPPLY_PROP_CHARGE_CONTROL_START_THRESHOLD));
	legacy.op13_gauge = true;
	apply_gauge_quirks(&legacy);
	assert(legacy.quirks == (QCOM_BATTMGR_QUIRK_NO_BATT_POWER_NOW |
				 QCOM_BATTMGR_QUIRK_NO_CHARGE_CONTROL));
	assert(qcom_battmgr_bat_prop_hidden(&legacy, POWER_SUPPLY_PROP_CHARGE_CONTROL_START_THRESHOLD));
	assert(qcom_battmgr_bat_prop_hidden(&legacy, POWER_SUPPLY_PROP_CHARGE_CONTROL_END_THRESHOLD));
	assert(!qcom_battmgr_bat_prop_hidden(&legacy, POWER_SUPPLY_PROP_CAPACITY));
#endif
	assert(qcom_battmgr_bat_prop_hidden(&b,POWER_SUPPLY_PROP_CHARGE_FULL_DESIGN));
	assert(!qcom_battmgr_bat_prop_hidden(&b,POWER_SUPPLY_PROP_CAPACITY));
	b.op13_gauge=false;
	assert(!qcom_battmgr_bat_prop_hidden(&b,POWER_SUPPLY_PROP_CHARGE_FULL_DESIGN));
	respond(&b, frame, 528);
	assert(generic_ack==1);
	b.op13_gauge=true;
	assert(op13_gauge_get(&b,POWER_SUPPLY_PROP_CYCLE_COUNT,&v)==-ENODATA && !sent);
	b.op13_otg_auto_notifications_ready=true;
	assert(!op13_gauge_get(&b,POWER_SUPPLY_PROP_CYCLE_COUNT,&v) && v.intval==391);
	assert(!op13_gauge_get(&b,POWER_SUPPLY_PROP_STATE_OF_HEALTH,&v) && v.intval==92 && sent==1);
#ifdef TEST_NATIVE_EVENTS
	assert(!op13_gauge_get(&b,POWER_SUPPLY_PROP_CHARGE_FULL,&v) && v.intval==4382000);
	assert(!op13_gauge_get(&b,POWER_SUPPLY_PROP_CHARGE_COUNTER,&v) && v.intval==3668000);
	b.op13_rm=0;
	assert(!op13_gauge_get(&b,POWER_SUPPLY_PROP_CHARGE_COUNTER,&v) && !v.intval);
	b.op13_rm=2192;
	assert(op13_gauge_get(&b,POWER_SUPPLY_PROP_CHARGE_FULL,&v)==-ENODATA);
	b.op13_fcc=UINT32_MAX;
	assert(op13_gauge_get(&b,POWER_SUPPLY_PROP_CHARGE_COUNTER,&v)==-ENODATA);
	assert(sent==1);
	jiffies+=HZ;
#else
	jiffies+=3600*HZ;
#endif
	put(44,0);
	assert(op13_gauge_get(&b,POWER_SUPPLY_PROP_STATE_OF_HEALTH,&v)==-ENODATA && sent==2);
	put(44,100); put(40,0);
	assert(op13_gauge_get(&b,POWER_SUPPLY_PROP_CYCLE_COUNT,&v)==-ENODATA && sent==2);
	jiffies+=60*HZ;
	assert(!op13_gauge_get(&b,POWER_SUPPLY_PROP_CYCLE_COUNT,&v) && v.intval==0 && sent==3);
	for (mode=1;mode<=2;mode++) {
		b.op13_gauge_blocked=false;
		jiffies+=3600*HZ;
		assert(op13_gauge_get(&b,POWER_SUPPLY_PROP_CYCLE_COUNT,&v)==-ENODATA);
		respond(&b,frame,528);
		assert(op13_gauge_get(&b,POWER_SUPPLY_PROP_CYCLE_COUNT,&v)==-ENODATA);
		assert(b.op13_gauge_blocked && !b.op13_gauge_pending && !b.op13_gauge_valid);
		assert(sent==3+mode && !b.lock && !b.op13_otg_lock && generic_ack==1);
	}
	puts("Dodge gauge: read-only request, decode, cache, legacy and timeout controls passed");
}
