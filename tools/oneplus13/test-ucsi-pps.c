// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
typedef uint32_t u32;
#define BIT(n) (1U << (n))
#define GENMASK(h, l) ((~0U << (l)) & (~0U >> (31 - (h))))
#define FIELD_GET(mask, value) (((value) & (mask)) >> __builtin_ctz(mask))
#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
/* PD */
enum { TYPEC_SINK, TYPEC_SOURCE };
enum { POWER_SUPPLY_USB_TYPE_C, POWER_SUPPLY_USB_TYPE_PD, POWER_SUPPLY_USB_TYPE_PD_PPS };
enum { UCSI_CONSTAT_PWR_OPMODE_PD, UCSI_CONSTAT_PWR_OPMODE_TYPEC3_0,
       UCSI_CONSTAT_PWR_OPMODE_TYPEC1_5, UCSI_CONSTAT_PWR_OPMODE_BC,
       UCSI_CONSTAT_PWR_OPMODE_DEFAULT };
#define UCSI_TYPEC_VSAFE5V 5000
#define UCSI_TYPEC_1_5_CURRENT 1500
#define UCSI_TYPEC_3_0_CURRENT 3000
#define UCSI_TYPEC_DEFAULT_CURRENT 100
#define UCSI_CONSTAT(c, f) ((c)->f)
struct ucsi_connector {
	int CONNECTED, PWR_DIR, PWR_OPMODE, num_pdos;
	u32 src_pdos[PDO_MAX_OBJECTS], rdo;
};
union power_supply_propval { int intval; };
/* GETTERS */
#define CHECK(name, expected) do { \
	assert(!ucsi_psy_get_##name(&c, &val)); \
	assert(val.intval == (expected)); \
} while (0)
int main(void)
{
	union power_supply_propval val;
	struct ucsi_connector c = {
		.CONNECTED = 1, .PWR_DIR = TYPEC_SINK, .PWR_OPMODE = UCSI_CONSTAT_PWR_OPMODE_PD,
		.num_pdos = 3, .src_pdos = { PDO_FIXED(5000, 3000, 0), PDO_FIXED(9000, 2000, 0),
					     0xc0dc2132U /* PPS 3.3-11 V, 2.5 A */ },
		.rdo = RDO_FIXED(2, 1500, 2000, 0),
	};
	CHECK(online, UCSI_PSY_FIXED_ONLINE);
	CHECK(usb_type, POWER_SUPPLY_USB_TYPE_PD);
	CHECK(voltage_now, 9000000);
	CHECK(current_now, 1500000);
	CHECK(voltage_max, 9000000);
	CHECK(current_max, 3000000);
	c.rdo = RDO_PROG(3, 8120, 2050, 0);
	CHECK(online, UCSI_PSY_PROG_ONLINE);
	CHECK(usb_type, POWER_SUPPLY_USB_TYPE_PD_PPS);
	CHECK(voltage_now, 8120000);
	CHECK(current_now, 2050000);
	CHECK(voltage_min, 3300000);
	CHECK(voltage_max, 11000000);
	CHECK(current_max, 2500000);
	c.src_pdos[2] |= PDO_APDO_TYPE(APDO_TYPE_SPR_AVS);
	CHECK(usb_type, POWER_SUPPLY_USB_TYPE_PD);
	CHECK(voltage_now, 0);
	CHECK(current_now, 0);
	c.num_pdos = 0;
	CHECK(voltage_now, 0);
	CHECK(current_now, 0);
	CHECK(voltage_min, 0);
	c.CONNECTED = 0;
	CHECK(online, UCSI_PSY_OFFLINE);
	CHECK(usb_type, POWER_SUPPLY_USB_TYPE_C);
	return 0;
}
