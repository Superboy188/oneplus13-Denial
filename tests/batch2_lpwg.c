// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
#include "linux/input-event-codes.h"
#include "../devices/oneplus13/kernel/synaptics-dodge/s3910-report.h"

typedef unsigned char u8;
typedef int irqreturn_t;
#define BIT(n) (1U << (n))
#define IRQ_HANDLED 1
#define IRQCHIP_STATE_PENDING 1
#define READ_ONCE(v) (v)
#define guard(x) (void)
#define mutex_lock(x) ((void)(x))
#define mutex_unlock(x) ((void)(x))
#define dev_get_drvdata(d) ((d)->data)
#define device_may_wakeup(d) ((d)->wake)
#define schedule_work(w) ((void)(w))
#define pm_wakeup_event(d,n) ((void)(d))
#define input_sync(i) ((void)(i))
enum { TOUCH_REPORT_GESTURE_ID = 16, TOUCH_REPORT_END = 0, GESTURE_ID_DOUBLE_TAP = 1,
       DC_GESTURE_TYPE_ENABLE = 254, DC_ENABLE_WAKEUP_GESTURE_MODE = 9,
       CMD_SET_DYNAMIC_CONFIG = 1 };
struct device { bool wake; void *data; };
#define SPI_CONTROLLER_SUSPENDED BIT(6)
struct spi_controller { unsigned int flags; };
struct spi_device { struct spi_controller *controller; int irq; struct device dev; };
struct dodge_touch {
	struct spi_device *spi;
	bool enabled, ready, suspended, wake_armed, lpwg, powered, deferred, irq_enabled;
	int input, state_lock, io_lock, start_work;
	struct { u8 *buf; int data_length; } event;
};
static int depth, armed, keys, frames, off, cmds, fail, bus_down, pending;
static void disable_irq(int irq) { assert(irq == 162); depth++; }
static void disable_irq_nosync(int irq) { disable_irq(irq); }
static void enable_irq(int irq) { assert(depth > 0); depth--; }
static int enable_irq_wake(int irq)
{
	if (fail == 4)
		return -EIO;
	assert(!armed);
	armed++;
	return 0;
}
static int disable_irq_wake(int irq) { assert(armed); armed--; return 0; }
static void irq_get_irqchip_state(int irq, int which, bool *state) { *state = pending; }
static int dodge_report_config(struct dodge_touch *t, const u8 *d, size_t len)
{
	assert(!bus_down && depth);
	if (!t->lpwg)
		assert(len == 3 && d[0] == 16 && d[1] == 8 && !d[2]);
	else
		assert(d == s3910_descriptor);
	return ++cmds == fail ? -EIO : 0;
}
static int dodge_command(struct dodge_touch *t, int cmd, u8 *p, int len)
{
	assert(!bus_down && depth && cmd == CMD_SET_DYNAMIC_CONFIG && len == 3);
	assert(!p[2] && p[1] == !t->lpwg);
	assert(p[0] == (cmds == 1 || cmds == 4 ? 254 : 9));
	return ++cmds == fail ? -EIO : 0;
}
static int dodge_start(struct dodge_touch *t)
{
	assert(!bus_down);
	t->powered = t->ready = true;
	return 0;
}
static void dodge_release_touches(struct dodge_touch *t) {}
static void dodge_power_off(struct dodge_touch *t)
{
	off++;
	t->powered = t->ready = t->lpwg = false;
}
static void input_report_key(int input, int code, int value)
{
	assert(code == KEY_WAKEUP && value == !(keys & 1));
	keys++;
}
static void dodge_gesture_event(struct dodge_touch *t);
static void dodge_read_event(struct dodge_touch *t)
{
	assert(!bus_down && !t->suspended);
	frames++;
	dodge_gesture_event(t);
}
/* DRIVER */
int main(void)
{
	struct spi_controller ctlr = {};
	struct spi_device spi = { .irq = 162, .controller = &ctlr };
	struct device *dev = &spi.dev;
	struct dodge_touch t;
	u8 id = 1;
	int i;

	dev->data = &t;
	for (i = 0; i <= 8; i++) {
		t = (struct dodge_touch){ .spi = &spi, .ready = true, .powered = true,
			.enabled = true, .irq_enabled = true, .event = { &id, 1 } };
		dev->wake = i != 0;
		pending = i == 7;
		fail = i <= 4 ? i : 0;
		depth = keys = cmds = off = frames = armed = 0;
		if (i && i <= 4) {
			assert(dodge_suspend(dev) == -EIO);
			assert(!armed && !t.powered && !t.suspended && depth == 1);
			continue;
		}
		if (i == 6) {
			dodge_mask(&t);
			assert(!dodge_set_state(&t, false, true));
			dodge_unmask(&t);
			t.enabled = false;
		}
		assert(!dodge_suspend(dev));
		if (!i) {
			assert(!t.powered && !armed && off == 1 && !cmds && depth == 1);
			assert(!dodge_resume(dev) && !frames);
			continue;
		}
		assert(t.lpwg && t.powered && armed && !off && cmds == 3);
		bus_down = 1;
		if (!pending) {
			dodge_irq(162, &t);
			dodge_irq(162, &t);
			assert(depth == 1 && t.deferred && !frames);
		}
		if (i == 8) {
			ctlr.flags = SPI_CONTROLLER_SUSPENDED;
			assert(dodge_resume(dev) == -EHOSTDOWN && !frames && depth == 1);
			assert(t.suspended && !armed);
			break;
		}
		bus_down = 0;
		assert(!dodge_resume(dev));
		assert(!armed && !depth && !t.deferred && frames == 1 && keys == 2);
		id = 2;
		dodge_irq(162, &t);
		id = 1;
		t.event.data_length = 2;
		dodge_irq(162, &t);
		assert(keys == 2);
		dodge_mask(&t);
		assert(!dodge_set_state(&t, true, false));
		assert(!t.lpwg && cmds == 6 && !off);
	}
	puts("S3910: opt-in LPWG, KEY_WAKEUP, panel ordering, IRQ deferral and rollback passed");
}
