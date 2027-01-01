#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute the actual rpmhpd aggregator for the temporary #51 MXC control."""
import argparse
import importlib
from pathlib import Path
import subprocess
import tempfile

extract = importlib.import_module('check-display').extract_function
HEADER = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#define max(a,b) ((a)>(b)?(a):(b))
#define RPMH_SLEEP_STATE 0
#define RPMH_WAKE_ONLY_STATE 1
#define RPMH_ACTIVE_ONLY_STATE 2
#define RPMH_REGULATOR_LEVEL_TURBO 384
#define dev_info_once(...) ((void)0)
struct rpmhpd {struct rpmhpd *peer;bool active_only,state_synced,enabled;unsigned level_count,active_corner,corner,enable_corner,level[32];};
static struct rpmhpd mxc,mxc_ao,gfx,gmxc,mx,other;
static bool dodge=true;
static unsigned votes[3],calls;
static int fail_state=-1;
static bool of_machine_is_compatible(const char *s){return dodge && !strcmp(s,"oneplus,dodge");}
static int rpmhpd_send_corner(struct rpmhpd *pd,int state,unsigned corner,bool sync){
 (void)pd;(void)sync;calls++;if(state==fail_state)return -EIO;votes[state]=corner;return 0;}
'''
MAIN = r'''
static void init(void){
 unsigned levels[]={0,0,48,64,128,192,256,384,448,512};
 mxc=(struct rpmhpd){.peer=&mxc_ao,.state_synced=true,.level_count=10};
 mxc_ao=(struct rpmhpd){.peer=&mxc,.active_only=true,.state_synced=true,.level_count=10};
 memcpy(mxc.level,levels,sizeof(levels));memcpy(mxc_ao.level,levels,sizeof(levels));
 votes[0]=votes[1]=votes[2]=999;calls=0;fail_state=-1;dodge=true;
}
static void check(struct rpmhpd *pd,unsigned corner,unsigned a,unsigned s,unsigned w){
 assert(!rpmhpd_aggregate_corner(pd,corner));
 assert(votes[2]==a && votes[0]==s && votes[1]==w);
}
int main(void){
 for(int ao=0;ao<2;ao++)for(int synced=0;synced<2;synced++)
 for(int on=0;on<2;on++)for(unsigned c=0;c<10;c++){
  init();struct rpmhpd *pd=ao?&mxc_ao:&mxc,*peer=pd->peer;
  pd->state_synced=synced;peer->enabled=on;peer->corner=8;
  unsigned self=synced?(ao?0:c):0,ps=on&&!peer->active_only?8:0;
  check(pd,c,9,max(max(self,7),ps),9);
 }
 init();mxc.level[7]=385;assert(rpmhpd_aggregate_corner(&mxc,0)==-EINVAL && calls==0);
 init();mxc.level_count=0;assert(rpmhpd_aggregate_corner(&mxc,0)==-EINVAL && calls==0);
 init();mxc.level[7]=383;mxc.level[6]=384;check(&mxc,0,9,6,9);
 init();dodge=false;check(&mxc,0,0,0,0);
 init();dodge=false;mxc.state_synced=false;check(&mxc,0,9,9,9);
 init();mx=(struct rpmhpd){.peer=&other,.state_synced=true,.level_count=10};
 check(&mx,0,0,0,0);
 init();gfx=(struct rpmhpd){.level_count=16};
 assert(!rpmhpd_aggregate_corner(&gfx,0) && votes[2]==0 && calls==1);
 for(int state=0;state<3;state++){
  init();fail_state=state;assert(rpmhpd_aggregate_corner(&mxc,0)==-EIO);
 }
 puts("PASS MXC level384/corner7, AO peers, pre-sync, higher votes, mapping failures, other rails, send errors (UBSan)");
 return 0;
}
'''


def run(source, output=None):
    code = HEADER + '\n'.join(extract(source, signature) for signature in (
        'static bool rpmhpd_is_dodge(', 'static void to_active_sleep(',
        'static int rpmhpd_aggregate_corner(')) + MAIN
    with tempfile.TemporaryDirectory(prefix='mxc51-') as directory:
        root = Path(directory)
        (root / 'test.c').write_text(code)
        subprocess.run(['cc', '-Wall', '-Werror', '-Wno-unused-variable',
                        '-fsanitize=undefined', '-fno-sanitize-recover=all',
                        str(root / 'test.c'), '-o', str(root / 'test')], check=True)
        result = subprocess.run([str(root / 'test')], capture_output=True, text=True, check=True)
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.with_suffix('.c').write_text(code)
        output.write_text(result.stdout)
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel_source', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    print(run((args.kernel_source / 'drivers/pmdomain/qcom/rpmhpd.c').read_text(), args.output), end='')


if __name__ == '__main__':
    main()
