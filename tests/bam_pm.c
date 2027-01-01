/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdio.h>
#define __maybe_unused
struct bam_device { void *bamclk; };
struct device { struct bam_device *data; };
static int prepares, enabled, suspend_error, resume_error, prepare_error;
static int force_suspend_calls, force_resume_calls;
static void *dev_get_drvdata(struct device *d) { return d->data; }
static int pm_runtime_force_suspend(struct device *d) {
 force_suspend_calls++;if(suspend_error)return suspend_error;enabled=0;return 0;
}
static int pm_runtime_force_resume(struct device *d) {
 force_resume_calls++;if(resume_error)return resume_error;enabled=1;return 0;
}
static int clk_prepare(void *c) {if(prepare_error)return prepare_error;prepares++;return 0;}
static void clk_unprepare(void *c) {assert(prepares>0 && !enabled);prepares--;}
/* FUNCTIONS */
int main(void) {
 struct bam_device b={0};struct device d={.data=&b};
 prepares=enabled=1;suspend_error=-5;
 assert(bam_dma_suspend(&d)==-5 && prepares==1 && enabled==1);
 suspend_error=0;assert(!bam_dma_suspend(&d) && !prepares && !enabled);
 prepare_error=-12;
 assert(bam_dma_resume(&d)==-12 && !prepares && !enabled && !force_resume_calls);
 prepare_error=0;resume_error=-110;
 assert(bam_dma_resume(&d)==-110 && !prepares && !enabled && force_resume_calls==1);
 resume_error=0;assert(!bam_dma_resume(&d) && prepares==1 && enabled==1);
 assert(!bam_dma_suspend(&d) && !prepares && !enabled);
 assert(!bam_dma_resume(&d) && prepares==1 && enabled==1);
 assert(force_suspend_calls==3 && force_resume_calls==3);
 puts("BAM sleep failure propagation and clock balance PASS");return 0;
}
