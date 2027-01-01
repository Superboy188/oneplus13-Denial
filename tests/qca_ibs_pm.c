// SPDX-License-Identifier: GPL-2.0-only
/* Model only the kernel services called by the real QCA PM callbacks. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>

typedef unsigned char u8;
enum { QCA_SUSPENDING, QCA_BT_OFF, QCA_ROM_FW, QCA_IBS_DISABLED, QCA_SSR_TRIGGERED };
enum { HCI_IBS_TX_ASLEEP, HCI_IBS_TX_AWAKE, HCI_IBS_TX_WAKING };
enum { HCI_IBS_RX_ASLEEP, HCI_IBS_SLEEP_IND, HCI_IBS_TX_VOTE_CLOCK_OFF };
enum { IBS_DISABLE_SSR_TIMEOUT = 10, FW_DOWNLOAD_TIMEOUT = 20, CMD_TRANS_TIMEOUT = 30 };
struct qca_data {
	unsigned long flags;
	int tx_ibs_state, rx_ibs_state, ibs_sent_slps, tx_idle_timer, tx_idle_delay;
};
struct hci_uart { struct qca_data *priv; };
struct qca_serdev { struct hci_uart serdev_hu; };
struct serdev_device { struct qca_serdev drv; };
struct device { struct serdev_device ser; };
static struct qca_data q;
static struct device dev = { .ser.drv.serdev_hu.priv = &q };
static int written, wait_result, locked, cancelled, writes, votes, drains, waits, cases;
static int fw_timeout, fw_done;
#define __maybe_unused
#define to_serdev_device(d) (&(d)->ser)
#define serdev_device_get_drvdata(s) (&(s)->drv)
#define BIT(b) (1UL << (b))
#define test_bit(b, v) (!!(*(v) & BIT(b)))
#define set_bit(b, v) (*(v) |= BIT(b))
#define clear_bit(b, v) (*(v) &= ~BIT(b))
#define spin_lock_irqsave(l, f) do { assert(!locked); locked = 1; (f) = 123; } while (0)
#define spin_lock_irqsave_nested(l, f, n) spin_lock_irqsave(l, f)
#define spin_unlock_irqrestore(l, f) do { assert(locked && (f) == 123); locked = 0; } while (0)
#define wait_on_bit_timeout(p, b, mode, t) do { fw_timeout = (t); if (fw_done) clear_bit(b, p); } while (0)
#define cancel_work_sync(w) do { assert(!locked); cancelled++; } while (0)
#define timer_delete(t) (*(t) = 0)
#define mod_timer(t, expiry) (*(t) = (expiry))
#define msecs_to_jiffies(t) (t)
#define jiffies 100
#define bt_dev_err(...) ((void)0)
#define BT_ERR(...) ((void)0)
#define serdev_device_write_flush(s) assert(locked && !q.tx_idle_timer)
#define serdev_device_write_buf(s, data, n) (assert(locked && (n) == 1 && *(data) == HCI_IBS_SLEEP_IND), ++writes, written)
#define serdev_device_wait_until_sent(s, t) do { assert(!locked && !votes && (t) == CMD_TRANS_TIMEOUT); drains++; } while (0)
#define serial_clock_vote(v, hu) do { assert(locked && drains && (v) == HCI_IBS_TX_VOTE_CLOCK_OFF); votes++; } while (0)
#define READ_ONCE(x) (x)
#define wait_event_interruptible_timeout(w, condition, t) (assert(!locked), ++waits, (condition) ? 1 : wait_result)

/* FUNCTIONS */

static void run(int state, unsigned long flags, int bytes, int rx, int expected)
{
	q = (struct qca_data){ .flags = flags, .tx_ibs_state = state, .rx_ibs_state = rx <= 0,
			       .tx_idle_timer = 7, .tx_idle_delay = 9 };
	cancelled = writes = votes = drains = waits = fw_timeout = 0;
	written = bytes;
	wait_result = rx;
	assert(qca_suspend(&dev) == expected && !locked);
	assert(test_bit(QCA_SUSPENDING, &q.flags) == !expected);
	assert(votes == drains && votes == q.ibs_sent_slps);
	if (!expected)
		assert(!qca_resume(&dev) && !test_bit(QCA_SUSPENDING, &q.flags));
	cases++;
}

int main(void)
{
	for (int i = 0; i < 3; i++) {
		run(i, BIT(QCA_BT_OFF), 0, 0, 0);
		assert(!writes && !cancelled && !waits);
		run(i, BIT(QCA_ROM_FW), 0, 0, 0);
		assert(!writes && !cancelled && !waits);
	}
	run(HCI_IBS_TX_WAKING, 0, 1, 1, -EBUSY);
	assert(!cancelled && !writes && !waits && q.tx_idle_timer == 7);
	run(HCI_IBS_TX_ASLEEP, 0, 0, 1, 0);
	assert(!writes && !votes && waits == 1);
	run(HCI_IBS_TX_AWAKE, 0, 1, 1, 0);
	assert(writes == 1 && votes == 1 && !q.tx_idle_timer && q.tx_ibs_state == HCI_IBS_TX_ASLEEP);
	int errors[] = { 0, -EAGAIN, -EPIPE };
	for (int i = 0; i < 3; i++) {
		run(HCI_IBS_TX_AWAKE, 0, errors[i], 1, errors[i] ?: -EIO);
		assert(writes == 1 && !votes && !waits && q.tx_ibs_state == HCI_IBS_TX_AWAKE);
		assert(q.tx_idle_timer == 109);
	}
	for (int i = 0; i < 2; i++) {
		run(i, 0, 1, 0, -ETIMEDOUT);
		assert(waits && votes == i);
		run(i, 0, 1, -EINTR, -EINTR);
		assert(waits && votes == i);
	}
	run(99, 0, 1, 1, -EINVAL);
	run(0, BIT(QCA_IBS_DISABLED), 1, 1, -ETIMEDOUT);
	assert(fw_timeout == FW_DOWNLOAD_TIMEOUT && !cancelled);
	run(0, BIT(QCA_IBS_DISABLED) | BIT(QCA_BT_OFF) | BIT(QCA_SSR_TRIGGERED), 1, 1, -ETIMEDOUT);
	assert(fw_timeout == IBS_DISABLE_SSR_TIMEOUT && !cancelled);
	fw_done = 1;
	run(0, BIT(QCA_IBS_DISABLED), 1, 1, 0);
	assert(cancelled == 2 && waits);
	printf("QCA IBS suspend/resume: %d cases passed\n", cases);
}
