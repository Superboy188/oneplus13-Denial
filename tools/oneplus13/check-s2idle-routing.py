#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only routing audit and execution of actual PDC decoder C, offline."""
import importlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from stock import Fdt, cells

def inspect(blob):
    t=Fdt(blob)
    # Bootloader overlays can leave shadow devices below a disabled ancestor.
    # A child's own status=okay does not make that subtree probeable.
    def available(path):
        while path:
            if t.nodes[path].get('status',b'okay'+bytes([0])) not in (b'okay'+bytes([0]),b'ok'+bytes([0])):
                return False
            path=path.rpartition('/')[0]
        return True
    t.nodes={p:n for p,n in t.nodes.items() if available(p)}
    pdc,= [(p,n) for p,n in t.nodes.items() if b'qcom,pdc' in n.get('compatible',b'').split(bytes([0]))]
    buses=[(p,n) for p,n in t.nodes.items() if b'qcom,spmi-pmic-arb' in n.get('compatible',b'').split(bytes([0])) and n.get('status',b'')!=b'disabled'+bytes([0])]
    bus,= [(p,n) for p,n in buses if cells(n.get('interrupts-extended',b''))[:1]==cells(pdc[1]['phandle'])]
    route=cells(bus[1]['interrupts-extended'])
    if len(route)!=3 or route[1:]!=[1,4]:raise ValueError('SPMI must route PDC pin 1 level high')
    ranges=cells(pdc[1]['qcom,pdc-ranges'])
    spi=[parent+route[1]-base for base,parent,count in zip(ranges[::3],ranges[1::3],ranges[2::3]) if base<=route[1]<base+count]
    if spi!=[746]:raise ValueError('SPMI PDC mapping must reach SPI746 / INTID778')
    states=[cells(n['arm,psci-suspend-param'])[0] for n in t.nodes.values() if 'arm,psci-suspend-param' in n]
    if set(states)!={4,0x1000054,0x200c354}:raise ValueError('Unexpected PSCI state')
    rtc,=[n for n in t.nodes.values() if b'qcom,pmk8350-rtc' in n.get('compatible',b'').split(bytes([0]))]
    key,=[n for n in t.nodes.values() if b'qcom,pmk8350-pwrkey' in n.get('compatible',b'').split(bytes([0]))]
    if cells(rtc['interrupts'])!=[0,0x62,1,1] or cells(key['interrupts'])!=[0,0x13,7,3]:raise ValueError('PMIC IRQ mismatch')
    return dict(spmi_bus=bus[0],pdc=pdc[0],pin=1,spi=746,gic_intid=778,states=[hex(v) for v in states],rtc=[0,0x62,1,1],pwrkey=[0,0x13,7,3])

def check(src):
    source=(src/'drivers/irqchip/qcom-pdc.c').read_text()
    function=importlib.import_module('check-display').extract_function(source,'static void pdc_read_enabled(')
    sample=source[source.index('struct pdc_idle_sample {'):source.index('static DEFINE_PER_CPU(struct pdc_idle_sample')]
    callbacks=chr(10).join(importlib.import_module('check-display').extract_function(source,n) for n in ('static void pdc_idle_enter(', 'static void pdc_idle_exit('))
    code=(Path(__file__).resolve().parents[2]/'tests/pdc_s2idle.c').read_text().replace('/* ACTUAL FUNCTION */',function).replace('/* SAMPLE STRUCT */',sample).replace('/* ACTUAL CALLBACKS */',callbacks)
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'pdc'
        subprocess.run(['cc','-std=gnu11','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',str(exe)],input=code,text=True,check=True)
        subprocess.run([str(exe)],check=True,timeout=10)
    print()
    function=importlib.import_module('check-display').extract_function((src/'drivers/soc/qcom/rpmh.c').read_text(),'int rpmh_flush(')
    code=(Path(__file__).resolve().parents[2]/'tests/rpmh_flush.c').read_text().replace('/* ACTUAL FUNCTION */',function)
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'rpmh'
        subprocess.run(['cc','-std=gnu11','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',str(exe)],input=code,text=True,check=True)
        subprocess.run([str(exe)],check=True,timeout=10)

if __name__=='__main__':
    check(Path(sys.argv[1]))
    if len(sys.argv)>2:print(json.dumps(inspect(Path(sys.argv[2]).read_bytes()),indent=2))
