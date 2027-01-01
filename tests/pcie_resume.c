// SPDX-License-Identifier: GPL-2.0-only
/* Host callbacks for tools/oneplus13/check-pcie-resume.py */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

typedef uint32_t u32;
#define BIT(n) (1U << (n))
#define GENMASK(h, l) ((~0U >> (31 - (h))) & (~0U << (l)))
/* REGISTERS */
struct pci_dev;
struct qcom_pcie;
struct dw_pcie_rp;
struct device { struct qcom_pcie *priv; };
struct pci_host_bridge { struct { struct device *parent; } dev; int *child_ops; };
struct ops {
	int (*init)(struct dw_pcie_rp *);
	void (*post_init)(struct dw_pcie_rp *);
	void (*deinit)(struct dw_pcie_rp *);
	void (*ltssm_enable)(struct qcom_pcie *);
};
struct dw_pcie_rp {
	struct ops *ops;
	struct pci_host_bridge *bridge;
	bool ecam_enabled, use_imsi_rx, keep_rp_msi_en;
};
struct dw_pcie { bool suspended; struct dw_pcie_rp pp; struct device *dev; };
struct qcom_pcie_cfg { bool firmware_managed; struct ops *ops; };
struct qcom_pcie {
	bool use_pm_opp;
	struct dw_pcie *pci;
	int *icc_cpu, *icc_mem;
	unsigned char *parf;
	int global_irq, reset_lock;
	struct qcom_pcie_cfg *cfg;
};
static unsigned char mmio[PARF_INT_ALL_MASK + sizeof(u32)];
static bool recovering;
static u32 event_mask;
static int pm_suspend_target_state, dw_child_pcie_ops;
static int init_rc, setup_rc, link_rc, start_rc;
static int powered, reads, mask_writes, trained, writable, setups, deinit_calls;
static int opp_rc, opp_calls, suspend_rc;
static bool stop_link;
#define PM_SUSPEND_MEM 3
#define pm_pr_dbg(...) ((void)0)
#define dev_err(...) ((void)0)
#define dev_dbg(...) ((void)0)
#define of_device_get_match_data(dev) NULL
#define dev_get_drvdata(dev) ((dev)->priv)
#define qcom_pcie_set_max_opp(dev) 0
#define to_dw_pcie_from_pp(pp) ((struct dw_pcie *)((char *)(pp) - __builtin_offsetof(struct dw_pcie, pp)))
#define to_qcom_pcie(pci) ((pci)->dev->priv)
#define dw_pcie_dbi_ro_wr_en(pci) do { assert(powered && !writable); writable = 1; } while (0)
#define dw_pcie_dbi_ro_wr_dis(pci) do { assert(powered && writable); writable = 0; } while (0)
#define dw_pcie_setup(pci) assert((pci)->dev)
#define dw_pcie_msi_init(pp) ((void)0)
#define dw_pcie_writel_dbi(pci, reg, value) ((void)(value))
#define dw_pcie_writew_dbi(pci, reg, value) ((void)0)
#define dw_pcie_readl_dbi(pci, reg) 0U
#define PCI_COMMAND_IO 1
#define PCI_COMMAND_MEMORY 2
#define PCI_COMMAND_MASTER 4
#define PCI_COMMAND_SERR 256
#define SPEED_CHANGE 1
#define dw_pcie_hide_unsupported_l1ss(pci) ((void)0)
#define dw_pcie_config_presets(pp) ((void)0)
#define dw_pcie_iatu_setup(pp) (setups++, setup_rc)
#define dw_pcie_remove_capability(...) ((void)0)
#define qcom_pcie_common_set_equalization(pci) assert(powered && !writable)
#define pcie_get_link_speed(speed) 0
#define PCIE_SPEED_16_0GT 1
#define qcom_pcie_common_set_16gt_lane_margining(pci) ((void)0)
#define dw_pcie_stop_link(pci) ((void)0)
#define dw_pcie_start_link(pci) (start_rc ? start_rc : qcom_pcie_start_link(pci))
#define dw_pcie_wait_for_link(pci) link_rc
#define guard(lock) (void)sizeof
#define readl_relaxed_poll_timeout(...) 0
#define readl(addr) 0U
#define writel(value, addr) ((void)(value))
static int icc_enable(int *p) { *p = 1; return 0; }
static int icc_disable(int *p) { *p = 0; return 0; }
#define kBps_to_icc(v) (v)
static int icc_set_bw(int *p, unsigned int avg, unsigned int peak)
{
    if (p) *p = !!(avg || peak);
    return 0;
}
static int dev_pm_opp_set_opp(struct device *dev, void *opp)
{
    assert(!opp);
    opp_calls++;
    return opp_rc;
}
static int dw_pcie_suspend_noirq(struct dw_pcie *pci)
{
    if (!suspend_rc) {
        pci->suspended = stop_link;
        if (stop_link) powered = 0;
    }
    return suspend_rc;
}
static int qcom_pcie_host_init(struct dw_pcie_rp *pp)
{
	event_mask = 0; /* PARF loses the mask on reset. */
	powered = !init_rc;
	return init_rc;
}
static void qcom_pcie_host_deinit(struct dw_pcie_rp *pp)
{
	assert(powered && !writable);
	powered = 0;
	deinit_calls++;
}
static void qcom_pcie_icc_opp_update(struct qcom_pcie *pcie)
{
	assert(powered && *pcie->icc_cpu && *pcie->icc_mem);
	reads++;
}
static void writel_relaxed(u32 value, void *addr)
{
	assert(powered && !writable && setups == 1 && !setup_rc);
	assert(recovering ? !trained : (trained && link_rc != -ETIMEDOUT));
	assert(addr == mmio + PARF_INT_ALL_MASK);
	assert(value == (PARF_INT_ALL_LINK_DOWN | PARF_INT_MSI_DEV_0_7));
	event_mask = value;
	mask_writes++;
}
static void train(struct qcom_pcie *pcie)
{
	assert(powered && !writable && setups == 1 && !setup_rc);
	assert(mask_writes == (recovering && pcie->global_irq));
	trained++;
}

/* FUNCTIONS */

int main(void)
{
	int cases = 0;
	int errors[] = { 0, -ENODEV, -EIO, -ETIMEDOUT, -EINVAL };
	struct ops ops = { .init = qcom_pcie_host_init, .deinit = qcom_pcie_host_deinit,
			   .ltssm_enable = train };
	struct qcom_pcie_cfg cfg = { .ops = &ops };
	int cpu, mem;
	struct qcom_pcie p = { .icc_cpu = &cpu, .icc_mem = &mem, .cfg = &cfg, .parf = mmio };
	struct device d = { &p };
	struct pci_host_bridge bridge = { .dev.parent = &d, .child_ops = &dw_child_pcie_ops };
	struct dw_pcie pci = { .dev = &d, .pp = { .ops = &ops, .bridge = &bridge } };
	p.pci = &pci;
	for (int irq = 0; irq <= 1; irq++) {
		p.global_irq = irq;
		recovering = false;
		for (int stage = 0; stage < 4; stage++) for (int i = 0; i < 5; i++) {
			if (stage == 3 && errors[i] == -EINVAL) continue;
			pci.suspended = true;
			cpu = mem = powered = reads = mask_writes = trained = setups = deinit_calls = 0;
			init_rc = stage == 0 ? errors[i] : 0;
			setup_rc = stage == 1 ? errors[i] : 0;
			start_rc = stage == 2 ? errors[i] : 0;
			link_rc = stage == 3 ? errors[i] : 0;
			int expected = stage == 3 && link_rc != -ETIMEDOUT ? 0 : errors[i];
			assert(qcom_pcie_resume_noirq(&d) == expected);
			assert(cpu == !expected && mem == !expected && reads == !expected);
			assert(pci.suspended == !!expected && powered == !expected && !writable);
			assert(setups == !init_rc && deinit_calls == (!init_rc && expected));
			assert(trained == (!init_rc && !setup_rc && !start_rc));
			assert(mask_writes == (irq && !expected));
			assert(!!event_mask == (irq && !expected));
			cases++;
		}
		init_rc = setup_rc = start_rc = link_rc = 0;
		/* Retained link during s2idle must not be retrained. */
		pci.suspended = false;
		cpu = reads = mask_writes = trained = setups = deinit_calls = 0;
		event_mask = 0x81234567;
		powered = mem = 1;
		assert(!qcom_pcie_resume_noirq(&d));
		assert(event_mask == 0x81234567);
		assert(cpu && reads == 1 && !setups && !mask_writes && !trained);
		cases++;
		/* Root Port recovery must still restore the mask exactly once. */
		recovering = true;
		assert(!qcom_pcie_reset_root_port(&bridge, NULL));
		assert(deinit_calls == 1 && trained == 1 && mask_writes == irq);
		assert(!!event_mask == irq);
		cases++;
		/* A failed RC setup must leave DBI protected and events disarmed. */
		setup_rc = -ENOSPC;
		mask_writes = trained = setups = 0;
		assert(qcom_pcie_reset_root_port(&bridge, NULL) == -ENOSPC);
		assert(!event_mask && !mask_writes && !writable && !trained);
		cases++;
	}
	for (int stopped = 0; stopped <= 1; stopped++) {
		for (int error = 0; error <= 1; error++) {
			for (int mode = 0; mode <= 1; mode++) {
				recovering = false;
				p.global_irq = 0;
				p.use_pm_opp = true;
				stop_link = stopped;
				pm_suspend_target_state = mode ? PM_SUSPEND_MEM : 1;
				opp_rc = error ? -EIO : 0;
				opp_calls = 0;
				init_rc = setup_rc = start_rc = link_rc = 0;
				cpu = mem = powered = 1;
				reads = mask_writes = trained = setups = deinit_calls = 0;
				pci.suspended = false;
				/* Every live link keeps the OPP, including in s2idle. */
				bool release = stopped;
				assert(qcom_pcie_suspend_noirq(&d) == (release ? opp_rc : 0));
				assert(opp_calls == release);
				assert(reads == (release && error));
				assert(pci.suspended == (stopped && !error));
				assert(powered == (!stopped || error));
				cases++;
			}
		}
	}
	suspend_rc = -ETIMEDOUT;
	opp_calls = 0;
	assert(qcom_pcie_suspend_noirq(&d) == -ETIMEDOUT && !opp_calls);
	cases++;
	printf("PCIe: %d noirq resume and Root Port reset cases passed\n", cases);
}
