/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
#define PDC_MAX_IRQS 256
#define BITS_TO_U32(n) (((n)+31)/32)
#define PDC_VERSION_3_2 0x30200
#define BIT(n) (1U << (n))
struct region {int pin_base, cnt;};
struct regs {int irq_cfg_reg, irq_en_reg;};
struct fields {int irq_enable;};
struct desc {int region_cnt; struct region *region;u32 version;struct regs *regs;struct fields *cfg_fields;};
static struct desc *pdc;
static u32 cfg[256], bank[8];
static int reads;
static u32 pdc_reg_read(int reg, u32 index) {reads++;return reg==0x110?cfg[index]:bank[index];}
/* ACTUAL FUNCTION */
/* SAMPLE STRUCT */
static struct pdc_idle_sample pdc_idle_samples;
#define this_cpu_ptr(p) (p)
#define this_cpu_inc(v) (++(v))
#define SYSTEM_SUSPEND 1
static int system_state;
/* ACTUAL CALLBACKS */
int main(void) {
 struct region ranges[]={{0,51},{51,47},{98,32},{130,12},{142,5},{147,16}};
 struct regs regs={0x110,0x10};struct fields fields={3};
 struct desc desc={6,ranges,0x30200,&regs,&fields};u32 enabled[8];pdc=&desc;
 int cases=0;
 for (int version=0;version<3;version++) {
  desc.version=version==0?0x20700:version==1?0x30000:0x30200;
  for(int selected=-1;selected<163;selected++) {
   memset(cfg,0,sizeof(cfg));memset(bank,0,sizeof(bank));
   for(int i=0;i<256;i++)cfg[i]=4; /* LEVEL_HIGH alone is not enable */
   if(selected>=0){cfg[selected]|=8;bank[selected/32]|=BIT(selected%32);}
   memset(enabled,255,sizeof(enabled));reads=0;pdc_read_enabled(enabled);
   assert(reads==163);
   for(int i=0;i<256;i++)assert(!!(enabled[i/32]&BIT(i%32))==(i==selected));
   cases++;
  }
 }
 /* Every physical route enabled, bit 1 must remain readable. */
 for(int i=0;i<256;i++)cfg[i]=12;
 pdc_read_enabled(enabled);assert(enabled[0]&2);assert(enabled[5]==7);assert(enabled[6]==0);
 reads=0;memset(&pdc_idle_samples,0,sizeof(pdc_idle_samples));
 pdc_idle_enter(NULL,0,4,false);assert(!reads && !pdc_idle_samples.entries);
 pdc_idle_enter(NULL,0,4,true);assert(reads==163 && pdc_idle_samples.entries==1 && !pdc_idle_samples.timekeeping_suspended);
 pdc_idle_enter(NULL,0,4,true);assert(reads==163 && pdc_idle_samples.entries==2);
 system_state=SYSTEM_SUSPEND;cfg[1]=4;
 pdc_idle_enter(NULL,0,0x200c354,true);assert(reads==326 && pdc_idle_samples.state==0x200c354 && pdc_idle_samples.timekeeping_suspended && !(pdc_idle_samples.enabled[0]&2));
 pdc_idle_enter(NULL,0,4,true);assert(reads==326 && pdc_idle_samples.entries==4 && pdc_idle_samples.state==0x200c354);
 pdc_idle_exit(NULL,0,4,false);assert(!pdc_idle_samples.exits);
 pdc_idle_exit(NULL,0,4,true);assert(pdc_idle_samples.exits==1);
 printf("PDC actual C: %d single-source/disabled cases + all-routes + first/frozen entry + exit PASS",cases);
 return 0;
}
