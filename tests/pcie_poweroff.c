// SPDX-License-Identifier: GPL-2.0-only
/* Actual driver/core functions; MMIO, PCI D3 and resource providers mocked. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <errno.h>
typedef unsigned int u32;
#define PM_SUSPEND_MEM 3
#define DW_PCIE_LTSSM_L2_IDLE 0x15
#define DW_PCIE_LTSSM_DETECT_WAIT 1
#define PCIE_PME_TO_L2_TIMEOUT_US 10000
#define GENPD_STATE_OFF 0
#define IS_ERR(p) (!(p))
#define dev_warn(...) ((void)warnings++)
#define dev_err(...) ((void)0)
#define pm_pr_dbg(...) ((void)0)
#define kBps_to_icc(v) (v)
#define udelay(v) ((void)(delay_us+=(v)))
#define mdelay(v) ((void)(delay_ms+=(v)))
/* MMIO/time mocked; execute the actual driver's predicate and timing arguments. */
#define read_poll_timeout(fn,v,cond,a,b,c,p) ({ \
 assert((a)==1000 && (b)==10000 && !(c)); polls++; \
 (v)=poll_value; poll_ready=(cond); poll_error; })
/* Single domain (separate genpd tests cover parent/child recursion). */
#define list_for_each_entry(p,h,m) for ((p)=NULL;(p)!=NULL;(p)=NULL)
struct device;
struct dw_pcie_rp;
struct host_ops {
 void (*pme_turn_off)(struct dw_pcie_rp *), (*deinit)(struct dw_pcie_rp *);
 int (*init)(struct dw_pcie_rp *);
 void (*post_init)(struct dw_pcie_rp *);
};
struct dw_pcie_rp { void *bridge; bool suspend_poweroff,skip_l23_ready,skip_pwrctrl_off;
 struct host_ops *ops; };
struct dw_pcie { struct dw_pcie_rp pp; bool suspended,link_up,allow_d3,pme_capable;
 struct device *dev; };
struct qcom_pcie_cfg { bool firmware_managed; };
struct qcom_pcie { struct dw_pcie *pci; bool use_pm_opp; void *icc_mem,*icc_cpu; };
struct generic_pm_domain {
 int status,suspended_count,device_count,sd_count,state_idx,state_count;
 bool always_on,active_wakeup;
 struct { unsigned int rejected,usage,usage_s2idle; } states[1];
 struct { bool (*system_power_down_ok)(void *); } *gov;
 struct { int (*stop)(struct device *),(*start)(struct device *); } dev_ops;
 int domain;
};
struct gpd_link { struct generic_pm_domain *child,*parent; };
struct device { struct qcom_pcie *pcie; struct generic_pm_domain *pd;
 bool awake,out_band,runtime_suspended; };
static struct qcom_pcie_cfg cfg;
static struct device *current;
static int pm_suspend_target_state,opp,powered,off_requests,stops,deinits,inits,events;
static int poll_error,pme_error,opp_error,max_error,init_error,setup_error,start_error,wait_error;
static int poll_value,poll_ready,polls,warnings,delay_us,delay_ms;
static int seq,pme_seq,stop_seq,deinit_seq,opp_seq,off_seq,init_seq,update_seq;
static void *of_device_get_match_data(struct device *d) { return &cfg; }
static void *dev_get_drvdata(struct device *d) { return d->pcie; }
static bool dw_pcie_link_up(struct dw_pcie *p) { return p->link_up; }
static bool pci_host_common_d3cold_possible(void *bridge,bool *pme) {
 struct dw_pcie *p=bridge; *pme=p->pme_capable; return p->allow_d3;
}
static void pme_turn_off(struct dw_pcie_rp *pp) { assert(powered && opp); pme_seq=++seq; }
static int dw_pcie_pme_turn_off(struct dw_pcie *p) { pme_turn_off(&p->pp); return pme_error; }
static void dw_pcie_stop_link(struct dw_pcie *p) {
 assert(powered); p->link_up=false; stops++; stop_seq=++seq;
}
static void host_deinit(struct dw_pcie_rp *pp) {
 assert(powered); powered=0; deinits++; deinit_seq=++seq;
}
static int host_init(struct dw_pcie_rp *pp) {
 assert(!powered && opp && current->pd->status); inits++; init_seq=++seq;
 powered=!init_error; return init_error;
}
static int dw_pcie_setup_rc(struct dw_pcie_rp *pp) { assert(powered && opp); return setup_error; }
static int dw_pcie_start_link(struct dw_pcie *p) {
 assert(powered && opp); p->link_up=!start_error; return start_error;
}
static int dw_pcie_wait_for_link(struct dw_pcie *p) { return wait_error; }
static int dev_pm_opp_set_opp(struct device *d,void *v) {
 assert(!v && !powered && !d->pcie->pci->link_up && deinits);
 opp_seq=++seq; if (!opp_error) opp=0; return opp_error;
}
static int qcom_pcie_set_max_opp(struct device *d) { if (!max_error) opp=256; return max_error; }
static void qcom_pcie_enable_global_events(struct qcom_pcie *q) { assert(powered && !q->pci->suspended); events++; }
static void qcom_pcie_icc_opp_update(struct qcom_pcie *q) {
 assert(powered && opp && !q->pci->suspended); opp=128; update_seq=++seq;
}
static int icc_enable(void *v) { return 0; }
static int icc_disable(void *v) { return 0; }
static int icc_set_bw(void *v,int a,int b) { return 0; }
static struct generic_pm_domain *dev_to_genpd(struct device *d) { return d->pd; }
static bool device_awake_path(struct device *d) { return d->awake; }
static bool device_out_band_wakeup(struct device *d) { return d->out_band; }
static bool pm_runtime_status_suspended(struct device *d) { return d->runtime_suspended; }
static bool genpd_is_active_wakeup(struct generic_pm_domain *g) { return g->active_wakeup; }
static bool genpd_status_on_unlocked(struct generic_pm_domain *g) { return g->status!=0; }
static bool genpd_is_always_on(struct generic_pm_domain *g) { return g->always_on; }
static void genpd_lock(struct generic_pm_domain *g) {}
static void genpd_unlock(struct generic_pm_domain *g) {}
static void genpd_lock_nested(struct generic_pm_domain *g,unsigned int d) {}
static void genpd_sd_counter_dec(struct generic_pm_domain *g) { g->sd_count--; }
static int atomic_read(int *v) { return *v; }
static int genpd_stop_dev(struct generic_pm_domain *g,struct device *d) { assert(0); return 0; }
static int _genpd_power_off(struct generic_pm_domain *g,bool timed) {
 assert(!powered && !current->pcie->pci->link_up && !opp);
 assert(stop_seq<deinit_seq && deinit_seq<opp_seq); off_requests++; off_seq=++seq; return 0;
}
/* ACTUAL FUNCTIONS */
static void reset(struct device *d) {
 current=d; *d->pd=(struct generic_pm_domain){.status=1,.device_count=1,.state_count=1};
 struct dw_pcie *p=d->pcie->pci;
 p->suspended=false; p->link_up=true; p->allow_d3=p->pme_capable=false;
 p->pp.suspend_poweroff=true; p->pp.skip_l23_ready=p->pp.skip_pwrctrl_off=false;
 cfg.firmware_managed=false; pm_suspend_target_state=1; opp=128; powered=1;
 off_requests=stops=deinits=inits=events=seq=0;
 pme_seq=stop_seq=deinit_seq=opp_seq=off_seq=init_seq=update_seq=0;
 poll_error=pme_error=opp_error=max_error=init_error=setup_error=start_error=wait_error=0;
 poll_value=DW_PCIE_LTSSM_L2_IDLE; poll_ready=polls=warnings=delay_us=delay_ms=0;
}
static int suspend(struct device *d) { return genpd_finish_suspend(d,qcom_pcie_suspend_noirq,qcom_pcie_resume_noirq); }
int main(void) {
 struct host_ops ops={.pme_turn_off=pme_turn_off,.deinit=host_deinit,.init=host_init};
 struct dw_pcie p={0}; struct qcom_pcie q={.pci=&p,.use_pm_opp=true};
 struct generic_pm_domain g; struct device d={.pcie=&q,.pd=&g};
 p.dev=&d; p.pp.ops=&ops; p.pp.bridge=&p; int cases=0;
 for (int mode=0;mode<2;mode++) for (int pme=0;pme<2;pme++) for (int skip=0;skip<2;skip++) {
  reset(&d); pm_suspend_target_state=mode?PM_SUSPEND_MEM:1; p.pme_capable=pme; p.pp.skip_l23_ready=skip;
  assert(!suspend(&d)); assert(off_requests==1 && p.suspended && !powered && !opp);
  assert(p.pp.skip_pwrctrl_off==pme && pme_seq<stop_seq && opp_seq<off_seq);
  assert(polls==!skip && delay_ms==(skip?10:0) && delay_us==!skip && !warnings);
  /* genpd restores power before the driver's noirq resume callback. */
  g.status=1; assert(!qcom_pcie_resume_noirq(&d));
  assert(powered && p.link_up && !p.suspended && events==1 && opp==128);
  assert(off_seq<init_seq && init_seq<update_seq); cases++;
 }
 /* Unrelated SoCs retain live links; normal D3cold still deinitializes. */
 reset(&d); p.pp.suspend_poweroff=false; assert(!qcom_pcie_suspend_noirq(&d));
 assert(powered && p.link_up && !p.suspended && !opp_seq && !stops); cases++;
 reset(&d); p.pp.suspend_poweroff=false; p.allow_d3=true; assert(!suspend(&d)); assert(off_requests==1); cases++;
 reset(&d); p.link_up=false; assert(!suspend(&d)); assert(!pme_seq && off_requests==1); cases++;
 /* Existing DWC policy treats L2 timeout as non-fatal. */
 reset(&d); poll_value=0x12; poll_error=-ETIMEDOUT; assert(!suspend(&d));
 assert(off_requests==1 && warnings==1 && !poll_ready && polls==1 && delay_us==1); cases++;
 reset(&d); assert(!suspend(&d)); assert(poll_ready && !warnings && polls==1); cases++;
 reset(&d); poll_value=DW_PCIE_LTSSM_DETECT_WAIT; assert(!suspend(&d));
 assert(poll_ready && !warnings && off_requests==1); cases++;
 reset(&d); ops.pme_turn_off=NULL; pme_error=-ENOMEM; assert(suspend(&d)==-ENOMEM);
 assert(powered && p.link_up && !p.suspended && !stops && !opp_seq && !off_requests);
 ops.pme_turn_off=pme_turn_off; cases++;
 /* Failed release must restore the host, without a genpd power-off. */
 reset(&d); opp_error=-EIO; assert(suspend(&d)==-EIO);
 assert(powered && p.link_up && !p.suspended && inits==1 && !off_requests && !g.suspended_count); cases++;
 for (int stage=0;stage<5;stage++) {
  reset(&d); assert(!suspend(&d)); g.status=1;
  int *errors[]={&max_error,&init_error,&setup_error,&start_error,&wait_error};
  *errors[stage]=stage==4?-ETIMEDOUT:-EIO;
  assert(qcom_pcie_resume_noirq(&d)==*errors[stage]);
  assert(p.suspended && !powered && !events && !update_seq);
  assert(inits==(stage!=0) && deinits==(stage>=2?2:1));
  /* Existing QCOM behavior retains max OPP on a rebuild failure. */
  assert(opp==(stage==0?0:256));
  *errors[stage]=0; assert(!qcom_pcie_resume_noirq(&d));
  assert(powered && p.link_up && !p.suspended && opp==128); cases++;
 }
 reset(&d); opp_error=-EIO; init_error=-ENODEV; assert(suspend(&d)==-EIO);
 assert(p.suspended && !powered && !off_requests && !g.suspended_count);
 opp_error=init_error=0; assert(!qcom_pcie_resume_noirq(&d)); cases++;
 reset(&d); cfg.firmware_managed=true; assert(!qcom_pcie_suspend_noirq(&d));
 assert(!stops && !opp_seq && powered); cases++;
 reset(&d); d.pcie=NULL; assert(!qcom_pcie_suspend_noirq(&d)); assert(!stops); cases++;
 printf("PCIe poweroff: %d actual C ordering/failure/retry cases passed\n",cases);
}
