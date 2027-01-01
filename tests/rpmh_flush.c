/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <errno.h>
#define SYSTEM_SUSPEND 1
#define RPMH_SLEEP_STATE 0
#define RPMH_WAKE_ONLY_STATE 2
struct rsc_drv {const char *name;};
struct cache_req {unsigned int addr,sleep_val,wake_val;};
struct rpmh_ctrlr {bool dirty; int cache_lock;struct cache_req *cache; unsigned diagnostic_seq; int diagnostic_result;};
static struct rsc_drv drv={"test"};
static int busy,batch_error,send_error,send_at,sends,invalidates,unlocks,wakeup,begins,ends,result,invalidate_error;
static unsigned diagnostic;
#define trace_rpmh_cache_entry_enabled() false
#define trace_rpmh_cache_entry(...) ((void)0)
static unsigned rpmh_rsc_diagnostic_seq(void){return diagnostic;}
static int system_state=SYSTEM_SUSPEND;
#define ctrlr_to_drv(c) (&drv)
#define lockdep_assert_irqs_disabled() ((void)0)
#define pr_debug(...) ((void)0)
#define list_for_each_entry(p,head,field) for(p=*(head);p;p=NULL)
static int spin_trylock(int *l){return !busy;}
static void spin_unlock(int *l){unlocks++;}
static int rpmh_rsc_invalidate(struct rsc_drv *d){invalidates++;return invalidate_error;}
static int flush_batch(struct rpmh_ctrlr *c){return batch_error;}
static int is_req_valid(struct cache_req *p){return p->sleep_val!=p->wake_val;}
static int send_single(struct rpmh_ctrlr *c,int state,unsigned int addr,unsigned int data){sends++;return sends==send_at?send_error:0;}
static void rpmh_rsc_write_next_wakeup(struct rsc_drv *d){wakeup++;}
static void trace_rpmh_flush_result(const char *name,int ret,bool begin,bool frozen){assert(frozen);if(begin)begins++;else{ends++;result=ret;}}
/* ACTUAL FUNCTION */
int main(void){
 for(int scenario=0;scenario<10;scenario++){
  struct cache_req req={1,0,1};struct rpmh_ctrlr c={.dirty=true,.cache=&req};
  busy=batch_error=send_error=send_at=sends=invalidates=unlocks=wakeup=begins=ends=result=0;
  invalidate_error=0;diagnostic=0;
  if(scenario==0)busy=1;
  if(scenario==1)c.dirty=false;
  if(scenario==2)batch_error=-ENOMEM;
  if(scenario==3){send_at=1;send_error=-EIO;}
  if(scenario==4){send_at=2;send_error=-EIO;}
  if(scenario==5)req.sleep_val=req.wake_val;
  if(scenario==7)invalidate_error=-ETIMEDOUT;
  if(scenario==8){diagnostic=1;c.dirty=false;}
  if(scenario==9){diagnostic=1;c.diagnostic_seq=1;c.diagnostic_result=-ETIMEDOUT;}
  int ret=rpmh_flush(&c);
  assert(begins==1 && ends==1 && result==ret);
  assert(unlocks==(scenario!=0));
  if(scenario==0)assert(ret==-EBUSY && !invalidates && c.dirty);
  if(scenario==1)assert(!ret && !invalidates && wakeup==1);
  if(scenario==2)assert(ret==-ENOMEM && !sends && c.dirty && !wakeup);
  if(scenario==3 || scenario==4)assert(ret==-EIO && sends==scenario-2 && c.dirty && !wakeup);
  if(scenario==5 || scenario==6)assert(!ret && !c.dirty && wakeup==1 && sends==(scenario==6?2:0));
  if(scenario==7)assert(ret==-ETIMEDOUT && c.dirty && !sends && !wakeup);
  if(scenario==8)assert(!ret && !c.dirty && invalidates==1 && sends==2 && c.diagnostic_seq==1);
  if(scenario==9)assert(ret==-ETIMEDOUT && !invalidates && !sends && c.dirty);
 }
 puts("RPMh actual C: 10 cases PASS, including invalidation failure and diagnostic latch");
}
