# SPDX-License-Identifier: GPL-2.0-only
"""Run patched kernel functions, including live-link and submission failures."""
import importlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/oneplus13'))
extract = importlib.import_module('check-display').extract_function
retention = importlib.import_module('check-pmcb-retention')


def patched(path, patch_name, folder='original'):
    original = ROOT / 'out/port74/native39/validation' / folder / path
    if not original.is_file():
        raise unittest.SkipTest('native39 preserved kernel input unavailable')
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / path
        file.parent.mkdir(parents=True)
        file.write_bytes(original.read_bytes())
        subprocess.run(['git', 'apply', '--include=' + path, str(
            ROOT / 'devices/oneplus13/kernel-patches-7.4' / patch_name)],
            cwd=tmp, check=True, capture_output=True, env={
                **os.environ, 'GIT_CEILING_DIRECTORIES': str(Path(tmp).parent)})
        return file.read_text()


class Native39FaultTests(unittest.TestCase):
    def compile_run(self, source):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'faults'
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror',
                            '-fsanitize=undefined', '-fno-sanitize-recover=all',
                            '-x', 'c', '-', '-o', str(exe)], input=source,
                           text=True, check=True, capture_output=True)
            subprocess.run([exe], check=True, timeout=10)

    def test_bandwidth_event_thread_and_suspend_drain(self):
        code = patched('drivers/pci/pcie/bwctrl.c',
                       '65-pcie-bandwidth-host-notify.patch', 'event-original')
        funcs = chr(10).join(extract(code, sig) for sig in (
            'static void pcie_bwnotif_host_update(',
            'static irqreturn_t pcie_bwnotif_irq_thread(',
            'static irqreturn_t pcie_bwnotif_irq(',
            'static int pcie_bwnotif_suspend(',
            'static int pcie_bwnotif_resume('))
        qcom = patched('drivers/pci/controller/dwc/pcie-qcom.c',
                       '65-pcie-bandwidth-host-notify.patch', 'event-original')
        sig = 'static void qcom_pcie_link_bandwidth_changed('
        funcs += chr(10) + extract(qcom[qcom.rindex(sig):], sig)
        self.compile_run(r'''
#include <assert.h>
#include <stdbool.h>
typedef unsigned short u16;
typedef int irqreturn_t;
#define IRQ_NONE 0
#define IRQ_HANDLED 1
#define IRQ_WAKE_THREAD 2
#define PCI_EXP_LNKSTA 1
#define PCI_EXP_LNKSTA_LBMS 2
#define PCI_EXP_LNKSTA_LABS 4
#define PCI_LINK_LBMS_SEEN 1
#define PCIBIOS_SUCCESSFUL 0
#define PCIE_BWCTRL_IRQ 1
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
struct pci_bus { int unused; };
struct pcie_bwctrl_data { bool suspended; };
struct pci_dev { struct pci_bus *bus, *subordinate; unsigned long priv_flags;
 struct pcie_bwctrl_data *link_bwctrl; };
struct device { struct device *parent; void *data; };
struct pci_host_bridge { struct device dev; struct pci_bus *bus;
 void (*link_bandwidth_changed)(struct pci_host_bridge *,struct pci_dev *); };
struct pcie_device { struct pci_dev *port; int irq; };
struct qcom_pcie { int reset_lock; };
static struct pci_host_bridge host;
static int config_error,link_status,clears,speeds,updates,disabled,syncs;
static bool sleepable;
static struct pci_host_bridge *pci_find_host_bridge(struct pci_bus *b) { return &host; }
static void *dev_get_drvdata(struct device *d) { return d->data; }
static void mutex_lock(int *p) { assert(sleepable); (*p)++; }
static void mutex_unlock(int *p) { (*p)--; }
static void qcom_pcie_icc_opp_update(struct qcom_pcie *p) {
 assert(sleepable && p->reset_lock==1); updates++;
}
static int pcie_capability_read_word(struct pci_dev *p,int r,u16 *v) {
 *v=link_status; return config_error;
}
static void pcie_capability_write_word(struct pci_dev *p,int r,u16 v) {
 assert(v==(link_status & 6)); clears++;
}
static void set_bit(int bit,unsigned long *p) { *p|=1UL<<bit; }
static void pcie_update_link_speed(struct pci_bus *b,int reason) { speeds++; }
static void pcie_bwnotif_disable(struct pci_dev *p) { disabled=1; }
static void synchronize_irq(int irq) { assert(disabled); syncs++; }
static void pcie_bwnotif_enable(struct pcie_device *p) { disabled=0; }
''' + funcs + r'''
int main(void) {
 struct pci_bus root={0},downstream={0};
 struct pcie_bwctrl_data data={0};
 struct pci_dev port={.bus=&root,.link_bwctrl=&data}; struct pcie_device srv={.port=&port};
 struct qcom_pcie p={0}; struct device parent={.data=&p};
 host.dev.parent=&parent; host.bus=&root;
 host.link_bandwidth_changed=qcom_pcie_link_bandwidth_changed;
 config_error=-5; assert(pcie_bwnotif_irq(0,&srv)==IRQ_NONE && !updates);
 config_error=0; assert(pcie_bwnotif_irq(0,&srv)==IRQ_NONE);
 link_status=PCI_EXP_LNKSTA_LBMS;
 assert(pcie_bwnotif_irq(0,&srv)==IRQ_WAKE_THREAD);
 assert(clears==1 && speeds==1 && !updates);
 sleepable=true; assert(pcie_bwnotif_irq_thread(0,&srv)==IRQ_HANDLED && updates==1);
 sleepable=false; link_status=PCI_EXP_LNKSTA_LABS;
 assert(pcie_bwnotif_irq(0,&srv)==IRQ_WAKE_THREAD);
 sleepable=true; pcie_bwnotif_irq_thread(0,&srv); assert(updates==2);
 port.bus=&downstream; pcie_bwnotif_irq_thread(0,&srv); assert(updates==2);
 port.bus=&root; assert(!pcie_bwnotif_suspend(&srv) && syncs==1);
 assert(data.suspended);
 /* A shared PME/AER vector must not dispatch an update after suspend. */
 assert(pcie_bwnotif_irq(0,&srv)==IRQ_NONE && updates==2);
 assert(!pcie_bwnotif_resume(&srv) && !disabled && updates==3);
 assert(!data.suspended);
 host.link_bandwidth_changed=0; sleepable=false;
 assert(pcie_bwnotif_irq(0,&srv)==IRQ_HANDLED);
 assert(updates==3 && !p.reset_lock); return 0;
}
''')

    def test_pcie_live_link_keeps_opp_and_stopped_link_unwinds(self):
        code = patched('drivers/pci/controller/dwc/pcie-qcom.c',
                       '63-pcie-qcom-retain-live-opp.patch')
        fn = extract(code, 'static int qcom_pcie_suspend_noirq(')
        self.compile_run(r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#define PM_SUSPEND_MEM 3
#define kBps_to_icc(x) (x)
#define dev_err(...) do {} while (0)
#define pm_pr_dbg(...) do {} while (0)
struct dw_pcie { bool suspended; };
struct qcom_pcie { struct dw_pcie *pci; bool use_pm_opp; void *icc_mem, *icc_cpu; };
struct device { struct qcom_pcie *pcie; };
struct qcom_pcie_cfg { bool firmware_managed; };
static struct qcom_pcie_cfg cfg;
static int pm_suspend_target_state, dw_error, opp_error, bw_error;
static int dw_calls, opp_calls, resumes, disables, bw_calls;
static const void *of_device_get_match_data(struct device *d) { return &cfg; }
static void *dev_get_drvdata(struct device *d) { return d->pcie; }
static int dw_pcie_suspend_noirq(struct dw_pcie *p) { dw_calls++; return dw_error; }
static int dev_pm_opp_set_opp(struct device *d, void *opp) {
 assert(!opp); opp_calls++; return opp_error;
}
static int qcom_pcie_resume_noirq(struct device *d) { resumes++; return -16; }
static int icc_disable(void *p) { disables++; return 0; }
static int icc_set_bw(void *p, int a, int b) {
 assert(a==0 && b==1); bw_calls++; return bw_error;
}
''' + fn + r'''
int main(void) {
 struct dw_pcie dw={0}; struct qcom_pcie p={.pci=&dw,.use_pm_opp=true};
 struct device dev={&p};
 for (int state=0;state<=PM_SUSPEND_MEM;state++) {
  pm_suspend_target_state=state;
  assert(!qcom_pcie_suspend_noirq(&dev));
  assert(!opp_calls && !disables && !bw_calls && !resumes);
 }
 dw.suspended=true; assert(!qcom_pcie_suspend_noirq(&dev) && opp_calls==1);
 opp_error=-5; assert(qcom_pcie_suspend_noirq(&dev)==-5 && resumes==1);
 opp_error=-110; assert(qcom_pcie_suspend_noirq(&dev)==-110 && resumes==2);
 dw_error=-16; int old=opp_calls;
 assert(qcom_pcie_suspend_noirq(&dev)==-16 && opp_calls==old && resumes==2);
 dw_error=0; cfg.firmware_managed=true; old=dw_calls;
 assert(!qcom_pcie_suspend_noirq(&dev) && dw_calls==old);
 cfg.firmware_managed=false; dev.pcie=0;
 assert(!qcom_pcie_suspend_noirq(&dev) && dw_calls==old);
 dev.pcie=&p; p.use_pm_opp=false; p.icc_mem=&p; dw.suspended=false;
 pm_suspend_target_state=0;
 assert(!qcom_pcie_suspend_noirq(&dev) && bw_calls==1 && disables==1);
 pm_suspend_target_state=PM_SUSPEND_MEM;
 assert(!qcom_pcie_suspend_noirq(&dev) && bw_calls==2 && disables==1);
 bw_error=-5; assert(qcom_pcie_suspend_noirq(&dev)==-5 && disables==1);
 return 0;
}
''')

    def test_opp_update_uses_negotiated_width_and_ignores_down_link(self):
        code = patched('drivers/pci/controller/dwc/pcie-qcom.c',
                       '63-pcie-qcom-retain-live-opp.patch')
        fn = extract(code, 'static void qcom_pcie_icc_opp_update(')
        self.compile_run(r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
typedef unsigned u32;
#define PCI_CAP_ID_EXP 0
#define PCI_EXP_LNKSTA 0
#define PCI_EXP_LNKSTA_DLLLA 0x2000
#define PCI_EXP_LNKSTA_CLS 15
#define PCI_EXP_LNKSTA_NLW 0x3f0
#define FIELD_GET(mask,v) (((v)&(mask))/((mask)&-(mask)))
#define KILO 1000
#define IS_ERR(p) ((intptr_t)(p)<0)
#define pm_pr_dbg(...) do {} while(0)
#define dev_err(...) do {} while(0)
#define QCOM_PCIE_LINK_SPEED_TO_BW(x) ((x)*1000)
struct device {};
struct dw_pcie { struct device *dev; void *dbi_base; };
struct qcom_pcie { struct dw_pcie *pci; void *icc_mem; bool use_pm_opp; };
struct dev_pm_opp { unsigned long freq; unsigned level,peak; };
struct dev_pm_opp_key { unsigned long freq; unsigned level,bw; };
static struct dev_pm_opp table[]={{8000000,3,984500},{16000000,3,1969000}};
static unsigned status,sets,last_peak;
static bool levels=true;
static u32 dw_pcie_find_capability(struct dw_pcie *p,int cap) { return 0; }
static u32 readw(void *p) { return status; }
static int pcie_get_link_speed(int s) { return s; }
static int pcie_dev_speed_mbps(int s) { return s==3 ? 8000 : -22; }
static int icc_set_bw(void *p,int a,int b) { assert(0); return 0; }
static struct dev_pm_opp *dev_pm_opp_find_level_exact(struct device *d,unsigned s) {
 return levels ? &table[0] : (void *)(intptr_t)-22;
}
static struct dev_pm_opp *dev_pm_opp_find_freq_exact(struct device *d,unsigned long f,bool a) {
 for(unsigned i=0;i<2;i++) if(table[i].freq==f) return &table[i];
 return (void *)(intptr_t)-22;
}
static struct dev_pm_opp *dev_pm_opp_find_key_exact(struct device *d,struct dev_pm_opp_key *k,bool a) {
 assert(k->level==3 && !k->bw); return dev_pm_opp_find_freq_exact(d,k->freq,a);
}
static void dev_pm_opp_put(struct dev_pm_opp *o) {}
static int dev_pm_opp_set_opp(struct device *d,struct dev_pm_opp *o) {
 sets++; last_peak=o->peak; return 0;
}
''' + fn + r'''
int main(void) {
 struct dw_pcie dw={0}; struct qcom_pcie p={.pci=&dw,.use_pm_opp=true};
 status=0x2000 | (2<<4) | 3; qcom_pcie_icc_opp_update(&p);
 assert(sets==1 && last_peak==1969000);
 status=0x2000 | (1<<4) | 3; qcom_pcie_icc_opp_update(&p);
 assert(sets==2 && last_peak==984500);
 levels=false; qcom_pcie_icc_opp_update(&p); assert(sets==3 && last_peak==984500);
 status=0x2000 | (4<<4) | 3; qcom_pcie_icc_opp_update(&p); assert(sets==3);
 status=0; qcom_pcie_icc_opp_update(&p); assert(sets==3);
 return 0;
}
''')

    def test_sync_state_reports_errors_and_continues_other_nodes(self):
        code = patched('drivers/interconnect/core.c', '64-icc-sync-state-errors.patch')
        fn = extract(code, 'void icc_sync_state(')
        self.compile_run(r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
struct device {};
struct list_head { void *first, *next; };
struct icc_node { unsigned init_avg,init_peak,id; const char *name; struct list_head node_list; };
struct icc_provider { struct device *dev; struct list_head nodes,provider_list; int (*set)(struct icc_node *,struct icc_node *); };
static struct list_head icc_providers;
static int providers_count=2,icc_lock,icc_bw_lock;
static bool synced_state;
static int sets,aggregates,errors;
#define list_for_each_entry(p,h,m) for(p=(h)->first;p;p=p->m.next)
#define dev_dbg(...) do {} while (0)
#define dev_err(d,fmt,name,id,err) do { assert(id==1 && err==-5); errors++; } while (0)
static void mutex_lock(int *p) { (*p)++; }
static void mutex_unlock(int *p) { (*p)--; }
static void aggregate_requests(struct icc_node *n) {
 assert(!n->init_avg && !n->init_peak); aggregates++;
}
static int set(struct icc_node *a,struct icc_node *b) {
 assert(a==b); sets++; return a->id==1 ? -5 : 0;
}
''' + fn + r'''
int main(void) {
 struct icc_node c={.id=3}, b={.id=2,.init_peak=99}, a={.id=1,.init_avg=88};
 struct icc_provider p={.set=set};
 a.node_list.next=&b; b.node_list.next=&c;
 p.nodes.first=&a; icc_providers.first=&p;
 icc_sync_state(0); assert(!sets && !synced_state && a.init_avg==88);
 icc_sync_state(0);
 assert(synced_state && sets==2 && aggregates==2 && errors==1);
 assert(!icc_lock && !icc_bw_lock && !a.init_avg && !b.init_peak);
 return 0;
}
''')

    def test_retention_gate_rejects_corruption_and_missing_callbacks(self):
        good = (b'boot log\nPMCB enter pcie-qcom 1c08000.pcie '
                b'qcom_pcie_suspend_noirq noirq event=2\n'
                b'PMCB exit pcie-qcom 1c08000.pcie error=0\n')
        self.assertTrue(retention.check(good)['pass_integrity'])
        module = (b'PMCB enter sound pcmC0D2c do_pcm_suspend [snd_pcm] type  event=2\n'
                  b'PMCB exit  WCD Capture error=0\n')
        self.assertTrue(retention.check(module)['pass_integrity'])
        for damaged in (b'', b'PMCB nonsense\n', good.replace(b'error=0', b'errOr=0'),
                        good + b'\0', good.replace(b'enter', b'en\0er'),
                        good.splitlines()[1] + b'\n'):
            with self.subTest(damaged=damaged):
                self.assertFalse(retention.check(damaged)['pass_integrity'])
