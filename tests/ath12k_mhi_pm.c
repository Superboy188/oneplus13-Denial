// SPDX-License-Identifier: GPL-2.0-only
/* Replay ath12k WoW and full power-cycle callbacks with a fake MHI bus. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

enum { ATH12K_MHI_SUSPEND, ATH12K_MHI_RESUME };
enum { ATH12K_HW_STATE_ON, ATH12K_HW_STATE_OFF, ATH12K_HW_STATE_RESTARTING,
       ATH12K_HW_STATE_RESTARTED, ATH12K_HW_STATE_WEDGED, ATH12K_HW_STATE_TM };
enum { ATH12K_FLAG_UNREGISTERING, ATH12K_FLAG_CE_IRQ_ENABLED, ATH12K_FLAG_RECOVERY,
       ATH12K_FLAG_CRASH_FLUSH };
#define test_bit(b, p) (*(p) & (1UL << (b)))
#define set_bit(b, p) (*(p) |= 1UL << (b))
#define clear_bit(b, p) (*(p) &= ~(1UL << (b)))
struct ath12k_base {
	unsigned long dev_flags;
	int num_radios, resume_error, restart_completed;
	struct { struct ath12k *ar; } pdevs[1];
};
struct ath12k { struct ath12k_base *ab; };
struct ath12k_hw { int state; struct ath12k *ar; };
struct ieee80211_hw { struct ath12k_hw *ah; };
struct ath12k_pci { int error[2]; };
struct cfg80211_wowlan;
static struct ath12k_base ab;
static struct ath12k ar = { &ab };
static struct ath12k_hw ah = { .ar = &ar };
static struct ieee80211_hw hw = { &ah };
static struct ath12k_pci pci;
static int wake_error, tx_error, power_error, waits, idx, cases;
static char events[40];
static void event(char e)
{
	assert(idx < sizeof(events) - 1);
	events[idx++] = e;
	events[idx] = 0;
}
static int ath12k_mhi_set_state(struct ath12k_pci *p, int state)
{
	event(state == ATH12K_MHI_SUSPEND ? 's' : 'r');
	return p->error[state];
}
static void ath12k_pci_ce_irq_disable_sync(struct ath12k_base *dev)
{
	assert(test_bit(ATH12K_FLAG_CE_IRQ_ENABLED, &dev->dev_flags));
	clear_bit(ATH12K_FLAG_CE_IRQ_ENABLED, &dev->dev_flags);
	event('c');
}
#define queue_work(q, work) event('X')
#define ath12k_pci_priv(dev) (&pci)
#define ath12k_hw_to_ah(h) ((h)->ah)
#define ath12k_ah_to_ar(h, i) ((h)->ar)
#define lockdep_assert_wiphy(w) ((void)0)
#define ath12k_warn(...) ((void)0)
static int ath12k_wow_cleanup(struct ath12k *radio)
{
	event('k');
	return 0;
}
#define ath12k_wow_set_wakeups(a, w) 0
#define ath12k_wow_protocol_offload(a, on) 0
#define ath12k_mac_wait_tx_complete(a) tx_error
#define ath12k_wow_set_hw_filter(a) 0
#define ath12k_wow_set_keepalive(...) 0
#define ath12k_wow_enable(a) (event('e'), 0)
#define ath12k_hif_irq_disable(d) event('d')
#define ath12k_hif_ce_irq_disable ath12k_pci_hif_ce_irq_disable
#define ath12k_hif_suspend ath12k_pci_hif_suspend
#define ath12k_hif_resume ath12k_pci_hif_resume
#define ath12k_hif_ce_irq_enable(d) (set_bit(ATH12K_FLAG_CE_IRQ_ENABLED, &(d)->dev_flags), event('C'))
#define ath12k_hif_irq_enable(d) event('D')
#define ath12k_wow_wakeup(a) (event('w'), wake_error)
#define ath12k_wow_nlo_cleanup(a) (event('n'), 0)
#define ath12k_wow_clear_hw_filter(a) 0
#define ath12k_core_continue_suspend_resume(dev) 1
#define wiphy_lock(x) ((void)0)
#define wiphy_unlock(x) ((void)0)
#define complete(c) (++*(c))
#define reinit_completion(c) (*(c) = 0)
#define ath12k_hif_power_up(dev) power_error
#define wait_for_completion_timeout(c, timeout) (++waits, *(c))

/* FUNCTIONS */

static void setup(int suspend, int resume)
{
	ab = (struct ath12k_base){ .num_radios = 1, .pdevs[0].ar = &ar };
	set_bit(ATH12K_FLAG_CE_IRQ_ENABLED, &ab.dev_flags);
	ah.state = ATH12K_HW_STATE_ON;
	pci.error[ATH12K_MHI_SUSPEND] = suspend;
	pci.error[ATH12K_MHI_RESUME] = resume;
	idx = waits = wake_error = tx_error = power_error = 0;
	events[0] = 0;
	cases++;
}

int main(void)
{
	setup(0, 0);
	assert(!ath12k_wow_op_suspend(&hw, NULL));
	assert(!ath12k_wow_op_resume(&hw));
	assert(!strcmp(events, "kedcsrCDwn"));
	setup(-EBUSY, 0);
	assert(ath12k_wow_op_suspend(&hw, NULL) == 1);
	assert(!strcmp(events, "kedcsCDwk"));
	setup(-EBUSY, 0);
	wake_error = -ETIMEDOUT;
	assert(ath12k_wow_op_suspend(&hw, NULL) == wake_error);
	assert(!strcmp(events, "kedcsCDwX"));
	int failures[] = { -EIO, -EINVAL, -ETIMEDOUT };
	for (int i = 0; i < 3; i++) {
		int error = failures[i];
		setup(error, 0);
		assert(ath12k_wow_op_suspend(&hw, NULL) == error);
		assert(test_bit(ATH12K_FLAG_RECOVERY, &ab.dev_flags));
		assert(test_bit(ATH12K_FLAG_CRASH_FLUSH, &ab.dev_flags));
		ath12k_pci_hif_ce_irq_disable(&ab);
		assert(!strcmp(events, "kedcsX"));
		setup(0, error);
		assert(!ath12k_wow_op_suspend(&hw, NULL));
		assert(ath12k_wow_op_resume(&hw) == 1 && ah.state == ATH12K_HW_STATE_RESTARTING);
		assert(!strcmp(events, "kedcsr"));
		setup(0, error);
		ah.state = ATH12K_HW_STATE_OFF;
		assert(ath12k_wow_op_resume(&hw) == -EIO && !strcmp(events, "r"));
		setup(0, 0);
		assert(!ath12k_core_suspend(&ab));
		power_error = error;
		assert(ath12k_core_resume_early(&ab) == error);
		assert(ath12k_core_resume(&ab) == error && !waits);
		/* A later aborted suspend skips both late and early callbacks. */
		assert(!ath12k_core_suspend(&ab));
		assert(!ath12k_core_resume(&ab) && waits == 1);
	}
	setup(-EIO, 0);
	set_bit(ATH12K_FLAG_UNREGISTERING, &ab.dev_flags);
	assert(ath12k_wow_op_suspend(&hw, NULL) == -EIO && !strcmp(events, "kedcs"));
	setup(0, 0);
	tx_error = -EBUSY;
	assert(ath12k_wow_op_suspend(&hw, NULL) == 1 && !strcmp(events, "kk"));
	assert(ath12k_core_suspend(&ab) == tx_error && !ab.restart_completed);
	for (int ready = 0; ready <= 1; ready++) {
		setup(0, 0);
		assert(!ath12k_core_suspend(&ab) && ab.restart_completed);
		assert(!ath12k_core_resume_early(&ab) && !ab.restart_completed);
		ab.restart_completed = ready;
		assert(ath12k_core_resume(&ab) == (ready ? 0 : -ETIMEDOUT) && waits == 1);
	}
	printf("ath12k PCI/MHI WoW and power cycle: %d cases passed\n", cases);
}
