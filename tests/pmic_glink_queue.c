/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
struct list_head {struct list_head *next,*prev;};
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define INIT_LIST_HEAD(h) ((h)->next=(h)->prev=(h))
static void list_add_tail(struct list_head *n,struct list_head *h){n->prev=h->prev;n->next=h;h->prev->next=n;h->prev=n;}
static void list_del(struct list_head *n){n->prev->next=n->next;n->next->prev=n->prev;}
#define list_first_entry_or_null(h,t,m) ((h)->next==(h)?NULL:container_of((h)->next,t,m))
#define list_for_each_entry(p,h,m) for(p=container_of((h)->next,__typeof__(*p),m);&p->m!=(h);p=container_of(p->m.next,__typeof__(*p),m))
#define list_for_each_entry_safe(p,tmp,h,m) for(p=container_of((h)->next,__typeof__(*p),m),tmp=container_of(p->m.next,__typeof__(*p),m);&p->m!=(h);p=tmp,tmp=container_of(tmp->m.next,__typeof__(*tmp),m))
#define guard(k) no_lock
static void no_lock(void *p){(void)p;}
#define spin_lock_irqsave(p,f) ((void)(p),(f)=0)
#define spin_unlock_irqrestore(p,f) ((void)(p),(void)(f))
#define lockdep_assert_held(p) ((void)(p))
#define le32_to_cpu(x) (x)
#define PMIC_GLINK_MAX_NOTIFICATIONS 64
#define PMIC_GLINK_NOTIFY 2
#define SERVREG_SERVICE_STATE_UP 1
#define SERVREG_SERVICE_STATE_DOWN 0
#define GFP_ATOMIC 0
struct device {bool wake;void *data;};
struct wakeup_source {bool active;};
struct work_struct {bool pending;};
struct rpmsg_device {struct device dev;};
struct pmic_glink_hdr {u32 owner,type,opcode;};
struct pmic_glink {struct device *dev;void *ept;int client_lock,state_lock,event_lock;struct list_head clients,events;unsigned num_notifications,num_dropped,client_state,service_state,pdr_state;unsigned long host_sources;struct work_struct deliver_work;struct wakeup_source *ws;};
struct pmic_glink_client {struct list_head node;unsigned id;struct device *dev;void (*cb)(const void *,size_t,void *);void (*pdr_notify)(void *,int);void *priv;};
struct pmic_glink_event {struct list_head node;unsigned state;size_t len;unsigned char data[];};
static int allocation_failure,allocations,wakes,warnings,used,events[300];
static void *alloc(size_t n){if(allocation_failure)return NULL;void *p=calloc(1,n);if(p)allocations++;return p;}
static void kfree(void *p){if(p)allocations--;free(p);}
#define kmalloc_flex(p,m,n,g) alloc(sizeof(p)+(n))
#define kzalloc_obj(p) alloc(sizeof(p))
#define dev_warn(...) ((void)warnings++)
static void *dev_get_drvdata(struct device *d){return d->data;}
static bool device_may_wakeup(struct device *d){return d->wake;}
static void __pm_stay_awake(struct wakeup_source *s){s->active=true;}
static void __pm_relax(struct wakeup_source *s){s->active=false;}
static void pm_system_wakeup(void){wakes++;}
static void *system_freezable_wq;
static void queue_work(void *q,struct work_struct *w){assert(q==system_freezable_wq);w->pending=true;}
static void disable_work_sync(struct work_struct *w){w->pending=false;}
/* ACTUAL_FUNCTIONS */
static void cb(const void *data,size_t len,void *priv){(void)priv;assert(len>=sizeof(struct pmic_glink_hdr));events[used++]=((const struct pmic_glink_hdr *)data)->opcode;}
static void state_cb(void *priv,int state){(void)priv;events[used++]=1000+state;}
int main(void){
 struct wakeup_source ws={0};struct device dev={.wake=true};struct pmic_glink p={.dev=&dev,.ws=&ws};struct rpmsg_device rp={.dev={.data=&p}};
 INIT_LIST_HEAD(&p.clients);INIT_LIST_HEAD(&p.events);struct pmic_glink_client client={.id=7,.dev=&dev,.cb=cb,.pdr_notify=state_cb};list_add_tail(&client.node,&p.clients);
 struct pmic_glink_hdr msg={7,PMIC_GLINK_NOTIFY,5};
 assert(!pmic_glink_rpmsg_callback(&rp,&msg,1,NULL,0)&&!allocations&&warnings==1);
 pmic_glink_rpmsg_callback(&rp,&msg,sizeof(msg),NULL,0);pmic_glink_rpmsg_callback(&rp,&msg,sizeof(msg),NULL,0);
 assert(!used&&p.num_notifications==2&&ws.active&&wakes==2);
 msg.type=1;msg.opcode=9;pmic_glink_rpmsg_callback(&rp,&msg,sizeof(msg),NULL,0);assert(used==1&&events[0]==9&&p.num_notifications==2);
 p.ept=&p;p.pdr_state=1;pmic_glink_update_state(&p);assert(p.service_state==1&&p.client_state==0);
 msg.type=2;msg.opcode=6;pmic_glink_rpmsg_callback(&rp,&msg,sizeof(msg),NULL,0);
 pmic_glink_deliver_work(&p.deliver_work);assert(used==5&&events[1]==5&&events[2]==5&&events[3]==1001&&events[4]==6&&!ws.active&&!allocations);
 used=0;dev.wake=false;int old=wakes;
 for(int i=0;i<65;i++){msg.opcode=i;pmic_glink_rpmsg_callback(&rp,&msg,sizeof(msg),NULL,0);}
 assert(p.num_notifications==64&&p.num_dropped==1&&wakes==old);pmic_glink_deliver_work(&p.deliver_work);assert(used==64&&events[0]==1&&events[63]==64&&!allocations);
 allocation_failure=1;dev.wake=true;pmic_glink_rpmsg_callback(&rp,&msg,sizeof(msg),NULL,0);assert(p.num_dropped==1&&ws.active);allocation_failure=0;pmic_glink_deliver_work(&p.deliver_work);assert(!ws.active&&!allocations);
 p.ept=NULL;p.host_sources=3;pmic_glink_update_state(&p);pmic_glink_deliver_work(&p.deliver_work);assert(p.client_state==0&&p.host_sources==0);
 pmic_glink_rpmsg_callback(&rp,&msg,sizeof(msg),NULL,0);pmic_glink_release_events(&p);assert(!allocations);
 puts("PASS actual GLINK C + UBSan: frozen delivery, direct replies, duplicate order, state order, wakeup, 64-limit, allocation failure, teardown");
}
