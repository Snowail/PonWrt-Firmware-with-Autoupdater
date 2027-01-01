#!/usr/bin/env python3
"""Extract actual two-owner arming and target selection; mock native reads/locking."""
from pathlib import Path
import subprocess,tempfile
here=Path(__file__).resolve().parent
base=Path.home()/'ponwrt/v08-kernel-953-skyhigh/src/build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7581/linux-6.18.67'
rel=Path('drivers/net/ethernet/airoha')
with tempfile.TemporaryDirectory() as d:
    lab=Path(d);(lab/rel).mkdir(parents=True)
    for p in (base/rel).glob('*.[ch]'):(lab/rel/p.name).write_bytes(p.read_bytes())
    subprocess.run(['patch','--batch','--fuzz=0','-p1','-i',str(here.parent/'qdma-g2-pon-two-owner-lab.patch')],cwd=lab,check=True)
    full=(lab/rel/'airoha_ppe.c').read_text()
def function(name):
    start=full.index(name);start=full.rfind('\n',0,start)+1
    if name=='airoha_acnt_pon_select(':start=full.rfind('\n',0,start-1)+1
    end=full.index('\n}',start)+2
    return full[start:end]
code='\n'.join(function(n) for n in ('airoha_acnt_pon_target_valid(', 'airoha_acnt_pon_distinct(', 'airoha_ppe_g2_pon_arm(', 'airoha_ppe_g2_pon_validate(', 'airoha_acnt_pon_dir(', 'airoha_pon_diag_dir(', 'airoha_acnt_pon_select('))
pre=r'''
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <assert.h>
#include <errno.h>
#include <arpa/inet.h>
typedef uint8_t u8; typedef uint16_t u16;typedef uint32_t u32;typedef uint64_t u64;
#define U64_MAX UINT64_MAX
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define QDMA_ACNT_EN (1U<<31)
#define QDMA_ACNT_CPU_RX_EN (1U<<3)
#define REG_QDMA_ACNT_CFG 0x800
#define AIROHA_ACNT_PON_UP 125
#define AIROHA_ACNT_PON_DOWN 126
#define AIROHA_ACNT_PON_SECOND 124
#define AIROHA_FOE_IB1_BIND_PACKET_TYPE 0x7u
#define AIROHA_FOE_IB1_BIND_UDP 0x8u
#define PPE_PKT_TYPE_IPV4_HNAPT 0
#define FIELD_GET(m,v) ((m)&(v))
#define READ_ONCE(a) (a)
#define WRITE_ONCE(a,b) ((a)=(b))
#define smp_load_acquire(a) (*(a))
#define smp_store_release(a,b) (*(a)=(b))
#define rcu_access_pointer(p) (p)
#define atomic64_set(a,b) (*(a)=(b))
struct airoha_acnt_pon_target{u8 host_mac[6];u32 host_ip,remote_ip;u16 local_port,nat_port,remote_port;u8 proto;char ppp_name[16];};
struct airoha_acnt_pon_path{u32 wan_ip;int ppp_ifindex,pon_ifindex;u16 vlan,sid,gem;u8 tcont,peer_mac[6],local_mac[6];};
struct airoha_acnt_pon_fixture{bool allow,armed,invalidated,two_owner;struct airoha_acnt_pon_target target;struct airoha_acnt_pon_path path;u64 baseline_bytes[2][2],baseline_packets[2][2];long binds[2];};
struct airoha_qdma{bool acnt_observe,acnt_lab_owned,acnt_lab_requested,acnt_fault;u32 cfg;unsigned int reads,unstable_at;u64 b[3],p[3];};
struct airoha_eth{struct airoha_acnt_pon_fixture acnt_pon,acnt_pon_second;struct airoha_qdma qdma[2];void*npu;};
struct airoha_foe_ipv4_tuple{u32 src_ip,dest_ip;u16 src_port,dest_port;};
struct airoha_foe_entry{u32 ib1;struct{struct airoha_foe_ipv4_tuple orig_tuple,new_tuple;}ipv4;};
static int flow_offload_mutex,path_calls,drift_at;
static struct airoha_acnt_pon_path current;
static struct airoha_eth *watched;
static void mutex_lock(int*p){assert(!*p);*p=1;}
static void mutex_unlock(int*p){assert(*p);*p=0;}
static int airoha_acnt_pon_path(struct airoha_eth*e,const struct airoha_acnt_pon_target*t,struct airoha_acnt_pon_path*o){(void)e;(void)t;assert(flow_offload_mutex);*o=current;if(++path_calls==drift_at)o->sid++;return 0;}
static u32 airoha_qdma_rr(struct airoha_qdma*q,u32 r){assert(r==REG_QDMA_ACNT_CFG);return q->cfg;}
static int airoha_qdma_g2_read(struct airoha_qdma*q,unsigned slot,u64*b,u64*p){
 assert(slot>=124&&slot<=126&&flow_offload_mutex);
 assert(!watched->acnt_pon.armed&&!watched->acnt_pon_second.armed);
 q->reads++;*b=q->b[slot-124]+(q->reads==q->unstable_at);*p=q->p[slot-124];return 0;
}
static bool ether_addr_equal(const u8*a,const u8*b){return !memcmp(a,b,6);}
static bool is_valid_ether_addr(const u8*a){static const u8 z[6]={};return !(a[0]&1)&&!ether_addr_equal(a,z);}
'''
post=r'''
static void init(struct airoha_eth *e,bool two){
 memset(e,0,sizeof(*e));watched=e;e->acnt_pon.allow=true;e->acnt_pon.two_owner=two;
 for(unsigned q=0;q<2;q++){
  e->qdma[q].acnt_observe=true;e->qdma[q].cfg=QDMA_ACNT_EN|QDMA_ACNT_CPU_RX_EN;
  for(unsigned s=0;s<3;s++){e->qdma[q].b[s]=3000+q*3+s;e->qdma[q].p[s]=5000+q*3+s;}
 }
 path_calls=drift_at=0;
}
static struct airoha_foe_entry make(struct airoha_acnt_pon_target*t,bool down){
 struct airoha_foe_entry h={};
 h.ib1=t->proto==IPPROTO_UDP?8:0;
 if(down){
  h.ipv4.orig_tuple=(struct airoha_foe_ipv4_tuple){t->remote_ip,current.wan_ip,t->remote_port,t->nat_port};
  h.ipv4.new_tuple=(struct airoha_foe_ipv4_tuple){t->remote_ip,t->host_ip,t->remote_port,t->local_port};
 }else{
  h.ipv4.orig_tuple=(struct airoha_foe_ipv4_tuple){t->host_ip,t->remote_ip,t->local_port,t->remote_port};
  h.ipv4.new_tuple=(struct airoha_foe_ipv4_tuple){current.wan_ip,t->remote_ip,t->nat_port,t->remote_port};
 }
 return h;
}
int main(void){
 struct airoha_acnt_pon_target a={.host_mac={2,1,2,3,4,5},.host_ip=0x0a000002,.remote_ip=0xcb007102,.local_port=31000,.nat_port=31000,.remote_port=5201,.proto=IPPROTO_TCP,.ppp_name="pppoe-test"};
 struct airoha_acnt_pon_target b=a,tmp;
 b.host_mac[5]++;b.host_ip++;b.local_port++;b.nat_port++;b.proto=IPPROTO_UDP;
 current=(struct airoha_acnt_pon_path){.wan_ip=0x64400002,.ppp_ifindex=3,.pon_ifindex=4,.vlan=81,.sid=1234,.gem=1024,.tcont=2,.peer_mac={2,3,4,5,6,7},.local_mac={2,6,7,8,9,10}};
 struct airoha_eth eth;init(&eth,true);
 assert(airoha_ppe_g2_pon_arm(&eth,&a,NULL)==-EINVAL);
 for(unsigned i=0;i<5;i++){
  tmp=b;switch(i){case 0:memcpy(tmp.host_mac,a.host_mac,6);break;case 1:tmp.host_ip=a.host_ip;break;case 2:tmp.nat_port=a.nat_port;break;case 3:tmp.remote_ip=a.host_ip;break;case 4:strcpy(tmp.ppp_name,"different");break;}
  assert(airoha_ppe_g2_pon_arm(&eth,&a,&tmp)==-EINVAL);
 }
 tmp=b;tmp.remote_ip=current.wan_ip;assert(airoha_ppe_g2_pon_arm(&eth,&a,&tmp)==-EOPNOTSUPP);
 eth.qdma[1].unstable_at=6;assert(airoha_ppe_g2_pon_arm(&eth,&a,&b)==-EBUSY);
 assert(!eth.acnt_pon.armed&&!eth.acnt_pon_second.armed);
 init(&eth,true);drift_at=2;assert(airoha_ppe_g2_pon_arm(&eth,&a,&b)==-ESTALE);
 assert(!eth.acnt_pon.armed&&!eth.acnt_pon_second.armed);
 init(&eth,true);assert(!airoha_ppe_g2_pon_arm(&eth,&a,&b));
 assert(eth.acnt_pon.armed&&eth.acnt_pon_second.armed);
 for(unsigned q=0;q<2;q++){
  assert(eth.qdma[q].reads==6);
  assert(eth.acnt_pon.baseline_bytes[q][0]==eth.qdma[q].b[1]);
  assert(eth.acnt_pon.baseline_bytes[q][1]==eth.qdma[q].b[2]);
  assert(eth.acnt_pon_second.baseline_bytes[q][0]==eth.qdma[q].b[0]);
 }
 assert(airoha_ppe_g2_pon_arm(&eth,&a,&b)==-EBUSY);
 for(unsigned down=0;down<2;down++){
  struct airoha_foe_entry fa=make(&a,down),fb=make(&b,down);
  assert(airoha_acnt_pon_select(&eth,&fa)==&eth.acnt_pon);
  assert(airoha_acnt_pon_select(&eth,&fb)==&eth.acnt_pon_second);
  fb.ib1^=8;assert(!airoha_acnt_pon_select(&eth,&fb));
  fa.ipv4.new_tuple.src_port++;assert(!airoha_acnt_pon_select(&eth,&fa));
 }
 path_calls=0;drift_at=1;airoha_ppe_g2_pon_validate(&eth);
 struct airoha_foe_entry fa=make(&a,false),fb=make(&b,false);
 assert(!airoha_acnt_pon_select(&eth,&fa)&&!airoha_acnt_pon_select(&eth,&fb));
 init(&eth,false);assert(airoha_ppe_g2_pon_arm(&eth,&a,&b)==-EINVAL);
 assert(!airoha_ppe_g2_pon_arm(&eth,&a,NULL));
 assert(eth.acnt_pon.armed&&!eth.acnt_pon_second.armed);
 assert(airoha_acnt_pon_select(&eth,&fa)==&eth.acnt_pon&&!airoha_acnt_pon_select(&eth,&fb));
 puts("atomic dual publication; reject overlap and unstable secondary baseline; exact up/down owner select, global invalidation, no re-arm and unchanged single mode passed");
}
'''
with tempfile.TemporaryDirectory() as d:
    src=Path(d)/'two.c';exe=Path(d)/'two'
    src.write_text(pre+code+post)
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-sign-compare',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
