// SPDX-License-Identifier: GPL-2.0-only
/* Controlled MMIO and PM callbacks for check-dwc3-l2.py. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint32_t u32;
typedef bool pm_message_t;
#define BIT(n) (1U << (n))
#define __iomem
/* REGISTERS */

struct device { const char *of_node; bool suspended, pins; } dev;
struct dwc3;
struct dwc3_glue_ops {
	void (*prepare_gadget_suspend)(struct dwc3 *);
	void *pre_set_role, *pre_run_stop;
};
struct dwc3 {
	struct device *dev;
	struct dwc3_glue_ops *glue_ops;
	int current_dr_role, current_otg_role, num_usb2_ports, num_usb3_ports;
	bool dis_u2_susphy_quirk, dis_enblslpm_quirk, dis_u3_susphy_quirk;
	bool needs_full_reinit, susphy_state;
};
struct dwc3_qcom {
	struct dwc3 dwc;
	void *qscratch_base;
	bool is_suspended, pm_suspended;
	int num_ports;
	struct { int usb2_speed; } ports[DWC3_QCOM_MAX_PORTS];
};
static struct dwc3_qcom ctrl;
static unsigned char scratch[0x240];
static u32 event_bits, cfg[2], injected;
static int halt_error, polls, event_at;
static char order[64];
static void mark(char e)
{
	size_t len = strlen(order);
	assert(len + 1 < sizeof(order));
	order[len] = e;
}

static void writel(u32 val, void *addr)
{
	assert(addr == scratch + 0x58 && val == (BIT(4) | BIT(5)));
	event_bits &= ~val; /* W1C: unrelated events must survive. */
	mark('C');
}

static u32 readl(void *addr)
{
	assert(addr == scratch + 0x58);
	mark('R');
	return event_bits;
}

static u32 dwc3_readl(struct dwc3 *dwc, u32 addr)
{
	if (addr == DWC3_GUSB3PIPECTL(0))
		return 0;
	assert(addr == DWC3_GUSB2PHYCFG(0) || addr == DWC3_GUSB2PHYCFG(1));
	return cfg[addr == DWC3_GUSB2PHYCFG(1)];
}

static void dwc3_writel(struct dwc3 *dwc, u32 addr, u32 val)
{
	assert(addr == DWC3_GUSB2PHYCFG(0) || addr == DWC3_GUSB2PHYCFG(1));
	cfg[addr == DWC3_GUSB2PHYCFG(1)] = val;
	mark('W');
}

/* Simulate sample times, not wall-clock latency. Evaluate the driver's predicate. */
#define readl_poll_timeout(addr, val, condition, interval, limit) ({ \
	int rc = -ETIMEDOUT; \
	assert((addr) == scratch + 0x58 && (interval) == 100 && (limit) == 10000); \
	mark('P'); \
	for (int us = 0; us <= (limit); us += (interval)) { \
		if (++polls == event_at) event_bits |= injected; \
		(val) = event_bits; \
		if (condition) { rc = 0; break; } \
	} \
	if (rc) mark('T'); \
	rc; \
})

#define dwc3_qcom_set_role_notifier NULL
#define dwc3_qcom_run_stop_notifier NULL
#define to_dwc3_qcom(ptr) ((void)(ptr), &ctrl)
#define dev_get_drvdata(dev) (&ctrl.dwc)
#define of_device_is_compatible(node, compat) (!strcmp(node, compat))
#define pm_runtime_suspended(d) ((d)->suspended)
#define device_may_wakeup(d) true
#define PMSG_IS_AUTO(msg) (msg)
#define dwc3_gadget_suspend(dwc) (mark('H'), halt_error)
#define synchronize_irq(irq) mark('I')
#define dwc3_core_exit(dwc) mark('X')
#define dwc3_otg_exit(dwc) mark('O')
#define phy_pm_runtime_put_sync(phy) mark('F')
#define usleep_range(a, b) do { assert((a) == 5000 && (b) == 6000); mark('S'); } while (0)
#define dwc3_runtime_suspend(dwc) dwc3_suspend_common(dwc, true)
#define dev_err(...) mark('E')
#define dev_warn(...) assert(false)
#define clk_bulk_disable_unprepare(n, c) mark('K')
#define dwc3_qcom_interconnect_disable(qcom) (mark('B'), 0)
#define dwc3_qcom_is_host(qcom) ((qcom)->dwc.current_dr_role == DWC3_GCTL_PRTCAP_HOST)
#define dwc3_qcom_read_usb2_speed(qcom, i) 0
#define dwc3_qcom_enable_interrupts(qcom) mark('A')
#define dev_pinctrl(d) ((d)->pins)
#define dwc3_pm_suspend(dwc) dwc3_suspend_common(dwc, false)
#define dwc3_pm_resume(dwc) (mark('M'), 0)
#define dwc3_runtime_resume(dwc) (mark('U'), 0)
static int clock_error;
static int dwc3_qcom_resume(struct dwc3_qcom *qcom, bool wakeup)
{
	mark('G');
	if (clock_error)
		return clock_error;
	qcom->is_suspended = false;
	return 0;
}
/* FUNCTIONS */

static struct dwc3 *reset(void)
{
	dev = (struct device){ .of_node = "qcom,sm8750-dwc3" };
	ctrl = (struct dwc3_qcom){
		.qscratch_base = scratch, .num_ports = 1,
		.dwc = { .dev = &dev, .glue_ops = &dwc3_qcom_glue_ops,
			 .current_dr_role = DWC3_GCTL_PRTCAP_DEVICE,
			 .num_usb2_ports = 1, .dis_u2_susphy_quirk = true },
	};
	memset(order, 0, sizeof(order));
	cfg[0] = cfg[1] = BIT(23);
	event_bits = BIT(4) | BIT(5) | BIT(12);
	injected = BIT(4);
	event_at = 3;
	halt_error = polls = 0;
	return &ctrl.dwc;
}

int main(void)
{
	struct dwc3 *dwc;
	struct dwc3_glue_ops empty = {};
	const u32 expected = BIT(23) | BIT(6) | BIT(8);

	/* Halt, drain IRQ, clear stale events, arm PHY, poll, exit core,
	 * then verify the fresh event before gating clocks and interconnect.
	 */
	reset();
	assert(!dwc3_qcom_runtime_suspend(&dev));
	assert(!strcmp(order, "HICWPXRKB") && polls == 3);
	assert(cfg[0] == expected && event_bits == (BIT(4) | BIT(12)));

	/* No old event, immediate fresh entry. */
	reset();
	event_bits = 0;
	event_at = 1;
	assert(!dwc3_qcom_runtime_suspend(&dev));
	assert(!strcmp(order, "HICWPXRKB") && polls == 1);

	/* Missing entry, stale entry, and exit-only must all time out and
	 * retain Qualcomm's existing error report without aborting suspend.
	 */
	for (int i = 0; i < 3; i++) {
		reset();
		if (!i) event_bits = 0;
		injected = i == 2 ? BIT(5) : 0;
		assert(!dwc3_qcom_runtime_suspend(&dev));
		assert(!strcmp(order, "HICWPTXREKB") && polls == 101);
		assert(event_bits == ((i ? BIT(12) : 0) | injected));
	}

	/* System sleep first applies the existing generic SUSPHY policy. */
	dwc = reset();
	assert(!dwc3_suspend_common(dwc, false));
	assert(!strcmp(order, "WHICWPX") && cfg[0] == expected);

	for (int i = 0; i < 6; i++) {
		dwc = reset();
		switch (i) {
		case 0: dev.of_node = "qcom,sm8650-dwc3"; break;
		case 1: dwc->dis_u2_susphy_quirk = false; break;
		case 2: dwc->num_usb2_ports = 2; break;
		case 3: dwc->num_usb2_ports = 0; break;
		case 4: dwc->glue_ops = NULL; break;
		case 5: dwc->glue_ops = &empty; break;
		}
		assert(!dwc3_suspend_common(dwc, true));
		assert(!strcmp(order, "HIX") && polls == 0);
	}
	reset();
	halt_error = -EBUSY;
	assert(dwc3_qcom_runtime_suspend(&dev) == -EBUSY && !strcmp(order, "H"));
	dwc = reset();
	dev.suspended = true;
	assert(!dwc3_suspend_common(dwc, false) && !order[0]);
	dwc = reset();
	dwc->current_dr_role = DWC3_GCTL_PRTCAP_OTG;
	assert(!dwc3_suspend_common(dwc, true) && !order[0]);
	dwc = reset();
	dwc->current_dr_role = DWC3_GCTL_PRTCAP_HOST;
	dwc->num_usb2_ports = 2;
	assert(!dwc3_suspend_common(dwc, true) && !strcmp(order, "WWSFF"));
	assert(cfg[0] == expected && cfg[1] == expected);

	/* An idle gadget may still receive system PM callbacks with its
	 * domain off. Only the subsequent runtime resume can use clocks.
	 */
	reset();
	assert(!dwc3_qcom_runtime_suspend(&dev));
	dev.suspended = true;
	clock_error = -EBUSY;
	memset(order, 0, sizeof(order));
	assert(!dwc3_qcom_pm_suspend(&dev) && ctrl.pm_suspended);
	assert(!dwc3_qcom_pm_resume(&dev) && !ctrl.pm_suspended);
	assert(ctrl.is_suspended && dev.suspended && !order[0]);
	clock_error = 0;
	assert(!dwc3_qcom_runtime_resume(&dev) && !ctrl.is_suspended);
	assert(!strcmp(order, "GU"));

	for (int i = 0; i < 5; i++) {
		dwc = reset();
		ctrl.is_suspended = ctrl.pm_suspended = dev.suspended = true;
		switch (i) {
		case 0: dev.suspended = false; break;
		case 1: dev.pins = true; break;
		case 2: dwc->current_dr_role = DWC3_GCTL_PRTCAP_HOST; break;
		case 3: dwc->current_dr_role = DWC3_GCTL_PRTCAP_OTG; break;
		case 4: ctrl.is_suspended = false; break;
		}
		assert(!dwc3_qcom_pm_resume(&dev) && !ctrl.pm_suspended);
		assert(!strcmp(order, "GM"));
	}
	reset();
	clock_error = -EBUSY;
	assert(dwc3_qcom_pm_resume(&dev) == -EBUSY && !strcmp(order, "G"));
	puts("DWC3 L2: 23 suspend, resume, event, timeout and role cases passed");
}
