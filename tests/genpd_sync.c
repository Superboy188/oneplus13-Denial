/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <errno.h>
#define GENPD_STATE_OFF 0
#define GENPD_STATE_ON 1
#define IS_ERR(p) (!(p))
#define dev_dbg(...) do {} while (0)
#define pr_err_ratelimited(...) do { reports++; } while (0)
struct list_head { struct list_head *next, *prev; };
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define list_entry(p,t,m) container_of(p,t,m)
#define list_for_each_entry(p,h,m) \
 for (p=list_entry((h)->next,__typeof__(*p),m); &p->m!=(h); \
      p=list_entry(p->m.next,__typeof__(*p),m))
#define list_for_each_entry_continue_reverse(p,h,m) \
 for (p=list_entry(p->m.prev,__typeof__(*p),m); &p->m!=(h); \
      p=list_entry(p->m.prev,__typeof__(*p),m))
struct device;
struct generic_pm_domain {
 struct list_head child_links;
 int status, sd_count, suspended_count, device_count, lock;
 int error, power_ons, power_offs;
 bool irq_safe, active_wakeup;
 const char *name;
 struct { int (*stop)(struct device *), (*start)(struct device *); } dev_ops;
};
struct gpd_link { struct generic_pm_domain *parent; struct list_head child_node; };
struct device { struct generic_pm_domain *domain; bool awake, out_band, runtime_suspended; };
static int starts, callbacks, reports, locks, max_depth, start_error, callback_error;
static struct generic_pm_domain *dev_to_genpd(struct device *d) {return d->domain;}
static struct generic_pm_domain *dev_to_genpd_safe(struct device *d) {return d->domain;}
static bool genpd_status_on_unlocked(struct generic_pm_domain *g) {return g->status==GENPD_STATE_ON;}
static bool genpd_is_irq_safe(struct generic_pm_domain *g) {return g->irq_safe;}
static bool genpd_is_active_wakeup(struct generic_pm_domain *g) {return g->active_wakeup;}
static bool device_awake_path(struct device *d) {return d->awake;}
static bool device_out_band_wakeup(struct device *d) {return d->out_band;}
static bool pm_runtime_status_suspended(struct device *d) {return d->runtime_suspended;}
static void genpd_sd_counter_inc(struct generic_pm_domain *g) {g->sd_count++;}
static void genpd_sd_counter_dec(struct generic_pm_domain *g) {assert(g->sd_count>0);g->sd_count--;}
static void genpd_lock_nested(struct generic_pm_domain *g,int depth) {
 assert(!g->lock);g->lock=1;locks++; if(depth>max_depth)max_depth=depth;
}
static void genpd_lock(struct generic_pm_domain *g) {genpd_lock_nested(g,0);}
static void genpd_unlock(struct generic_pm_domain *g) {assert(g->lock==1);g->lock=0;locks--;}
static int _genpd_power_on(struct generic_pm_domain *g,bool timed) {
 assert(!timed);g->power_ons++;return g->error;
}
/* Provider rollback model: the production synchronous power-off is unchanged. */
static void genpd_sync_power_off(struct generic_pm_domain *g,bool use_lock,unsigned int depth) {
 if(g->sd_count || g->suspended_count!=g->device_count || !g->status)return;
 g->status=GENPD_STATE_OFF;g->power_offs++;
 struct gpd_link *l;
 list_for_each_entry(l,&g->child_links,child_node) {
  genpd_sd_counter_dec(l->parent);
  if(use_lock)genpd_lock_nested(l->parent,depth+1);
  genpd_sync_power_off(l->parent,use_lock,depth+1);
  if(use_lock)genpd_unlock(l->parent);
 }
}
static int genpd_start_dev(struct generic_pm_domain *g,struct device *d) {
 assert(g->status==GENPD_STATE_ON && !g->lock);starts++;return start_error;
}
static int start(struct device *d) {return 0;}
static int stop(struct device *d) {return 0;}
static int resume(struct device *d) {
 assert(d->domain->status==GENPD_STATE_ON && !d->domain->lock);callbacks++;return callback_error;
}
static void init(struct generic_pm_domain *g) {
 *g=(struct generic_pm_domain){.device_count=1,.suspended_count=1,.name="fake"};
 g->child_links.next=g->child_links.prev=&g->child_links;
 g->dev_ops.start=start;g->dev_ops.stop=stop;
}
static void link_parent(struct generic_pm_domain *g,struct gpd_link *l,struct generic_pm_domain *p) {
 l->parent=p;l->child_node.prev=g->child_links.prev;l->child_node.next=&g->child_links;
 g->child_links.prev->next=&l->child_node;g->child_links.prev=&l->child_node;
}
/* FUNCTIONS */
int main(void) {
 struct generic_pm_domain g,p1,p2,top;struct gpd_link a,b,c;
 struct device d={.domain=&g};
 /* Local failure: OFF retained; both device start and callback suppressed. */
 init(&g);g.error=-ETIMEDOUT;
 assert(genpd_finish_resume(&d,resume)==-ETIMEDOUT);
 assert(!g.status && !g.suspended_count && !starts && !callbacks && !locks);
 g.error=0;g.suspended_count=1;
 assert(!genpd_finish_resume(&d,resume) && starts==1 && callbacks==1 && !locks);
 assert(g.status==GENPD_STATE_ON && !g.suspended_count);
 int on=g.power_ons;assert(!genpd_sync_power_on(&g,true,0) && g.power_ons==on);
 /* Second parent fails; first parent's shared live reference must survive. */
 init(&g);init(&p1);init(&p2);init(&top);
 link_parent(&g,&a,&p1);link_parent(&g,&b,&p2);link_parent(&p1,&c,&top);
 p1.status=GENPD_STATE_ON;p1.sd_count=2;top.status=GENPD_STATE_ON;top.sd_count=1;
 p2.error=-EIO;starts=callbacks=0;
 assert(genpd_finish_resume(&d,resume)==-EIO);
 assert(!g.status && !g.power_ons && !p2.status && !p2.sd_count);
 assert(p1.status && p1.sd_count==2 && top.sd_count==1 && !starts && !callbacks && !locks);
 /* Failure after all parents succeeded unwinds new references recursively. */
 init(&g);init(&p1);init(&p2);init(&top);
 link_parent(&g,&a,&p1);link_parent(&g,&b,&p2);link_parent(&p1,&c,&top);
 g.error=-ETIMEDOUT;
 assert(genpd_finish_resume(&d,resume)==-ETIMEDOUT);
 assert(!g.status && !p1.status && !p2.status && !top.status);
 assert(!p1.sd_count && !p2.sd_count && !top.sd_count && !locks && max_depth==2);
 assert(p1.power_offs==1 && p2.power_offs==1 && top.power_offs==1);
 g.error=0;g.suspended_count=1;assert(!genpd_finish_resume(&d,resume));
 assert(g.status && p1.status && p2.status && top.status && !locks);
 assert(p1.sd_count==1 && p2.sd_count==1 && top.sd_count==1);
 /* Both lock modes, multi-level parent failure, no child register callback. */
 for(int use_lock=0;use_lock<2;use_lock++) {
  init(&g);init(&p1);init(&top);link_parent(&g,&a,&p1);link_parent(&p1,&c,&top);
  top.error=-EIO;assert(genpd_sync_power_on(&g,use_lock,0)==-EIO);
  assert(!g.power_ons && !p1.power_ons && !p1.sd_count && !top.sd_count && !locks);
 }
 /* Callback selection/errors, runtime-suspended device and start failure. */
 init(&g);g.status=GENPD_STATE_ON;starts=callbacks=0;callback_error=-ENODEV;
 assert(genpd_finish_resume(&d,resume)==-ENODEV && starts==1 && callbacks==1);
 callback_error=0;g.suspended_count=1;start_error=-EIO;
 assert(genpd_finish_resume(&d,resume)==-EIO && callbacks==1 && !locks);
 start_error=0;g.suspended_count=1;d.runtime_suspended=true;
 assert(!genpd_finish_resume(&d,resume) && starts==2 && callbacks==2);
 d.runtime_suspended=false;d.awake=true;g.active_wakeup=true;
 assert(!genpd_finish_resume(&d,resume) && starts==2 && callbacks==3);
 d.awake=false;
 /* Void syscore interface reports failure, balances count and leaves OFF. */
 init(&g);g.error=-EIO;genpd_switch_state(&d,false);
 assert(reports==1 && !g.status && !g.suspended_count && !locks);
 init(&g);g.irq_safe=true;g.error=-EIO;genpd_switch_state(&d,false);
 assert(reports==2 && !g.status && !g.suspended_count && !locks);
 d.domain=NULL;assert(genpd_finish_resume(&d,resume)==-EINVAL);genpd_switch_state(&d,false);
 puts("genpd synchronous resume fault injection PASS");return 0;
}
