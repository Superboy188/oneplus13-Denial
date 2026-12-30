// SPDX-License-Identifier: GPL-2.0-only
/* Host harness for check-wcn7860-peri.py. No phone access. */
#include <assert.h>
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16, __le16;
struct hci_dev { int errors, complete, hci, ibs; };
static int fail_alloc;
struct sk_buff {
	unsigned int len, expected, capacity;
	u8 type, data[];
};

#define __packed __attribute__((packed))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(*(a)))
#define offsetofend(t, m) (offsetof(t, m) + sizeof(((t *)0)->m))
#define le16_to_cpu(v) le16toh(v)
#define min_t(t, x, y) ((t)(x) < (t)(y) ? (t)(x) : (t)(y))
#define get_unaligned_le16(p) ((p)[0] | ((p)[1] << 8))
#define ERR_PTR(v) ((struct sk_buff *)(intptr_t)(v))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define hci_skb_pkt_type(s) ((s)->type)
#define hci_skb_expect(s) ((s)->expected)
#define skb_tailroom(s) ((s)->capacity - (s)->len)
#define bt_dev_err(h, ...) ((h)->errors++)
#define bt_dev_info(h, ...) ((h)->complete++)
#define kfree_skb free
#define GFP_ATOMIC 0

static struct sk_buff *bt_skb_alloc(unsigned int size, int flags)
{
	if (fail_alloc)
		return NULL;
	struct sk_buff *skb = calloc(1, sizeof(*skb) + size);
	assert(skb);
	skb->capacity = size;
	return skb;
}

static void skb_put_data(struct sk_buff *skb, const void *data, int len)
{
	assert(len <= skb_tailroom(skb));
	memcpy(skb->data + skb->len, data, len);
	skb->len += len;
}

static int qca_recv_event(struct hci_dev *hdev, struct sk_buff *skb)
{
	assert(skb->len == 3 && !memcmp(skb->data, "\xff\x01\x42", 3));
	hdev->hci++;
	free(skb);
	return 0;
}

static int qca_ibs_wake_ack(struct hci_dev *hdev, struct sk_buff *skb)
{
	assert(skb->type == 0xfc);
	hdev->ibs++;
	free(skb);
	return 0;
}

#define hci_recv_frame qca_recv_event
#define qca_recv_acl_data qca_recv_event
#define qca_ibs_sleep_ind qca_ibs_wake_ack
#define qca_ibs_wake_ind qca_ibs_wake_ack

/* KERNEL */

/* Exercise the driver's actual setup path against a short-writing UART. */
struct qca_data { struct sk_buff *txq; };
struct hci_uart {
	struct qca_data *priv;
	enum qca_btsoc_type chip;
	struct hci_uart *serdev;
	struct sk_buff *tx_skb;
	unsigned long tx_state;
	int write_work;
};
static struct qca_data q;
static struct hci_uart uart;
static unsigned long jiffies;
static int wakes, drains, delays, limit, bytes;
static u8 wire[13];
#define hci_get_drvdata(h) (&uart)
#define qca_soc_type(hu) ((hu)->chip)
#define GFP_KERNEL 1
#define CMD_TRANS_TIMEOUT 100
#define READ_ONCE(x) (x)
#define time_after_eq(a, b) ((a) >= (b))
#define test_bit(n, p) (*(p) != 0)
#define skb_queue_empty(p) (!*(p))
#define msleep(ms) assert(0)

static void skb_queue_tail(struct sk_buff **queue, struct sk_buff *skb)
{
	assert(!*queue && skb->type == HCI_COMMAND_PKT && skb->len == skb->capacity);
	*queue = skb;
}

static void flush_work(int *work)
{
	struct sk_buff *skb = uart.tx_skb ? uart.tx_skb : q.txq;
	int n;

	assert(work == &uart.write_work && skb && wakes == 1);
	q.txq = NULL;
	n = skb->len < limit ? skb->len : limit;
	assert(bytes + n <= sizeof(wire));
	memcpy(wire + bytes, skb->data, n);
	bytes += n;
	skb->len -= n;
	memmove(skb->data, skb->data + n, skb->len);
	uart.tx_skb = skb->len ? skb : NULL;
	if (!skb->len)
		free(skb);
}

static void hci_uart_tx_wakeup(struct hci_uart *hu)
{
	assert(hu == &uart && q.txq && !wakes++);
	if (uart.chip != QCA_WCN7860)
		flush_work(&hu->write_work);
}

static void serdev_device_wait_until_sent(struct hci_uart *port, int timeout)
{
	assert(port == &uart && timeout == CMD_TRANS_TIMEOUT && !drains++);
	assert(wakes && !q.txq && !uart.tx_skb && !delays);
}

static void usleep_range(int lo, int hi)
{
	if (lo == 100) {
		assert(hi == 200 && uart.tx_skb && !drains && ++jiffies <= CMD_TRANS_TIMEOUT);
		return;
	}
	assert(lo == 1000 && hi == 10000 && !delays++ && drains == !!uart.serdev);
}

/* BAUDRATE */

static void test_tx(void)
{
	struct hci_dev h = {};
	const u8 frame[] = { 0xfd, 0x31, 0, 0xf1, 0xff, 2, 2, 14, 1, 0x48, 0xfc, 1, 14 };
	uart.priv = &q;
	uart.chip = QCA_WCN7860;
	assert(qca_set_baudrate(&h, 14) == -ENODEV);
	uart.serdev = &uart;
	assert(qca_set_baudrate(&h, 0xff) == -EINVAL);
	fail_alloc = 1;
	assert(qca_set_baudrate(&h, 14) == -ENOMEM);
	fail_alloc = 0;
	assert(h.errors == 1 && !q.txq && !wakes && !delays && !drains);
	for (limit = 0; limit <= sizeof(frame); limit++) {
		jiffies = bytes = wakes = drains = delays = 0;
		if (!limit) {
			assert(qca_set_baudrate(&h, 14) == -ETIMEDOUT);
			assert(jiffies == CMD_TRANS_TIMEOUT && !bytes && !drains && !delays);
			free(uart.tx_skb);
			uart.tx_skb = NULL;
			continue;
		}
		assert(!qca_set_baudrate(&h, 14));
		assert(bytes == sizeof(frame) && !memcmp(wire, frame, sizeof(frame)));
		assert(wakes == 1 && drains == 1 && delays == 1 && jiffies == 12 / limit);
	}
	uart.chip = QCA_WCN7850;
	for (int i = 0; i < 2; i++) {
		uart.serdev = i ? &uart : NULL;
		jiffies = bytes = wakes = drains = delays = 0;
		assert(!qca_set_baudrate(&h, 14));
		assert(bytes == 5 && !memcmp(wire, frame + 8, 5));
		assert(wakes == 1 && drains == i && delays == 1 && !jiffies);
	}
	puts("WCN7860 setup bytes, short writes, stall, allocation and legacy path passed");
}

static struct sk_buff *feed(struct hci_dev *h, struct sk_buff *skb,
			    const u8 *buf, int len, enum qca_btsoc_type chip)
{
	return h4_recv_skb(h, NULL, NULL, skb, buf, len,
			   qca_recv_pkts, qca_recv_pkts_count(chip));
}

int main(void)
{
	const u8 stream[] = {
		0xfc, /* IBS wake ack */
		0x34, 0, 0xff, 6, 0xf0, 0, 0, 1, 0xf1, 0xff, /* PERI status */
		0x34, 0, 0xff, 7, 0xf0, 1, 1, 0xf1, 0xff, 1, 2, /* PERI complete */
		0x04, 0xff, 1, 0x42, /* HCI vendor event */
	};
	struct hci_dev h = {};
	struct sk_buff *skb = NULL;
	u8 bad[sizeof(stream)];
	int i;

	test_tx();
	for (i = 0; i <= sizeof(stream); i++) {
		h = (struct hci_dev){};
		skb = feed(&h, NULL, stream, i, QCA_WCN7860);
		assert(!IS_ERR(skb));
		assert(!feed(&h, skb, stream + i, sizeof(stream) - i, QCA_WCN7860));
		assert(!h.errors && h.complete == 1 && h.hci == 1 && h.ibs == 1);
	}
	skb = NULL;
	for (i = 0; i < sizeof(stream); i++) {
		skb = feed(&h, skb, stream + i, 1, QCA_WCN7860);
		assert(!IS_ERR(skb));
	}
	assert(!skb && !h.errors && h.complete == 2 && h.hci == 2 && h.ibs == 2);
	assert(feed(&h, NULL, stream, sizeof(stream), QCA_WCN7850) == ERR_PTR(-EILSEQ));
	assert(feed(&h, NULL, (u8[]){0x99}, 1, QCA_WCN7860) == ERR_PTR(-EILSEQ));

	/* Corrupt individual fields and check the following HCI frame survives. */
	const int corrupt[] = {2, 3, 5, 6, 7, 9, 10, 12, 13, 15, 16, 18, 19, 20, 21};
	for (i = 0; i < ARRAY_SIZE(corrupt); i++) {
		h = (struct hci_dev){};
		memcpy(bad, stream, sizeof(stream));
		bad[corrupt[i]] ^= 1;
		assert(!feed(&h, NULL, bad, sizeof(bad), QCA_WCN7860));
		assert(h.errors == 1 && h.complete == (corrupt[i] < 11) && h.hci == 1);
	}
	for (i = 0; i < 7; i++) {
		h = (struct hci_dev){};
		memcpy(bad, stream + 11, 11);
		bad[3] = i;
		assert(!feed(&h, NULL, bad, 4 + i, QCA_WCN7860));
		assert(h.errors == 1 && !h.complete);
	}
	puts("WCN7860 PERI framing, fragmentation, error handling and chip isolation passed");
	return 0;
}
