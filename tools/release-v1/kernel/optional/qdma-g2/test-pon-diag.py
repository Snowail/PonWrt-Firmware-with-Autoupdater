#!/usr/bin/env python3
"""Compile actual added diagnostic scope helpers; validate label/guard coverage."""
from pathlib import Path
import re, subprocess, tempfile
here=Path(__file__).resolve().parent
patch=(here.parent/'qdma-g2-pon-reject-diag-lab.patch').read_text()
added='\n'.join(l[1:] for l in patch.splitlines() if l.startswith('+') and not l.startswith('+++'))
enum=re.search(r'enum airoha_pon_diag_stage \{.*?\n\};',added,re.S).group()
stages=re.findall(r'AIROHA_PON_DIAG_(\w+)',enum)[:-1]
assert len(stages)==26 and len(set(stages))==26
for stage in stages:
    assert added.count('[AIROHA_PON_DIAG_'+stage+'] = "'+stage.lower()+'"')==1
    assert re.search(r'\b'+re.escape('AIROHA_PON_DIAG_'+stage)+r'\b',added[added.index('static u8 airoha_pon_diag_dir'):added.index('static const char * const names')])
assert 'REG_QDMA_ACNT_CFG' not in added or 'airoha_qdma_wr' not in added
def extract(name):
    start=added.index(name);start=added.rfind('\n',0,start)+1
    end=added.index('\n}',start)+2
    return added[start:end]
# Use actual native direction helper (r5 source); no mocks for NAT matching.
base=Path.home()/'ponwrt/v08-kernel-953-skyhigh/src/build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7581/linux-6.18.67/drivers/net/ethernet/airoha/airoha_ppe.c'
native=base.read_text()
a=native.index('static u8 airoha_acnt_pon_dir(');b=native.index('\n}',a)+2
preamble=r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <netinet/in.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;
#define AIROHA_FOE_IB1_BIND_PACKET_TYPE 0x7u
#define AIROHA_FOE_IB1_BIND_UDP 0x8u
#define PPE_PKT_TYPE_IPV4_HNAPT 0
#define FIELD_GET(m,v) ((m)&(v))
#define smp_load_acquire(p) (*(p))
#define READ_ONCE(x) (x)
#define atomic64_inc(p) (++*(p))
struct airoha_acnt_pon_target{u32 host_ip,remote_ip;u16 local_port,nat_port,remote_port;u8 proto;};
struct airoha_acnt_pon_path{u32 wan_ip;};
struct airoha_foe_ipv4_tuple{u32 src_ip,dest_ip;u16 src_port,dest_port;};
struct airoha_foe_entry{u32 ib1;struct{struct airoha_foe_ipv4_tuple orig_tuple,new_tuple;}ipv4;};
'''
fixture='struct airoha_acnt_pon_fixture{bool armed,invalidated;struct airoha_acnt_pon_target target;struct airoha_acnt_pon_path path;long diag[2][AIROHA_PON_DIAG_MAX];};\n'
post=r'''
int main(void){
  struct airoha_acnt_pon_fixture f={.target={10,20,300,300,80,IPPROTO_TCP},.path={30}};
  struct airoha_foe_entry h={.ipv4={{10,20,300,80},{30,20,300,80}}};
  assert(!airoha_pon_diag_dir(&f,&h));f.armed=true;
  assert(airoha_pon_diag_dir(&f,&h)==1);
  for(int i=0;i<AIROHA_PON_DIAG_MAX;i++) {
    airoha_pon_diag_note(&f,0,i);airoha_pon_diag_note(&f,3,i);
    assert(f.diag[0][i]==0&&f.diag[1][i]==0);
    airoha_pon_diag_note(&f,1,i);
    assert(f.diag[0][i]==1&&f.diag[1][i]==0);
    airoha_pon_diag_note(&f,2,i);
    assert(f.diag[0][i]==1&&f.diag[1][i]==1);
  }
  h.ipv4.new_tuple.src_port++;assert(!airoha_pon_diag_dir(&f,&h));h.ipv4.new_tuple.src_port--;
  h.ib1=1;assert(!airoha_pon_diag_dir(&f,&h));h.ib1=8;assert(!airoha_pon_diag_dir(&f,&h));h.ib1=0;
  h.ipv4.orig_tuple=(struct airoha_foe_ipv4_tuple){20,30,80,300};
  h.ipv4.new_tuple=(struct airoha_foe_ipv4_tuple){20,10,80,300};
  assert(airoha_pon_diag_dir(&f,&h)==2);
  f.invalidated=true;assert(!airoha_pon_diag_dir(&f,&h));
  puts("26 label/index pairs; exact NAT direction, armed-and-valid/IPv4 HNAPT/TCP gate and counter scope passed");
}
'''
with tempfile.TemporaryDirectory() as d:
    src=Path(d)/'diag.c';exe=Path(d)/'diag'
    src.write_text(preamble+enum+fixture+native[a:b]+'\n'+extract('airoha_pon_diag_dir(')+'\n'+extract('airoha_pon_diag_note(')+post)
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
