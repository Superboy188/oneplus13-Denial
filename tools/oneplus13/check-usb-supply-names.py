#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check USB QMP rails and execute the real load/bulk regulator functions."""
import argparse
import importlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from stock import Fdt

extract = importlib.import_module('check-display').extract_function
PHY = '/soc@0/phy@88e8000'
RAILS = {'vdda-phy': ('vreg_l2d_0p88', 880000, 912000),
         'vdda-pll': ('vreg_l3g_1p2', 1200000, 1256000)}


def inspect(blob):
    tree = Fdt(blob)
    node = tree.nodes[PHY]
    if node.get('status', b'okay\0') not in (b'okay\0', b'ok\0'):
        raise ValueError('USB QMP PHY is disabled')
    result = {}
    for supply, (name, low, high) in RAILS.items():
        ref = node[supply + '-supply']
        matches = [n for n in tree.nodes.values() if n.get('phandle') == ref]
        if len(ref) != 4 or len(matches) != 1:
            raise ValueError('Invalid supply phandle: ' + supply)
        rail = matches[0]
        if (rail.get('regulator-name') != name.encode() + b'\0'
                or int.from_bytes(rail['regulator-min-microvolt'], 'big') != low
                or int.from_bytes(rail['regulator-max-microvolt'], 'big') != high
                or 'regulator-allow-set-load' not in rail):
            raise ValueError('Wrong rail or load/voltage constraints: ' + supply)
        result[supply] = name
    return result


HEADER = r'''
#include <assert.h>
#include <stdio.h>
#include <errno.h>
#define REGULATOR_MODE_NORMAL 2
#define REGULATOR_MODE_IDLE 4
#define pr_err(...) ((void)0)
#define ASYNC_DOMAIN_EXCLUSIVE(n) int n = 0
typedef unsigned long async_cookie_t;
struct hw {int hpm_min_load_uA;};
struct rpmh_vreg {struct hw *hw_data;};
struct regulator_dev {struct rpmh_vreg *v;};
#define rdev_get_drvdata(r) ((r)->v)
struct regulator {int id;};
struct regulator_bulk_data {const char *supply;struct regulator *consumer;int ret;};
static int events[8], count, fail_disable = -1;
static int regulator_disable(struct regulator *r) {
 events[count++]=-(r->id+1);return r->id==fail_disable?-EIO:0;}
static int regulator_enable(struct regulator *r) {
 events[count++]=r->id+1;return 0;}
static void (*worker)(void *,async_cookie_t);
static void *pending[2];static int scheduled, reverse_workers;
static void async_schedule_domain(void (*fn)(void *,async_cookie_t),void *p,int *d){
 (void)d;assert(scheduled<2);worker=fn;pending[scheduled++]=p;}
static void async_synchronize_full_domain(int *d){
 (void)d;for(int n=0;n<scheduled;n++)worker(pending[reverse_workers?scheduled-1-n:n],0);scheduled=0;}
'''
MAIN = r'''
int main(void){
 struct hw h={THRESHOLD};struct rpmh_vreg v={&h};struct regulator_dev r={&v};
 assert(rpmh_regulator_vrm_get_optimum_mode(&r,0,0,LOAD_PHY)==REGULATOR_MODE_IDLE);
 assert(rpmh_regulator_vrm_get_optimum_mode(&r,0,0,LOAD_PLL)==REGULATOR_MODE_NORMAL);
 assert(rpmh_regulator_vrm_get_optimum_mode(&r,0,0,29999)==REGULATOR_MODE_IDLE);
 assert(rpmh_regulator_vrm_get_optimum_mode(&r,0,0,30000)==REGULATOR_MODE_NORMAL);
 /* Another enabled consumer can put the smaller USB load into HPM. */
 assert(rpmh_regulator_vrm_get_optimum_mode(&r,0,0,LOAD_PHY+8200)==REGULATOR_MODE_NORMAL);
 struct regulator phy={0},pll={1};
 struct regulator_bulk_data b[]={{"vdda-phy",&phy,0},{"vdda-pll",&pll,0}};
 assert(!regulator_bulk_disable(2,b));assert(count==2 && events[0]==-2 && events[1]==-1);
 count=0;fail_disable=0;
 assert(regulator_bulk_disable(2,b)==-EIO);
 assert(count==3 && events[0]==-2 && events[1]==-1 && events[2]==2);
 count=0;fail_disable=1;assert(regulator_bulk_disable(2,b)==-EIO);
 assert(count==1 && events[0]==-2);fail_disable=-1;
 for(reverse_workers=0;reverse_workers<2;reverse_workers++){
  count=0;assert(!regulator_bulk_enable(2,b));
  assert(count==2 && events[0]==(reverse_workers?2:1) && events[1]==(reverse_workers?1:2));
 }
 puts("PASS USB actual C + UBSan: loads 21800/36000, HPM boundary 30000uA, shared load, disable PLL->PHY, failure rollback; async enable has no order guarantee");
 return 0;
}
'''


def run(phy, regulator, core):
    cfg = re.search(r'static const struct qmp_phy_cfg sm8750_usb3dpphy_cfg = \{(.*?)\n\};', phy, re.S)[1]
    assert re.search(r'\.vreg_list\s*= qmp_phy_vreg_l,', cfg)
    table = re.search(r'static struct regulator_bulk_data qmp_phy_vreg_l\[\] = \{(.*?)\n\};', phy, re.S)[1]
    loads = re.findall(r'\.supply = "([^"]+)",\s*\.init_load_uA = (\d+)', table)
    assert loads == [('vdda-phy', '21800'), ('vdda-pll', '36000')]
    pmic = re.search(r'static const struct rpmh_vreg_init_data pm8550ve_vreg_data\[\] = \{(.*?)\n\};', regulator, re.S)[1]
    for i in (2, 3):
        assert re.search(r'RPMH_VREG\("ldo' + str(i) + r'",\s*LDO,\s*' + str(i) + r',\s*&pmic5_nldo515', pmic)
    hardware = re.search(r'static const struct rpmh_vreg_hw_data pmic5_nldo515 = \{(.*?)\n\};', regulator, re.S)[1]
    threshold = int(re.search(r'\.hpm_min_load_uA = (\d+)', hardware)[1])
    assert threshold == 30000
    code = HEADER + extract(regulator, 'static unsigned int rpmh_regulator_vrm_get_optimum_mode(')
    for signature in ('static void regulator_bulk_enable_async(', 'int regulator_bulk_enable(', 'int regulator_bulk_disable('):
        code += '\n' + extract(core, signature)
    code += MAIN.replace('THRESHOLD', str(threshold)).replace('LOAD_PHY', loads[0][1]).replace('LOAD_PLL', loads[1][1])
    with tempfile.TemporaryDirectory(prefix='usb-supply52-') as directory:
        p = Path(directory)
        (p / 'test.c').write_text(code)
        subprocess.run(['cc', '-Wall', '-Werror', '-fsanitize=undefined', '-fno-sanitize-recover=all',
                        str(p / 'test.c'), '-o', str(p / 'test')], check=True)
        return subprocess.check_output([str(p / 'test')], text=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel_source', type=Path)
    parser.add_argument('dtb', type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.dtb.read_bytes()), sort_keys=True))
    print(run(*[(args.kernel_source / p).read_text() for p in (
        'drivers/phy/qualcomm/phy-qcom-qmp-combo.c',
        'drivers/regulator/qcom-rpmh-regulator.c', 'drivers/regulator/core.c')]), end='')


if __name__ == '__main__':
    main()
