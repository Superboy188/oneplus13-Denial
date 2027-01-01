# SPDX-License-Identifier: GPL-2.0-only
"""Execute the snapshot implementation with a fake existing mapping only."""
import importlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/oneplus13'))
extract = importlib.import_module('check-display').extract_function
PATCH = ROOT / 'devices/oneplus13/kernel-patches-7.4/67-ramoops-readonly-snapshot.patch'


class RamoopsSnapshotTests(unittest.TestCase):
    def test_actual_snapshot_and_file_operations(self):
        added = '\n'.join(line[1:] for line in PATCH.read_text().splitlines()
                          if line.startswith('+') and not line.startswith('+++'))
        start = added.index('struct persistent_ram_snapshot {')
        struct = added[start:added.index('};', start) + 2]
        funcs = '\n'.join(extract(added, sig) for sig in (
            'struct persistent_ram_snapshot *\npersistent_ram_snapshot(',
            'static int ramoops_snapshot_open(',
            'static ssize_t ramoops_snapshot_read(',
            'static loff_t ramoops_snapshot_llseek(',
            'static int ramoops_snapshot_release('))
        source = r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <errno.h>
#include <sys/types.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef unsigned char u8;
#define __iomem
#define __user
#define GFP_KERNEL 0
#define FMODE_WRITE 2
#define READ_ONCE(x) (x)
#define atomic_read(p) (*(p))
#define struct_size(p,f,n) (sizeof(*(p))+(n)*sizeof((p)->f[0]))
#define ERR_PTR(n) ((void *)(intptr_t)(n))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
struct persistent_ram_buffer { u32 sig; int start, size; u8 data[]; };
struct persistent_ram_zone {
 u64 paddr; size_t size,buffer_size; unsigned int memtype;
 bool mapped_with_vmap; void *vaddr; struct persistent_ram_buffer *buffer;
 struct {int ecc_size;} ecc_info;
};
struct inode {void *i_private;};
struct file {void *private_data; int f_mode; loff_t f_pos;};
static int fail_alloc, iomap_reads, barriers;
static u64 ticks;
static void *kvmalloc(size_t n, int flags) {return fail_alloc ? NULL : malloc(n);}
static void kvfree(void *p) {free(p);}
static u64 ktime_get_ns(void) {return ++ticks;}
static void rmb(void) {barriers++;}
static void memcpy_fromio(void *dst,const void *src,size_t n) {
 iomap_reads++; memcpy(dst,src,n);
}
static int scnprintf(char *dst,size_t n,const char *fmt,...) {
 va_list a; va_start(a,fmt); int r=vsnprintf(dst,n,fmt,a); va_end(a);
 return r<0?r:(r<(int)n?r:(int)n-1);
}
static ssize_t simple_read_from_buffer(void *dst,size_t n,loff_t *pos,
                                     const void *src,size_t len) {
 if (*pos<0) return -EINVAL;
 if ((size_t)*pos>=len) return 0;
 if (n>len-*pos) n=len-*pos;
 memcpy(dst,(const char *)src+*pos,n); *pos+=n; return n;
}
static loff_t fixed_size_llseek(struct file *f,loff_t off,int whence,loff_t size) {
 loff_t p=(whence==SEEK_SET?0:whence==SEEK_CUR?f->f_pos:size)+off;
 if (p<0||p>size) return -EINVAL;
 return f->f_pos=p;
}
''' + struct + '\n' + funcs + r'''
int main(void) {
 union { u64 align; unsigned char bytes[128]; } live;
 memset(live.bytes,0xa5,sizeof(live.bytes));
 struct persistent_ram_buffer *b=(void *)live.bytes;
 b->sig=0x43474244; b->start=7; b->size=32;
 struct persistent_ram_zone z={.paddr=0x880000000ULL,.size=sizeof(live.bytes),
   .buffer_size=sizeof(live.bytes)-sizeof(*b),.memtype=0,.vaddr=&live,
   .buffer=b,.mapped_with_vmap=true};
 struct inode i={.i_private=&z}; struct file f={0};
 unsigned char original[sizeof(live.bytes)]; memcpy(original,&live,sizeof(live));
 f.f_mode=FMODE_WRITE;
 assert(ramoops_snapshot_open(&i,&f)==-EACCES && !f.private_data);
 f.f_mode=0; fail_alloc=1;
 assert(ramoops_snapshot_open(&i,&f)==-ENOMEM && !f.private_data);
 fail_alloc=0; assert(!ramoops_snapshot_open(&i,&f));
 struct persistent_ram_snapshot *s=f.private_data;
 assert(!memcmp(original,&live,sizeof(live)));
 assert(s->raw_size==sizeof(live) && !memcmp(s->raw,original,sizeof(live)));
 assert(!iomap_reads && barriers==2);
 assert(strstr(s->info,"mapping=vmap\n") && strstr(s->info,"consistency=non-atomic\n"));
 assert(strstr(s->info,"header_size=12\n") && strstr(s->info,"start_before=7\n"));
 assert(s->info_size==strlen(s->info) && s->info_size<sizeof(s->info)-1);
 assert(!strcmp(s->info+s->info_size-2,"\n\n"));
 /* After open, reads remain valid after the live zone changes/disappears. */
 memset(live.bytes,0,sizeof(live.bytes)); i.i_private=NULL;
 size_t total=s->info_size+s->raw_size;
 unsigned char *out=malloc(total), *expected=malloc(total);
 memcpy(expected,s->info,s->info_size); memcpy(expected+s->info_size,original,sizeof(live));
 for(size_t used=0;used<total;) {
   ssize_t n=ramoops_snapshot_read(&f,(char *)out+used,3,&f.f_pos);
   assert(n>0 && n<=3); used+=n;
 }
 assert(!memcmp(out,expected,total));
 assert(!ramoops_snapshot_read(&f,(char *)out,3,&f.f_pos));
 assert(ramoops_snapshot_llseek(&f,-1,SEEK_END)==(loff_t)total-1);
 assert(ramoops_snapshot_read(&f,(char *)out,3,&f.f_pos)==1 && *out==0xa5);
 assert(ramoops_snapshot_llseek(&f,-1,SEEK_SET)==-EINVAL);
 f.f_pos=-1; assert(ramoops_snapshot_read(&f,(char *)out,3,&f.f_pos)==-EINVAL);
 assert(!ramoops_snapshot_release(&i,&f));
 /* iomap uses the same existing mapping through the IO copy accessor. */
 memcpy(live.bytes,original,sizeof(live)); z.mapped_with_vmap=false; i.i_private=&z;
 f=(struct file){0}; assert(!ramoops_snapshot_open(&i,&f)); s=f.private_data;
 assert(iomap_reads==1 && barriers==4 && strstr(s->info,"mapping=iomap\n"));
 assert(!memcmp(original,s->raw,sizeof(live)) && !memcmp(original,&live,sizeof(live)));
 assert(!ramoops_snapshot_release(&i,&f)); free(expected); free(out);
 return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            binary = str(Path(tmp) / 'snapshot')
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror',
                            '-fsanitize=undefined', '-fno-sanitize-recover=all',
                            '-x', 'c', '-', '-o', binary], input=source,
                           text=True, check=True, capture_output=True)
            subprocess.run([binary], check=True, timeout=10)


if __name__ == '__main__':
    unittest.main()
