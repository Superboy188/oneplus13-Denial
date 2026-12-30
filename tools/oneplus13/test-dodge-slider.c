// SPDX-License-Identifier: GPL-2.0-only
/* Host harness. No real device access. */
#include <assert.h>
#include <errno.h>
#include <math.h>
#include <stdint.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef int16_t s16;
#define S16_MIN INT16_MIN
#define S16_MAX INT16_MAX
#define BIT(n) (1U << (n))
#define msleep(t) ((void)(t))
#define int_sqrt(v) ((unsigned int)sqrt(v))

struct i2c_client { int len, fail; u8 data[7], regs[256][4]; };
struct dodge_slider { struct i2c_client *client; int *input; };

static int get_unaligned_be16(const u8 *p)
{
	return p[0] * 256 + p[1];
}

static void put_unaligned_be16(uint16_t v, u8 *p)
{
	p[0] = v >> 8;
	p[1] = v;
}

static int i2c_smbus_read_i2c_block_data(struct i2c_client *c, u8 reg, int n, u8 *p)
{
	assert(n == 7 && reg == 0x17);
	memcpy(p, c->data, n);
	return c->len;
}

static int i2c_smbus_write_i2c_block_data(struct i2c_client *c, u8 reg, int n, u8 *p)
{
	assert(n == (reg == 0x20 ? 2 : 4));
	if (reg == c->fail)
		return -EIO;
	memcpy(c->regs[reg], p, n);
	return 0;
}

static void input_report_abs(int *p, int code, int value)
{
	assert(code == 0x22);
	*p = value;
}

#define input_sync(p) ((void)(p))
/* DRIVER */

int main(void)
{
	struct i2c_client c = { .len = 7 };
	int state = -1;
	struct dodge_slider s = { &c, &state };

	for (int sign = -1; sign <= 1; sign += 2) {
		for (int x = -16000; x <= 16000; x++) {
			c.data[0] = 1;
			put_unaligned_be16(sign * 10000, c.data + 3);
			put_unaligned_be16(sign * x, c.data + 5);
			assert(!dodge_update(&s));
			assert(state == (x > 4000 ? 0 : x < -5000 ? 2 : 1));
			assert(c.regs[0x20][1] == 0x16);
			for (int r = 0x22; r <= 0x25; r++) {
				if (r == 0x24)
					continue;
				assert((s16)get_unaligned_be16(c.regs[r]) ==
				       (s16)get_unaligned_be16(c.regs[r] + 2) + 1);
			}
		}
	}
	state = -1;
	c.len = 6;
	assert(dodge_update(&s) == -EIO);
	c.len = 7;
	c.data[0] = 0;
	assert(dodge_update(&s) == -EAGAIN);
	c.data[0] = 1;
	c.fail = 0x23;
	assert(dodge_update(&s) == -EIO);
	c.fail = 0;
	for (int i = 1; i <= 5; i += 2)
		put_unaligned_be16(INT16_MIN, c.data + i);
	assert(dodge_update(&s) == -ERANGE);
	assert(state == -1);
	return 0;
}
