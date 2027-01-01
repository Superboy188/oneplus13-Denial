/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual kernel function bodies are inserted by check-rpmh-rsc.py. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
typedef uint32_t u32;
typedef int irqreturn_t;
#define IRQ_HANDLED 1
#define USEC_PER_SEC 1000000
#define MAX_TCS_SLOTS 64
#define MAX_TCS_NR 8
#define SLEEP_TCS 0
#define WAKE_TCS 1
#define ACTIVE_TCS 2
#define RPMH_ACTIVE_ONLY_STATE 2
#define RSC_DRV_CMD_ENABLE 0
#define RSC_DRV_CONTROL 1
#define RSC_DRV_IRQ_ENABLE 2
#define RSC_DRV_IRQ_STATUS 3
#define RSC_DRV_IRQ_CLEAR 4
#define RSC_DRV_CMD_RESP_DATA 5
#define TCS_AMC_MODE_ENABLE (1U<<16)
#define TCS_AMC_MODE_TRIGGER (1U<<24)
#define BITS_PER_TYPE(t) ((int)sizeof(t)*8)
#define BIT(n) (1UL<<(n))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define pr_err(...) ((void)0)
#define WARN_ON(x) (x)
#define might_sleep() ((void)0)
#define IS_ERR(x) false
#define PTR_ERR(x) (-EINVAL)
struct tcs_cmd {u32 addr,data;};
struct tcs_request {int state;bool is_read;struct tcs_cmd *cmds;};
struct rsc_drv;
struct tcs_group {struct rsc_drv *drv;int type,offset,num_tcs;const struct tcs_request *req[3];unsigned long slots[1];};
struct rsc_drv {const char *name;int regs[6],lock,tcs_wait,tcs_error;u32 *tcs_base;struct tcs_group tcs[3];unsigned long tcs_in_use[1];struct {bool dirty;int cache_lock;} client;};
static u32 hw[8][6], irqhw[6];
static int writes,fail_at,fail_from,triggered,buffered,done,done_error,wakes;
static int chosen=0;
static u32 *tcs_reg_addr(const struct rsc_drv *d,int reg,int id){return &hw[id][reg];}
static void writel(u32 value,u32 *p){writes++;if(writes==fail_at || (fail_from && writes>=fail_from))*p=value^1;else *p=value;}
static u32 readl(const u32 *p){return *p;}
#define readl_relaxed readl
#define writel_relaxed(v,p) (*(p)=(v))
static void udelay(unsigned n){}
static void write_tcs_reg(const struct rsc_drv *d,int reg,int id,u32 value){hw[id][reg]=value;if(reg==RSC_DRV_CONTROL && value&TCS_AMC_MODE_TRIGGER)triggered++;}
static u32 read_tcs_reg(const struct rsc_drv *d,int reg,int id){return hw[id][reg];}
static bool bitmap_empty(const unsigned long *p,unsigned n){return !*p;}
static void bitmap_zero(unsigned long *p,unsigned n){*p=0;}
static void set_bit(int i,unsigned long *p){*p|=BIT(i);}
static void clear_bit(int i,unsigned long *p){*p&=~BIT(i);}
#define for_each_set_bit(i,p,max) for((i)=0;(i)<(max);(i)++) if(*(p)&BIT(i))
static void spin_lock_irq(int *p){}
static void spin_unlock_irq(int *p){}
static void spin_lock(int *p){}
static void spin_unlock(int *p){}
static void wake_up(int *p){wakes++;}
#define wait_event_lock_irq(w,condition,lock) assert(condition)
static int claim_tcs_for_req(struct rsc_drv *d,struct tcs_group *g,const struct tcs_request *r){return chosen;}
static struct tcs_group *get_tcs_for_msg(struct rsc_drv *d,const struct tcs_request *r){return &d->tcs[d->tcs[ACTIVE_TCS].num_tcs?ACTIVE_TCS:WAKE_TCS];}
static const struct tcs_request *get_req_from_tcs(struct rsc_drv *d,int id){return get_tcs_for_msg(d,NULL)->req[0];}
static void enable_tcs_irq(struct rsc_drv *d,int id,bool on){if(on)irqhw[RSC_DRV_IRQ_ENABLE]|=BIT(id);else irqhw[RSC_DRV_IRQ_ENABLE]&=~BIT(id);}
static void __tcs_buffer_write(struct rsc_drv *d,int id,int cmd,const struct tcs_request *r){buffered++;hw[id][RSC_DRV_CMD_ENABLE]=1;}
#define trace_rpmh_tx_done(...) ((void)0)
static void rpmh_tx_done(const struct tcs_request *r,int error){done++;done_error=error;}
/* ACTUAL FUNCTIONS */
static struct rsc_drv reset(bool borrowed){
 struct rsc_drv d={.name="offline",.tcs_base=irqhw};
 memset(hw,0,sizeof(hw));memset(irqhw,0,sizeof(irqhw));
 writes=fail_at=fail_from=triggered=buffered=done=done_error=wakes=0;
 for(int i=0;i<6;i++)d.regs[i]=i;
 for(int i=0;i<3;i++){d.tcs[i].type=i;d.tcs[i].num_tcs=2;d.tcs[i].slots[0]=15;}
 if(borrowed)d.tcs[ACTIVE_TCS].num_tcs=0;
 return d;
}
int main(void){
 struct tcs_cmd cmd={1,1};struct tcs_request msg={RPMH_ACTIVE_ONLY_STATE,false,&cmd};
 for(int n=0;n<5;n++){
  struct rsc_drv d=reset(false);d.tcs[SLEEP_TCS].offset=0;d.tcs[WAKE_TCS].offset=2;
  fail_at=n;
  int r=rpmh_rsc_invalidate(&d);
  assert(r==(n?-ETIMEDOUT:0));
  assert(writes==(n?n:4));
  assert(d.tcs[SLEEP_TCS].slots[0]==(n && n<=2?15:0));
  assert(d.tcs[WAKE_TCS].slots[0]==(n?15:0));
  fail_at=0;assert(!rpmh_rsc_invalidate(&d));
  assert(!d.tcs[SLEEP_TCS].slots[0] && !d.tcs[WAKE_TCS].slots[0]);
 }
 for(int borrowed=0;borrowed<2;borrowed++){
  for(int fault=0;fault<=(borrowed?4:3);fault++){
   struct rsc_drv d=reset(borrowed);fail_at=fault;
   int r=rpmh_rsc_send_data(&d,&msg);
   struct tcs_group *g=get_tcs_for_msg(&d,&msg);
   assert(r==(fault?-ETIMEDOUT:0));
   assert(triggered==(fault?0:1));
   assert(g->req[0]==(fault?NULL:&msg));
   assert(d.tcs_in_use[0]==(fault?0:1));
   assert(!d.tcs_error && !done);
   assert(d.client.dirty==!!borrowed);
  }
  struct rsc_drv d=reset(borrowed);fail_from=1;
  assert(rpmh_rsc_send_data(&d,&msg)==-ETIMEDOUT);
  assert(d.tcs_error==-ETIMEDOUT && d.tcs_in_use[0] && !get_tcs_for_msg(&d,&msg)->req[0]);
  int w=writes;
  assert(rpmh_rsc_send_data(&d,&msg)==-ETIMEDOUT && writes==w);
  assert(rpmh_rsc_invalidate(&d)==-ETIMEDOUT && writes==w);
  for(int fault=0;fault<=2;fault++){
   d=reset(borrowed);assert(!rpmh_rsc_send_data(&d,&msg));
   writes=0;fail_at=fault;irqhw[RSC_DRV_IRQ_STATUS]=1;
   assert(tcs_tx_done(0,&d)==IRQ_HANDLED);
   assert(done==1 && done_error==(fault?-ETIMEDOUT:0));
   assert(!get_tcs_for_msg(&d,&msg)->req[0]);
   assert(d.tcs_error==(fault?-ETIMEDOUT:0));
   assert(d.tcs_in_use[0]==(fault?1:0));
  }
 }
 puts("RSC actual C: invalidate all positions/retry, active and borrowed setup/rollback/sticky failure/IRQ completion PASS");
}
