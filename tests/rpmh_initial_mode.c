/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdio.h>
#define ENODEV 19
#define ENOMEM 12
#define REGULATOR_MODE_INVALID 0
struct device {void *of_node;};struct platform_device {struct device dev;};
struct rpmh_vreg_init_data {int unused;};
struct rpmh_vreg {int mode;struct {const char *name;} rdesc;};
static struct rpmh_vreg regs[3];static int index_,init_error,read_calls,read_error;
static void *of_device_get_match_data(struct device *d){return d;}
static int of_property_read_string(void *node,const char *prop,const char **value){(void)node;(void)prop;*value="test";return 0;}
#define for_each_available_child_of_node_scoped(p,n) for(int n=0;n<3;n++)
#define devm_kzalloc_obj(d,p) (&regs[index_++])
#define dev_err(...) ((void)0)
static int rpmh_regulator_init_vreg(struct rpmh_vreg *v,struct device *d,int node,const char *id,const struct rpmh_vreg_init_data *data){(void)d;(void)id;(void)data;v->mode=node?node:0;return init_error;}
static int rpmh_regulator_determine_initial_mode(struct rpmh_vreg *v){read_calls++;v->mode=8;return read_error;}
/* ACTUAL_PROBE */
int main(void){struct platform_device p={0};assert(!rpmh_regulator_probe(&p));assert(read_calls==1&&regs[0].mode==8&&regs[1].mode==1&&regs[2].mode==2);index_=read_calls=0;init_error=-5;assert(rpmh_regulator_probe(&p)==-5&&!read_calls);index_=0;init_error=0;read_error=-5;assert(!rpmh_regulator_probe(&p)&&read_calls==1&&regs[1].mode==1);puts("PASS actual RPMh regulator probe C + UBSan: keep constrained modes, read unset mode, init/read errors");}
