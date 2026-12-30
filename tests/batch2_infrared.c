// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <limits.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
struct rc_dev { void *priv; };
struct spi_transfer { int speed_hz, bits_per_word; size_t len; u8 *tx_buf; };
struct mutex { int unused; };
#define mutex_lock(x) ((void)0)
#define mutex_unlock(x) ((void)0)
#define BIT(n) (1U << (n))
#define DIV_ROUND_UP_ULL(a,b) (((a)+(b)-1)/(b))
#define spi_max_transfer_size(x) SIZE_MAX
#define spi_max_message_size(x) SIZE_MAX
#define kzalloc(n,g) calloc(1,n)
#define kfree free
static int voltage, enabled, sent, voted;
#define regulator_get_voltage(x) voltage
#define regulator_enable(x) (enabled++, 0)
#define regulator_disable(x) (enabled--, 0)
static int regulator_set_voltage(void *r, int lo, int hi)
{
	assert((lo == 2960000 && hi == 3104000) || (!lo && hi == INT_MAX));
	voted = !!lo;
	return 0;
}
static int spi_sync_transfer(void *s, struct spi_transfer *t, int n)
{
	assert(enabled && voted && t->speed_hz == 5000000 && t->bits_per_word == 8);
	assert(t->len == 312501 && !t->tx_buf[t->len - 1]);
	sent++;
	return 0;
}
/* DRIVER */
int main(void)
{
	struct dodge_ir ir = {};
	struct rc_dev rc = { &ir };
	unsigned int duration = 500000;
	int values[] = { 2960000, 3008000, 3056000, 3104000, 2959999, 3104001, -EIO };

	assert(!dodge_ir_carrier(&rc, 38000));
	assert(dodge_ir_duty(&rc, 0) && dodge_ir_duty(&rc, 51));
	assert(!dodge_ir_duty(&rc, 50));
	for (int i = 0; i < 7; i++) {
		voltage = values[i];
		assert(dodge_ir_tx(&rc, &duration, 1) == (i < 4 ? 1 : i == 6 ? -EIO : -ERANGE));
		assert(!voted && !enabled);
	}
	duration++;
	assert(dodge_ir_tx(&rc, &duration, 1) == -EMSGSIZE && sent == 4);
	puts("IR: voltage range, 50% duty, 500 ms and vote cleanup passed");
}
