/* SPDX-License-Identifier: GPL-2.0-only */

#include <stdbool.h>
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
typedef uint32_t u32;
#define BIT(n) (1U<<(n))
#define SOCCP_DSTATE_D3 BIT(3)
#define SOCCP_D3_POLL_US 10000
#define dev_info(...) ((void)0)
#define dev_warn(...) ((void)0)
struct qcom_pas {bool boot_voted;void *dstate,*boot_path,*dev;u32 dstate_reg;};
static int poll_error,bw_error,bw_calls;static u32 state;
#define regmap_read_poll_timeout(map,reg,val,cond,delay,limit) ((val)=state,poll_error?poll_error:((cond)?0:-110))
static int icc_set_bw(void *p,int avg,int peak){(void)p;assert(!avg&&!peak);bw_calls++;return bw_error;}
/* ACTUAL_RELEASE */
int main(void){
 struct qcom_pas p={0};assert(qcom_pas_boot_vote_release(&p));assert(!bw_calls);
 p.boot_voted=true;assert(!qcom_pas_boot_vote_release(&p));assert(p.boot_voted&&!bw_calls);
 p.dstate=&p;state=0;assert(!qcom_pas_boot_vote_release(&p));assert(p.boot_voted&&!bw_calls);
 state=SOCCP_DSTATE_D3;poll_error=-5;assert(!qcom_pas_boot_vote_release(&p));assert(p.boot_voted&&!bw_calls);
 poll_error=0;bw_error=-5;assert(!qcom_pas_boot_vote_release(&p));assert(p.boot_voted&&bw_calls==1);
 bw_error=0;assert(qcom_pas_boot_vote_release(&p));assert(!p.boot_voted&&bw_calls==2);
 assert(qcom_pas_boot_vote_release(&p));assert(bw_calls==2);
 puts("PASS actual SoCCP D3 release C + UBSan: no vote, missing register, D0 timeout, read failure, unvote failure retained, D3 release, idempotent retry");
}
