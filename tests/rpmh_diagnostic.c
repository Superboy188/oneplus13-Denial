/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define xchg(p,v) ({__typeof__(*(p)) old=*(p);*(p)=(v);old;})
#define PM_SUSPEND_PREPARE 1
#define PM_POST_SUSPEND 2
#define GENPD_NOTIFY_PRE_OFF 3
#define NOTIFY_OK 0
#define NOTIFY_BAD 1
#define SYSTEM_SUSPEND 4
#define container_of(p,t,m) ((t *)(p))
struct notifier_block {int unused;};
struct rsc_drv {struct notifier_block genpd_nb;const char *name;int client;};
static bool flush_only_once,flush_only_active;
static unsigned flush_only_sequence;
static int busy,error,calls,gates,system_state=SYSTEM_SUSPEND;
static bool rpmh_rsc_ctrlr_is_busy(struct rsc_drv *d){return busy;}
static int rpmh_flush(int *c){calls++;return error;}
#define trace_rpmh_flush_gate(n,seq,ret,frozen) do { assert(frozen); gates++; } while (0)
/* ACTUAL FUNCTIONS */
int main(void){
 struct rsc_drv d={.name="test"};
 assert(!rpmh_rsc_diagnostic_seq());
 assert(rpmh_rsc_pd_callback(&d.genpd_nb,GENPD_NOTIFY_PRE_OFF,NULL)==NOTIFY_OK);
 assert(calls==1 && !gates);
 flush_only_once=true;
 assert(rpmh_diagnostic_pm(NULL,PM_SUSPEND_PREPARE,NULL)==NOTIFY_OK);
 assert(!flush_only_once && flush_only_active && rpmh_rsc_diagnostic_seq()==1);
 for(int i=0;i<3;i++)assert(rpmh_rsc_pd_callback(&d.genpd_nb,GENPD_NOTIFY_PRE_OFF,NULL)==NOTIFY_BAD);
 assert(calls==4 && gates==3 && flush_only_active);
 busy=1;assert(rpmh_rsc_pd_callback(&d.genpd_nb,GENPD_NOTIFY_PRE_OFF,NULL)==NOTIFY_BAD);
 assert(calls==4);busy=0;error=-110;
 assert(rpmh_rsc_pd_callback(&d.genpd_nb,GENPD_NOTIFY_PRE_OFF,NULL)==NOTIFY_BAD);
 assert(rpmh_rsc_pd_callback(&d.genpd_nb,99,NULL)==NOTIFY_OK);
 rpmh_diagnostic_pm(NULL,PM_POST_SUSPEND,NULL);
 assert(!flush_only_active && !rpmh_rsc_diagnostic_seq());error=0;
 assert(rpmh_rsc_pd_callback(&d.genpd_nb,GENPD_NOTIFY_PRE_OFF,NULL)==NOTIFY_OK);
 rpmh_diagnostic_pm(NULL,PM_SUSPEND_PREPARE,NULL);assert(!flush_only_active);
 flush_only_once=true;rpmh_diagnostic_pm(NULL,PM_SUSPEND_PREPARE,NULL);
 assert(rpmh_rsc_diagnostic_seq()==2);
 rpmh_diagnostic_pm(NULL,PM_POST_SUSPEND,NULL);assert(!flush_only_active);
 puts("RPMh actual C diagnostic: default/consume/repeated veto/busy/flush error/resume/rearm PASS");
}
