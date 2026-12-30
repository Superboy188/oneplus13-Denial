// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
#define BIT(n) (1U << (n))
#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
#define max(a,b) ((a) > (b) ? (a) : (b))
#define min(a,b) ((a) < (b) ? (a) : (b))
struct regmap { u8 reg[65536]; };
struct mutex { int unused; };
struct delayed_work { int pending; };
static struct regmap bus;
static unsigned int ops, fail, writes, logreg[256], logval[256];
static void before_write(unsigned int addr, unsigned int val);
static int regmap_write(struct regmap *map, unsigned int addr, unsigned int val)
{
	assert(writes < 256 && val <= 255);
	before_write(addr, val);
	logreg[writes] = addr;
	logval[writes++] = val;
	/* Include the worst case where the write reached the device. */
	map->reg[addr] = val;
	return ++ops == fail ? -EIO : 0;
}
static int regmap_read(struct regmap *map, unsigned int addr, unsigned int *val)
{
	if (++ops == fail)
		return -EIO;
	*val = map->reg[addr];
	return 0;
}
