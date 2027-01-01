#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate SM8750 ISLAND1 and run the actual LLCC programming C with UBSan."""
import argparse
import importlib
from pathlib import Path
import re
import subprocess
import tempfile

extract = importlib.import_module('check-display').extract_function

HEADER = r'''
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <assert.h>
#include <string.h>
typedef uint32_t u32;
#define BIT(n) (1U<<(n))
#define GENMASK(h,l) ((UINT32_MAX<<(l))&(UINT32_MAX>>(31-(h))))
#define SZ_1K 1024U
#define SZ_4K 4096U
#define SZ_8 8U
#define SZ_4 4U
struct llcc_slice_desc {int unused;};
static struct llcc_slice_desc dummy;
static struct llcc_slice_desc *llcc_slice_getd(u32 id){(void)id;return &dummy;}
static int llcc_slice_activate(struct llcc_slice_desc *d){(void)d;return 0;}
#define IS_ERR(x) false
#define PTR_ERR(x) (-99)
struct driver {u32 version,num_banks;void *bcast_regmap;};
static struct driver driver,*drv_data=&driver;
struct write {u32 reg,val;};
static struct write writes[64];static int count,fail_at;
static int regmap_write(void *map,u32 reg,u32 val){
 (void)map;int n=count++;writes[n]=(struct write){reg,val};return count==fail_at?-5:0;
}
static int regmap_update_bits(void *map,u32 reg,u32 mask,u32 val){
 assert((val&~mask)==0);return regmap_write(map,reg,val);
}
'''

MAIN = r'''
static void run(const struct llcc_slice_config *s,struct write *log,int *len){
 count=0;fail_at=0;assert(!_qcom_llcc_cfg_program(s,&(struct qcom_llcc_config){0}));
 memcpy(log,writes,sizeof(writes));*len=count;
}
int main(void){
 const struct llcc_slice_config *f=NULL,*r=NULL;
 for(unsigned i=0;i<sizeof(baseline_data)/sizeof(*baseline_data);i++){
  if(baseline_data[i].usecase_id==LLCC_ISLAND1)f=&baseline_data[i];
  if(fixed_data[i].usecase_id==LLCC_ISLAND1)r=&fixed_data[i];
 }
 assert(f&&r&&f->slice_id==12&&r->slice_id==12);
 assert(f->res_ways==0&&f->bonus_ways==0x7fffffff);
 assert(r->res_ways==0x7fffffff&&r->bonus_ways==0);
 for(unsigned banks=4;banks<=8;banks+=4){
  driver=(struct driver){.version=0x05000000,.num_banks=banks};
  struct write fl[64],rl[64];int nf,nr;run(f,fl,&nf);run(r,rl,&nr);assert(nf==nr);
  int delta=0;for(int i=0;i<nf;i++){assert(fl[i].reg==rl[i].reg);if(fl[i].val!=rl[i].val)delta++;}
  assert(delta==2);assert(fl[1].reg==LLCC_TRP_ATTR0_CFGn(12)&&fl[1].val==0&&rl[1].val==0x7fffffff);
  assert(fl[2].reg==LLCC_TRP_ATTR2_CFGn(12)&&fl[2].val==0x7fffffff&&rl[2].val==0);
  for(int failure=1;failure<=nr;failure++){count=0;fail_at=failure;assert(_qcom_llcc_cfg_program(r,&(struct qcom_llcc_config){0})==-5);assert(count==failure);}
  printf("PASS LLCC actual C banks=%u SCID12 reserved 00000000->7fffffff bonus 7fffffff->00000000; two register changes; %d error exits\n",banks,nr);
 }
 return 0;
}
'''


def run(source, ids):
    table = re.search(r'static const struct llcc_slice_config sm8750_data\[\] = \{.*?^\};', source, re.S | re.M)[0]
    island = re.search(r'\.usecase_id = LLCC_ISLAND1,.*?(?=\},)', table, re.S)[0]
    if (not re.search(r'\.res_ways = 0x7fffffff,', island)
            or '.bonus_ways' in island or '.slice_id = 12,' not in island):
        raise ValueError('SM8750 ISLAND1 must reserve 0x7fffffff ways with zero bonus')
    baseline = table.replace(island, island.replace('.res_ways', '.bonus_ways'))
    defs = '\n'.join(x for x in source.splitlines()[:100] if x.startswith('#define')) + '\n'
    defines = '\n'.join(x for x in ids.splitlines() if x.startswith('#define LLCC_')) + '\n'
    structs = '\n'.join(re.search(r'struct ' + name + r' \{.*?^\};', source, re.S | re.M)[0]
                        for name in ('llcc_slice_config', 'qcom_llcc_config'))
    code = (HEADER + defs + defines + structs
            + baseline.replace('sm8750_data', 'baseline_data')
            + table.replace('sm8750_data', 'fixed_data')
            + extract(source, 'static int _qcom_llcc_cfg_program(') + MAIN)
    with tempfile.TemporaryDirectory(prefix='llcc-island54-') as directory:
        p = Path(directory)
        (p / 'test.c').write_text(code)
        subprocess.run(['cc', '-Wall', '-Werror', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', str(p / 'test.c'), '-o', str(p / 'test')], check=True)
        return subprocess.check_output([str(p / 'test')], text=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel_source', type=Path)
    args = parser.parse_args()
    print(run((args.kernel_source / 'drivers/soc/qcom/llcc-qcom.c').read_text(),
              (args.kernel_source / 'include/linux/soc/qcom/llcc-qcom.h').read_text()), end='')


if __name__ == '__main__':
    main()
