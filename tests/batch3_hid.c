// SPDX-License-Identifier: GPL-2.0-only
#include <stdio.h>
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
typedef uint8_t u8;
enum power_supply_property {
	POWER_SUPPLY_PROP_ONLINE, POWER_SUPPLY_PROP_PRESENT, POWER_SUPPLY_PROP_CAPACITY,
	POWER_SUPPLY_PROP_MODEL_NAME, POWER_SUPPLY_PROP_STATUS, POWER_SUPPLY_PROP_SCOPE
};
enum { POWER_SUPPLY_STATUS_UNKNOWN, POWER_SUPPLY_SCOPE_DEVICE };
enum { HID_BATTERY_UNKNOWN, HID_BATTERY_REPORTED, HID_BATTERY_QUERIED };
enum { HID_REQ_GET_REPORT = 1 };
union power_supply_propval { int intval; const char *strval; };
struct hid_device { const char *name; };
struct hid_battery {
	struct hid_device *dev;
	int status, capacity, charge_status, report_offset, report_id, report_type;
	bool avoid_query, present;
};
struct power_supply { struct hid_battery *bat; };
#define power_supply_get_drvdata(p) ((p)->bat)
#define __free(x)
#define max(a,b) ((a)>(b)?(a):(b))
static u8 data[16];
#define kmalloc(n,f) ((n)<=sizeof(data)?data:NULL)
#define hidinput_scale_battery_capacity(b,v) (v)
static int calls, response;
static int hid_hw_raw_request(struct hid_device *dev, int id, u8 *buf, int len,
			      int type, int request)
{
	assert(request==HID_REQ_GET_REPORT && type==3 && id==7 && len==4);
	calls++;
	buf[2]=81;
	return response;
}
/* DRIVER */
int main(void)
{
	struct hid_battery bat = { .report_offset=8, .report_type=3, .report_id=7 };
	struct power_supply ps = { &bat };
	union power_supply_propval v;
#define GET(p) hidinput_get_battery_property(&ps, POWER_SUPPLY_PROP_##p, &v)
	assert(!GET(ONLINE) && !calls);
	response=-EIO;
	assert(GET(CAPACITY)==-ENODATA && calls==1);
	response=2;
	assert(GET(STATUS)==-ENODATA && calls==2);
	response=3;
	assert(!GET(STATUS) && bat.capacity==81 && calls==3);
	assert(!GET(CAPACITY) && v.intval==81 && calls==4);
	bat.status=HID_BATTERY_REPORTED;
	assert(!GET(CAPACITY) && !GET(STATUS) && calls==4);
	bat.status=HID_BATTERY_UNKNOWN;
	bat.avoid_query=true;
	assert(!GET(CAPACITY) && !GET(STATUS) && calls==4);
	puts("HID battery GET_REPORT, short reply, reported and avoid-query paths passed");
}
