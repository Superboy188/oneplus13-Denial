// SPDX-License-Identifier: GPL-2.0-only
/* Deterministic interleavings at each GLINK boundary, no hardware access. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "oneplus13-otg-protocol.h"
#include "oneplus13-otg-supply-read.h"
#include "oneplus13-otg-auto-policy.h"

typedef uint64_t u64;
typedef uint32_t u32;
typedef uint8_t u8;
#define BIT(x) (1U << (x))
#define DIV_ROUND_CLOSEST(v,d) (((v) + ((v)<0 ? -(d)/2 : (d)/2))/(d))
#define HZ 100
#define NSEC_PER_SEC 1000000000ULL
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x) = (v))
#define container_of(p,t,m) ((t *)((char *)(p) - offsetof(t,m)))
#define cpu_to_le32(x) (x)
#define le32_to_cpu(x) (x)
#define PMIC_GLINK_OWNER_BATTMGR 32778
#define PMIC_GLINK_REQ_RESP 1
#define SERVREG_SERVICE_STATE_UP 1
#define IS_MODULE(x) 0
#define IS_ERR_OR_NULL(x) (!(x))
#define dev_err_once(...) ((void)0)
#define NOTIFY_DONE 0
#define USB_DEVICE_ADD 1
#define USB_STATE_CONFIGURED 5
#define USB_ROLE_HOST 1
#define TYPEC_SOURCE 1
#define TYPEC_HOST 1
#define UCSI_CONSTAT(c,k) ((c)->k)
#define ucsi_get_drvdata(x) (x)
#define typec_get_data_role(x) (x)
#define to_delayed_work(x) ((struct delayed_work *)(x))
#define mod_delayed_work(q,w,d) ((w)->delay = (d))
#define cancel_work_sync(w) ((w)->queued = false)
#define cancel_delayed_work(w) ((w)->delay = 0)
#define cancel_delayed_work_sync(w) cancel_delayed_work(w)
#define schedule_work(w) ((w)->queued = true)
#define ktime_get_boottime_ns() fake_time
#define nsecs_to_jiffies(n) ((n) / (NSEC_PER_SEC / HZ))
#define __pm_stay_awake(w) (*(w) = true)
#define __pm_relax(w) (*(w) = false)
#define reinit_completion(p) (*(p) = false)
#define complete(p) (*(p) = true)
#define wait_for_completion_timeout(p,d) (*(p))
#define lockdep_assert_held(p) assert(*(p))
#define spin_lock_irqsave(p,f) do { assert(!*(p)); *(p) = 1; (f) = 0; } while (0)
#define spin_unlock_irqrestore(p,f) do { assert(*(p) && !(f)); *(p) = 0; } while (0)
static int *acquire(int *p) { assert(!*p); *p = 1; return p; }
static void release(int **p) { if (*p) { assert(**p); **p = 0; } }
#define guard(kind) int *held __attribute__((cleanup(release))) = acquire
#define scoped_guard(kind,p) for (int *lk __attribute__((cleanup(release))) = acquire(p); lk; release(&lk), lk = NULL)

struct fwnode_handle { int id; };
static struct fwnode_handle connector, controller, foreign;
struct device { struct device *parent; struct fwnode_handle *node; };
struct usb_bus { struct usb_device *root_hub; struct device *controller; };
struct usb_device { struct usb_device *parent; struct usb_bus *bus; int state; };
struct usb_role_switch { int role; };
struct notifier_block { int (*notifier_call)(struct notifier_block *, unsigned long, void *); };
struct work_struct { bool queued; };
struct delayed_work { struct work_struct work; unsigned long delay; };
struct qcom_battmgr_property_request {
	struct { unsigned int owner, type, opcode; } hdr;
	unsigned int battery, property, value;
};
struct pmic_glink { int state_lock; struct qcom_battmgr *ept; };
static struct pmic_glink pg;
struct qcom_battmgr {
	struct pmic_glink *pg;
	void *priv;
	int lock, op13_otg_lock, op13_otg_error, usb_psy, variant;
	bool service_up, op13_otg_stopping, op13_otg_poisoned, op13_otg_awake, *op13_otg_wakeup;
	bool op13_gauge, op13_gauge_valid, op13_gauge_pending, op13_gauge_blocked, op13_gauge_ack;
	bool op13_otg_fw_detached, op13_otg_pending, op13_otg_ack, op13_host_source, op13_otg_auto_starting;
	bool op13_otg_auto_source, op13_otg_auto_detach_pending, op13_otg_auto_notifications_ready;
	unsigned int op13_otg_auto_generation, op13_otg_auto_start_generation, op13_gauge_expires;
	unsigned int op13_otg_opcode, op13_otg_property, op13_otg_value;
	u64 op13_otg_supply_deadline;
	struct work_struct op13_otg_auto_work, enable_work;
	struct delayed_work op13_otg_supply_restore_work;
	bool op13_temp_seen, op13_soc_seen, op13_overtemp;
	unsigned int op13_source_ma, op13_rm, op13_fcc;
	struct { unsigned int temperature, percent; } status;
	struct op13_otg_supply_lease op13_otg_supply_lease;
	struct notifier_block op13_usb_nb;
	struct fwnode_handle *op13_connector;
	struct qcom_battmgr *client;
	struct { unsigned int usb_type; } usb;
};
struct pmic_glink_ucsi { struct qcom_battmgr *client; };
struct ucsi_connector { int lock, num, partner, CONNECTED, PWR_DIR, port; struct pmic_glink_ucsi *ucsi; };
static struct qcom_battmgr b;
static struct usb_device hub;
static struct usb_role_switch test_switch;
static struct device dwc, xhci;
static struct usb_bus bus;
static bool machine, oneplus13_otg_auto, awake;
static bool oneplus13_otg_supply_lease, oneplus13_otg_supply_read;
static int op13_otg_boot_used, notifications;
static u64 fake_time;
static unsigned int values[65], trace[128], count, inject, scan_race;
enum fault { NONE, SEND, TIMEOUT, REMOTE, LOSS, DETACH, ROLE, STOP, EXPIRE, HEAT, LOW, MISMATCH };
static enum fault fault;
#define dev_fwnode(d) ((d)->node)
#define fwnode_graph_for_each_endpoint(c,e) for ((e) = (c); (e); (e) = NULL)
#define fwnode_graph_get_remote_port_parent(e) (&controller)
#define fwnode_property_present(x,y) ((x) == &controller)
#define device_for_each_child_node_scoped(d,c) for (struct fwnode_handle *c = &connector; c; c = NULL)
#define fwnode_device_is_compatible(c,n) ((c) == &connector)
#define fwnode_property_read_u32(c,n,p) (*(p) = 0)
#define fwnode_handle_get(x) (x)
#define fwnode_handle_put(x) ((void)(x))
#define fwnode_usb_role_switch_get(c) (&test_switch)
#define usb_role_switch_get_role(s) ((s)->role)
#define usb_role_switch_put(s) ((void)(s))
#define usb_register_notify(n) ((void)(n))
#define usb_unregister_notify(n) ((void)(n))
#define pmic_glink_client_set_role_cb(c,fn) ((void)(c))
#define pmic_glink_set_host_source(c,n,v) op13_otg_roles(c, (unsigned long)(v) << (n))
#define op13_otg_machine() machine
#define power_supply_changed(psy) do { assert((psy) == 1); notifications++; } while (0)
static int atomic_cmpxchg(int *p, int old, int val)
{
	int prev = *p;
	if (prev == old)
		*p = val;
	return prev;
}
static int usb_for_each_dev(void *ctx, int (*fn)(struct usb_device *, void *));
static int pmic_glink_send(struct qcom_battmgr *, void *, size_t);
static bool op13_otg_forward_allowed(struct qcom_battmgr *);
static bool op13_otg_can_send(void *);
static void event(unsigned int);
static unsigned long jiffies;
static int backpressure;
static bool cancel_retry;
#define PMIC_GLINK_SEND_TIMEOUT 5
#define time_after_eq(a,b) ((a) >= (b))
static void usleep_range(int low, int high)
{
	assert(!b.op13_otg_lock && !pg.state_lock);
	jiffies++;
	if (cancel_retry)
		event(0x51);
}

static int rpmsg_trysend(struct qcom_battmgr *mgr, const void *data, size_t len)
{
	const struct qcom_battmgr_property_request *r = data;

	assert(pg.state_lock && !b.op13_otg_lock && r->value && r->hdr.opcode == OP13_OTG_SET);
	if (r->property == 24 && backpressure)
		return backpressure;
	return pmic_glink_send(mgr, (void *)data, len);
}

#define pmic_glink_client qcom_battmgr
/* CHECKED */
#undef pmic_glink_client
/* DRIVER */
#include "oneplus13-otg-native.h"
/* ROLE */
/* PDR */
struct auxiliary_device { struct qcom_battmgr *mgr; };
#define auxiliary_get_drvdata(a) ((a)->mgr)
/* SHUTDOWN */
struct pmic_glink_hdr { u32 owner, type, opcode; };
#define OP13_GAUGE_READ 0x10000
#define BATTMGR_NOTIFICATION 7
#define QCOM_BATTMGR_SC8280XP 1
#define QCOM_BATTMGR_X1E80100 2
#define op13_gauge_decode(...) (assert(0), false)
#define qcom_battmgr_notification(...) assert(0)
#define qcom_battmgr_sc8280xp_callback(...) assert(0)
#define qcom_battmgr_sm8350_callback(...) assert(0)
/* CALLBACK */
enum power_supply_usb_type { /* TYPES */ };
static unsigned int adapter(struct qcom_battmgr *battmgr, unsigned int wire)
{
	struct reply { struct { unsigned int value; } intval; } r = {{wire}}, *resp = &r;
	/* ADAPTER */
	return battmgr->usb.usb_type;
}
/* DEFS */
static void notify(struct qcom_battmgr *battmgr, unsigned int notification)
{
	/* NOTIFY */
	default: break;
	}
}

static void event(unsigned int e)
{
	unsigned char wire[] = {10,128,0,0,2,0,0,0,7,0,0,0,e,e >> 8,0,0};
	assert(op13_otg_auto_notification(&b, wire, sizeof(wire)) == (e == 0x50 || e == 0x51));
}

static int usb_for_each_dev(void *ctx, int (*fn)(struct usb_device *, void *))
{
	assert(!b.op13_otg_lock);
	if (scan_race) {
		event(0x51);
		if (scan_race == 2)
			event(0x50);
	}
	return fn(&hub, ctx);
}

static int pmic_glink_send(struct qcom_battmgr *mgr, void *data, size_t len)
{
	struct qcom_battmgr_property_request *r = data;
	unsigned int p = r->property;
	bool set = r->hdr.opcode == OP13_OTG_SET;

	assert(mgr == &b && b.lock && !b.op13_otg_lock && b.op13_otg_pending);
	assert(r->hdr.owner == 32778 && r->hdr.type == 1 && !r->battery && len == 24);
	assert(p == 17 || p == 18 || p == 64 || p == 24);
	assert(set || r->hdr.opcode == OP13_OTG_GET);
	assert(!b.op13_otg_poisoned && b.service_up && count < 128);
	if (count && trace[count-1] >= 100)
		assert(!set && trace[count-1] == p + 100);
	trace[count++] = p + (set ? 100 : 0);
	if (set) {
		if (r->value) {
			assert(!b.op13_otg_stopping && !b.op13_otg_auto_detach_pending);
			assert(r->value == (p == 64 ? op13_otg_limit(&b) : 1));
			if (p == 24 || p == 64)
				assert(awake && b.op13_host_source && b.op13_otg_auto_source);
			if (p == 24)
				assert(values[64] == op13_otg_limit(&b) && trace[count-2] == 64);
		}
		values[p] = r->value;
	}
	u32 reply[] = { 32778, 1, r->hdr.opcode, p, values[p], 0 };
	/* Invalid length and other properties must not release the waiter. */
	qcom_battmgr_callback(reply, sizeof(reply) - 1, &b);
	reply[3] = 99;
	qcom_battmgr_callback(reply, sizeof(reply), &b);
	assert(!b.op13_otg_ack && b.op13_otg_pending);
	reply[3] = p;
	for (int i = 9; i <= 10; ++i) {
		reply[2] = 0x10000 + i;
		qcom_battmgr_callback(reply, sizeof(reply), &b);
		assert(!b.op13_otg_ack && b.op13_otg_pending);
	}
	reply[2] = r->hdr.opcode;
	if (count == inject) {
		switch (fault) {
		case SEND: return -EIO;
		case TIMEOUT: return 0;
		case REMOTE: reply[5] = 1; break;
		case LOSS: qcom_battmgr_pdr_notify(&b, 0); return 0;
		case DETACH: event(0x51); break;
		case ROLE: op13_otg_roles(&b, 0); break;
		case STOP: b.op13_otg_stopping = true; break;
		case EXPIRE: fake_time = b.op13_otg_supply_deadline; break;
		case HEAT: op13_otg_battery(&b, true, 5500); break;
		case LOW: op13_otg_battery(&b, false, 100); break;
		case MISMATCH: reply[4] ^= 1; break;
		default: assert(0);
		}
	}
	qcom_battmgr_callback(reply, sizeof(reply), &b);
	assert(b.op13_otg_ack && !b.op13_otg_pending);
	/* A late duplicate may not reach the ordinary supply ACK path. */
	qcom_battmgr_callback(reply, sizeof(reply), &b);
	return 0;
}

#define LEASE_STATE b.op13_otg_supply_lease.state
static void reset(void)
{
	b = (struct qcom_battmgr){ .client = &b, .op13_otg_wakeup = &awake, .op13_gauge = true,
		.service_up = true, .op13_otg_auto_notifications_ready = true, .usb_psy = 1 };
	pg.ept = &b;
	b.pg = &pg;
	b.priv = &b;
	backpressure = jiffies = 0;
	cancel_retry = false;
	dwc.node = &controller;
	xhci.parent = &dwc;
	bus = (struct usb_bus){&hub, &xhci};
	hub = (struct usb_device){NULL, &bus, USB_STATE_CONFIGURED};
	test_switch.role = USB_ROLE_HOST;
	machine = oneplus13_otg_auto = true;
	awake = false;
	count = inject = scan_race = fake_time = op13_otg_boot_used = 0;
	memset(values, 0, sizeof(values));
	assert(!op13_otg_native_init(&b));
	op13_otg_battery(&b, true, 2430);
	op13_otg_battery(&b, false, 8400);
}

static void run(void)
{
	b.op13_otg_auto_work.queued = false;
	op13_otg_auto_worker(&b.op13_otg_auto_work);
	assert(!b.lock && !b.op13_otg_lock && awake == b.op13_otg_awake);
}

static void start(void)
{
	op13_otg_roles(&b, 1);
	event(0x50);
	run();
}

static void active(void)
{
	assert(LEASE_STATE == OP13_OTG_SUPPLY_ACTIVE && awake && values[24] && values[64] == 1250);
}

static void clean(void)
{
	assert(!awake && !values[17] && !values[18] && !values[24] && !values[64]);
}

int main(void)
{
	const unsigned int mask = /* MASK */;
	const unsigned int sequence[] = {17,18,117,17,118,18,24,64,164,64,124,24,
					 124,24,164,64,118,18,117,17};
	struct pmic_glink_ucsi glink = {&b};
	struct ucsi_connector con = {1,1,1,1,1,1,&glink};

	for (int i = SEND; i <= REMOTE; ++i) {
		unsigned int value = 123;
		int expected = i == SEND ? -EIO : i == TIMEOUT ? -ETIMEDOUT : -EREMOTEIO;

		reset();
		b.lock = 1;
		inject = 1;
		fault = i;
		assert(op13_otg_transfer(&b, OP13_OTG_GET, 17, &value) == expected);
		assert(b.op13_otg_poisoned && value == 123);
		assert(op13_otg_transfer(&b, OP13_OTG_GET, 17, &value) == -EHOSTDOWN);
		assert(count == 1);
	}
	reset();
	assert(POWER_SUPPLY_USB_TYPE_APPLE_BRICK_ID == 11 && (mask & BIT(11)));
	assert(!(mask & (BIT(9) | BIT(10))));
	assert(adapter(&b, 9) == 11 && adapter(&b, 8) == 8);
	notify(&b, 0x79);
	notify(&b, 0x91);
	assert(notifications == 2 && !count);
	b.op13_gauge = false;
	assert(adapter(&b, 9) == 9);
	notify(&b, 0x79);
	b.op13_gauge = true;
	b.service_up = false;
	notify(&b, 0x91);
	b.service_up = true;
	b.op13_otg_stopping = true;
	notify(&b, 0x79);
	assert(notifications == 2);
	for (int i = 0; i < 16; i++) {
		reset();
		con.partner = i & 1;
		con.CONNECTED = !!(i & 2);
		con.PWR_DIR = !!(i & 4);
		con.port = !!(i & 8);
		pmic_glink_ucsi_roles_changed(&con);
		assert(b.op13_host_source == (i == 15));
	}

	reset();
	b.op13_connector = NULL;
	op13_otg_boot_used = 0;
	machine = false;
	assert(!op13_otg_native_init(&b) && !b.op13_connector && !op13_otg_boot_used);
	machine = true;
	oneplus13_otg_auto = false;
	assert(!op13_otg_native_init(&b) && !b.op13_connector);
	reset();
	assert(op13_otg_native_init(&b) == -EBUSY);
	b.op13_otg_auto_notifications_ready = false;
	run();
	assert(!count);
	b.op13_otg_auto_notifications_ready = true;
	run();
	assert(LEASE_STATE == OP13_OTG_SUPPLY_ARMED && !awake && count == 6);
	assert(!b.op13_otg_supply_restore_work.delay);
	event(0x150);
	event(0x50);
	run();
	assert(count == 6);
	dwc.node = &foreign;
	op13_otg_roles(&b, 1);
	run();
	assert(count == 6);
	dwc.node = &controller;
	hub.state = 0;
	run();
	assert(count == 6);
	hub.state = USB_STATE_CONFIGURED;
	test_switch.role = 0;
	run();
	assert(count == 6);
	test_switch.role = USB_ROLE_HOST;
	op13_otg_usb_event(&b.op13_usb_nb, USB_DEVICE_ADD, &hub);
	assert(b.op13_otg_auto_work.queued);
	run();
	active();
	hub.state = 0;
	op13_otg_usb_event(&b.op13_usb_nb, 2, &hub);
	assert(!b.op13_otg_auto_work.queued);
	fake_time = 7200 * NSEC_PER_SEC;
	assert(!b.op13_otg_auto_work.queued && !b.op13_otg_supply_restore_work.delay);
	run();
	active();
	assert(count == 12);
	op13_otg_auto_remove(&b);
	clean();
	assert(count == 20 && !memcmp(sequence, trace, sizeof(sequence)));
	event(0x50);
	assert(!b.op13_otg_auto_work.queued);

	reset();
	start();
	qcom_battmgr_shutdown(&(struct auxiliary_device){&b});
	clean();
	op13_otg_auto_remove(&b);
	assert(count == 20 && !b.op13_otg_auto_work.queued);
	/* No data-role or root-hub event can renew a failed request. */
	for (int i = 0; i < 2; i++) {
		reset();
		values[i ? 24 : 64] = 1;
		start();
		assert(!awake && !b.op13_otg_auto_source && count == 12);
		values[i ? 24 : 64] = 0;
		op13_otg_roles(&b, 1);
		run();
		assert(!awake && !values[24] && !values[64]);
		event(0x50);
		run();
		active();
		test_switch.role = 0;
		run();
		clean();
		test_switch.role = USB_ROLE_HOST;
		run();
		assert(!awake && !values[24] && !values[64]);
		op13_otg_stop(&b);
		clean();
	}
	for (int i = 0; i < 2; i++) {
		reset();
		values[i ? 17 : 18] = 1;
		start();
		assert(LEASE_STATE == OP13_OTG_SUPPLY_REFUSED && count == 2 && !awake);
	}
	reset();
	start();
	event(0x51);
	run();
	assert(count == 26 && LEASE_STATE == OP13_OTG_SUPPLY_ARMED && !awake);
	event(0x51);
	assert(!b.op13_otg_auto_work.queued && count == 26);
	event(0x50);
	run();
	active();
	event(0x51);
	run();
	assert(!values[24] && !values[64] && !awake);
	op13_otg_stop(&b);
	clean();
	for (int i = 1; i <= 6; i++) {
		reset();
		inject = i;
		fault = DETACH;
		start();
		assert(!values[24] && !values[64] && !awake);
		run();
		assert(LEASE_STATE == OP13_OTG_SUPPLY_ARMED && !b.op13_otg_auto_source);
		event(0x50);
		run();
		active();
		op13_otg_stop(&b);
		clean();
	}
	for (int i = 1; i <= 2; i++) {
		reset();
		scan_race = i;
		start();
		assert(!values[24] && !values[64] && b.op13_otg_auto_detach_pending);
		scan_race = 0;
		run();
		if (i == 2)
			active();
		op13_otg_stop(&b);
		clean();
	}
	reset();
	start();
	event(0x51);
	event(0x50);
	run();
	active();
	assert(count == 32 && !memcmp(sequence, trace, sizeof(sequence)));
	op13_otg_roles(&b, 0);
	run();
	assert(!values[24] && !values[64] && !awake);
	op13_otg_roles(&b, 1);
	run();
	assert(!values[24]);
	event(0x50);
	run();
	active();
	qcom_battmgr_pdr_notify(&b, 0);
	run();
	assert(LEASE_STATE == OP13_OTG_SUPPLY_UNKNOWN && b.op13_otg_poisoned);
	reset();
	b.op13_otg_auto_generation = UINT32_MAX;
	start();
	assert(!count && b.op13_otg_poisoned);
	reset();
	b.op13_soc_seen = b.op13_temp_seen = false;
	start();
	assert(!values[24] && !awake);
	op13_otg_battery(&b, true, 5400);
	run();
	assert(!values[24]);
	op13_otg_battery(&b, false, 100);
	run();
	assert(values[24] && values[64] == 500);
	op13_otg_battery(&b, false, 200);
	run();
	assert(values[64] == 500);
	op13_otg_battery(&b, true, 5401);
	assert(b.op13_otg_auto_work.queued);
	run();
	assert(!values[24] && !values[64] && !awake);
	op13_otg_battery(&b, true, 2430);
	run();
	assert(!values[24]);
	for (int i = 0; i < 4; i++) {
		reset();
		start();
		op13_otg_battery(&b, i & 1, i < 2 ? -5000 : 10001);
		run();
		assert(!values[24] && !awake);
	}
	reset();
	start();
	op13_otg_battery(&b, false, 0);
	run();
	assert(values[24] && values[64] == 500 && count == 14);
	op13_otg_stop(&b);
	clean();
	for (int i = 7; i <= 12; i++) {
		for (fault = HEAT; fault <= LOW; fault++) {
			reset();
			inject = i;
			start();
			assert(!values[24] && !values[64] && !awake);
			op13_otg_stop(&b);
			clean();
		}
	}
	for (int i = 13; i <= 14; i++) {
		for (fault = SEND; fault <= LOSS; fault++) {
			reset();
			start();
			inject = i;
			op13_otg_battery(&b, false, 100);
			run();
			assert(b.op13_otg_poisoned && LEASE_STATE == OP13_OTG_SUPPLY_UNKNOWN);
		}
	}
	reset();
	start();
	fault = MISMATCH;
	inject = 14;
	op13_otg_battery(&b, false, 100);
	run();
	clean();
	for (int i = 0; i < 2; i++) {
		reset();
		backpressure = i ? -EBUSY : -EAGAIN;
		cancel_retry = true;
		start();
		assert(jiffies == 1 && !b.op13_otg_poisoned);
		assert(!b.op13_otg_pending && !values[24]);
		clean();
		reset();
		backpressure = i ? -EBUSY : -EAGAIN;
		start();
		assert(jiffies == PMIC_GLINK_SEND_TIMEOUT && b.op13_otg_poisoned);
		assert(!values[24] && LEASE_STATE == OP13_OTG_SUPPLY_UNKNOWN);
	}
	reset();
	backpressure = -ECANCELED;
	start();
	assert(!values[24] && b.op13_otg_poisoned && LEASE_STATE == OP13_OTG_SUPPLY_UNKNOWN);
	for (unsigned int i = 1; i <= 20; i++) {
		for (fault = SEND; fault <= LOSS; fault++) {
			reset();
			inject = i;
			start();
			if (i > 12)
				event(0x51);
			run();
			assert(count == i && b.op13_otg_poisoned);
			if (i > 2)
				assert(LEASE_STATE == OP13_OTG_SUPPLY_UNKNOWN);
			qcom_battmgr_pdr_notify(&b, SERVREG_SERVICE_STATE_UP);
			b.op13_otg_auto_notifications_ready = true;
			start();
			op13_otg_stop(&b);
			assert(count == i);
		}
		if (i <= 12) {
			for (fault = DETACH; fault <= EXPIRE; fault++) {
				reset();
				inject = i;
				start();
				assert(!values[24] && !awake);
				op13_otg_stop(&b);
				clean();
			}
		}
		if (sequence[i - 1] < 100) {
			reset();
			inject = i;
			fault = MISMATCH;
			start();
			op13_otg_stop(&b);
			if (i > 12) {
				assert(LEASE_STATE == OP13_OTG_SUPPLY_UNKNOWN && count == i);
				run();
				assert(count == i);
			} else {
				clean();
			}
		}
	}
	puts("Dodge native OTG, role gates, races, 20 transaction boundaries and PD reporting passed");
}
