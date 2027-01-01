#!/usr/bin/env python3
"""Compile actual runtime arm, NAT direction and PON RX parser under mock MMIO."""
from pathlib import Path
import subprocess,tempfile
here=Path(__file__).resolve().parent
p=(here.parent/'qdma-g2-pon-owner-lab.patch').read_text()
added='\n'.join(l[1:] for l in p.splitlines() if l.startswith('+') and not l.startswith('+++'))
base=Path.home()/'ponwrt/v092-kernel-matrix/an7583-src/build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7583/linux-6.18.67'
with tempfile.TemporaryDirectory() as temp:
    lab=Path(temp)
    rel=Path('drivers/net/ethernet/airoha')
    (lab/rel).mkdir(parents=True)
    for src in (base/rel).glob('*.[ch]'):
        (lab/rel/src.name).write_bytes(src.read_bytes())
    for name in ('qdma-g2-observe.patch','qdma-g2-activation-lab.patch','qdma-g2-pon-owner-lab.patch'):
        subprocess.run(['patch','-p1','-i',str(here.parent/name)],cwd=lab,check=True,stdout=subprocess.DEVNULL)
    full=(lab/rel/'airoha_ppe.c').read_text()
def function(name):
    start=full.index(name);start=full.rfind('\n',0,start)+1
    end=full.index('\n}',start)+2
    return full[start:end]
code='\n'.join(function(n) for n in ('airoha_acnt_pon_target_valid(', 'airoha_ppe_g2_pon_arm(', 'airoha_ppe_g2_pon_validate(', 'airoha_acnt_pon_dir(', 'airoha_acnt_pon_rx_tuple('))
pre=r'''
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
#include <arpa/inet.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;typedef uint64_t u64;
typedef uint16_t __be16;
#define ETH_ALEN 6
#define ETH_HLEN 14
#define VLAN_HLEN 4
#define VLAN_VID_MASK 0xfff
#define ETH_P_8021Q 0x8100
#define ETH_P_PPP_SES 0x8864
#define ETH_P_IP 0x0800
#define PPPOE_SES_HLEN 8
#define PPP_IP 0x21
#define U64_MAX UINT64_MAX
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define QDMA_ACNT_EN (1U<<31)
#define QDMA_ACNT_CPU_RX_EN (1U<<3)
#define REG_QDMA_ACNT_CFG 0x800
#define AIROHA_ACNT_PON_UP 125
#define AIROHA_ACNT_PON_DOWN 126
#define READ_ONCE(a) (a)
#define WRITE_ONCE(a,b) ((a)=(b))
#define smp_load_acquire(a) (*(a))
#define smp_store_release(a,b) (*(a)=(b))
#define rcu_access_pointer(p) (p)
#define atomic64_set(a,b) (*(a)=(b))
struct airoha_qdma {bool acnt_observe,acnt_lab_owned,acnt_lab_requested,acnt_fault;u32 cfg;unsigned int reads, unstable_at;u64 b[2],p[2];};
struct airoha_acnt_pon_target{u8 host_mac[6];u32 host_ip,remote_ip;u16 local_port,nat_port,remote_port;u8 proto;char ppp_name[16];};
struct airoha_acnt_pon_path{u32 wan_ip;int ppp_ifindex,pon_ifindex;u16 vlan,sid,gem;u8 tcont,peer_mac[6],local_mac[6];};
struct airoha_acnt_pon_fixture{bool allow,armed,invalidated;struct airoha_acnt_pon_target target;struct airoha_acnt_pon_path path;u64 baseline_bytes[2][2],baseline_packets[2][2];long binds[2];};
struct airoha_eth {struct airoha_acnt_pon_fixture acnt_pon;struct airoha_qdma qdma[2];void *npu;};
struct airoha_foe_ipv4_tuple {u32 src_ip,dest_ip;u16 src_port,dest_port;};
struct net {int x;};static struct net init_net;
struct net_device {int ifindex;struct net *net;};
struct ethhdr {u8 h_dest[6],h_source[6];__be16 h_proto;};
struct vlan_hdr {__be16 h_vlan_TCI,h_vlan_encapsulated_proto;};
struct iphdr {u8 ihl:4,version:4;u8 tos;u16 tot_len,id,frag_off;u8 ttl,protocol;u16 check;u32 saddr,daddr;};
struct sk_buff {struct net_device *dev;bool mac,nonlinear,gso;unsigned int len;struct ethhdr eh;u8 data[128];};
static int flow_offload_mutex,path_calls,drift_at;
static struct airoha_acnt_pon_path current;
static void mutex_lock(int *p){assert(!*p);*p=1;}
static void mutex_unlock(int *p){assert(*p);*p=0;}
static int airoha_acnt_pon_path(struct airoha_eth *e,const struct airoha_acnt_pon_target *t,struct airoha_acnt_pon_path *o){
 (void)e;(void)t;assert(flow_offload_mutex);*o=current;if(++path_calls==drift_at)o->sid++;return 0;
}
static u32 airoha_qdma_rr(struct airoha_qdma*q,u32 r){assert(r==REG_QDMA_ACNT_CFG);return q->cfg;}
static int airoha_qdma_g2_read(struct airoha_qdma*q,unsigned int slot,u64*b,u64*p){assert(slot>=125&&slot<=126);q->reads++;*b=q->b[slot-125]+(q->reads==q->unstable_at);*p=q->p[slot-125];return 0;}
static bool ether_addr_equal(const u8*a,const u8*b){return !memcmp(a,b,6);}
static bool is_valid_ether_addr(const u8*a){static const u8 z[6]={};return !(a[0]&1)&&!ether_addr_equal(a,z);}
static bool net_eq(struct net*a,struct net*b){return a==b;}
static struct net*dev_net(struct net_device*d){return d->net;}
static bool skb_mac_header_was_set(struct sk_buff*s){return s->mac;}
static bool skb_is_nonlinear(struct sk_buff*s){return s->nonlinear;}
static bool skb_is_gso(struct sk_buff*s){return s->gso;}
static struct ethhdr*eth_hdr(struct sk_buff*s){return &s->eh;}
static int skb_mac_offset(struct sk_buff*s){(void)s;return -14;}
static int skb_copy_bits(struct sk_buff*s,int off,void*d,size_t n){if(off<0||(size_t)off+n>s->len)return -1;memcpy(d,s->data+off,n);return 0;}
static u16 get_unaligned_be16(const u8*p){return ((u16)p[0]<<8)|p[1];}
static bool ip_is_fragment(const struct iphdr*p){return ntohs(p->frag_off)&0x3fff;}
'''
post=r'''
static void be16(u8*p,u16 x){p[0]=x>>8;p[1]=x&255;}
static void packet(struct sk_buff*s,const struct airoha_acnt_pon_fixture*f,const struct airoha_foe_ipv4_tuple*o,bool down){
 unsigned int off=down?12:0;
 struct iphdr ip={.version=4,.ihl=5,.tot_len=htons(28),.protocol=f->target.proto,.saddr=htonl(o->src_ip),.daddr=htonl(o->dest_ip)};
 memset(s->data,0,sizeof(s->data));s->len=off+28;s->mac=true;s->nonlinear=false;s->gso=false;
 s->eh.h_proto=htons(down?ETH_P_8021Q:ETH_P_IP);
 memcpy(s->eh.h_source,down?f->path.peer_mac:f->target.host_mac,6);
 memcpy(s->eh.h_dest,f->path.local_mac,6);
 if(down){be16(s->data,f->path.vlan);be16(s->data+2,ETH_P_PPP_SES);s->data[4]=0x11;be16(s->data+6,f->path.sid);be16(s->data+8,30);be16(s->data+10,PPP_IP);}
 memcpy(s->data+off,&ip,sizeof(ip));be16(s->data+off+20,o->src_port);be16(s->data+off+22,o->dest_port);
}
int main(void){
 struct airoha_acnt_pon_target t={.host_mac={2,1,2,3,4,5},.host_ip=0xc0a80102,.remote_ip=0xcb007102,.local_port=31000,.nat_port=31000,.remote_port=5201,.proto=IPPROTO_UDP,.ppp_name="pppoe-test"};
 current=(struct airoha_acnt_pon_path){.wan_ip=0x64400002,.ppp_ifindex=3,.pon_ifindex=4,.vlan=81,.sid=1234,.gem=1024,.tcont=2,.peer_mac={2,3,4,5,6,7},.local_mac={2,6,7,8,9,10}};
 struct airoha_eth eth={};struct airoha_acnt_pon_fixture*f=&eth.acnt_pon;
 assert(airoha_ppe_g2_pon_arm(&eth,&t)==-EINVAL);
 f->allow=true;
 for(int i=0;i<2;i++){eth.qdma[i].acnt_observe=true;eth.qdma[i].cfg=QDMA_ACNT_EN|QDMA_ACNT_CPU_RX_EN;eth.qdma[i].b[0]=5490581958037837044ULL;eth.qdma[i].b[1]=3172520635607469415ULL;eth.qdma[i].p[0]=1806465906894871212ULL;eth.qdma[i].p[1]=12279757700948788667ULL;}
 eth.qdma[1].cfg=0;assert(airoha_ppe_g2_pon_arm(&eth,&t)==-EBUSY);
 eth.qdma[1].cfg=QDMA_ACNT_EN|QDMA_ACNT_CPU_RX_EN;
 eth.qdma[0].reads=0;eth.qdma[0].unstable_at=2;assert(airoha_ppe_g2_pon_arm(&eth,&t)==-EBUSY);eth.qdma[0].unstable_at=0;
 path_calls=0;drift_at=2;assert(airoha_ppe_g2_pon_arm(&eth,&t)==-ESTALE);drift_at=0;
 assert(!f->armed&&!flow_offload_mutex);assert(!airoha_ppe_g2_pon_arm(&eth,&t));assert(f->armed);
 assert(f->baseline_bytes[0][0]==5490581958037837044ULL);
 assert(airoha_ppe_g2_pon_arm(&eth,&t)==-EBUSY);
 struct airoha_foe_ipv4_tuple up={t.host_ip,t.remote_ip,t.local_port,t.remote_port},
 un={f->path.wan_ip,t.remote_ip,t.nat_port,t.remote_port},
 dn={t.remote_ip,t.host_ip,t.remote_port,t.local_port},
 down={t.remote_ip,f->path.wan_ip,t.remote_port,t.nat_port};
 assert(airoha_acnt_pon_dir(&t,&f->path,&up,&un)==1);
 assert(airoha_acnt_pon_dir(&t,&f->path,&down,&dn)==2);
 un.src_port++;assert(!airoha_acnt_pon_dir(&t,&f->path,&up,&un));un.src_port--;
 dn.dest_ip++;assert(!airoha_acnt_pon_dir(&t,&f->path,&down,&dn));dn.dest_ip--;
 struct net_device lan={.ifindex=1,.net=&init_net},pon={.ifindex=4,.net=&init_net};
 struct sk_buff s={.dev=&lan};packet(&s,f,&up,false);
 assert(airoha_acnt_pon_rx_tuple(&s,f,&up,false,false,0));
 assert(!airoha_acnt_pon_rx_tuple(&s,f,&up,false,true,0));
 s.eh.h_source[1]^=1;assert(!airoha_acnt_pon_rx_tuple(&s,f,&up,false,false,0));
 s.dev=&pon;packet(&s,f,&down,true);
 assert(airoha_acnt_pon_rx_tuple(&s,f,&down,true,true,1024));
 assert(!airoha_acnt_pon_rx_tuple(&s,f,&down,true,false,1024));
 assert(!airoha_acnt_pon_rx_tuple(&s,f,&down,true,true,1025));
 for(int n=0;n<8;n++){
  packet(&s,f,&down,true);
  switch(n){case 0:s.data[1]^=1;break;case 1:s.data[6]^=1;break;case 2:s.data[10]^=1;break;case 3:s.data[8]^=1;break;case 4:s.eh.h_dest[1]^=1;break;case 5:s.data[32]^=1;break;case 6:s.nonlinear=true;break;case 7:s.gso=true;break;}
  assert(!airoha_acnt_pon_rx_tuple(&s,f,&down,true,true,1024));
 }
 path_calls=0;drift_at=1;airoha_ppe_g2_pon_validate(&eth);assert(f->invalidated);
 assert(airoha_ppe_g2_pon_arm(&eth,&t)==-EBUSY);
 puts("PON mock: arbitrary stable baseline, exact CFG, one-shot, path drift, full NAT inverse, RX GEM/VLAN/SID/PPP/IP/port/MAC/GSO guards passed");
}
'''
assert 'u32p_replace_bits(&e->data.ipv4.l2.meter, slot,' in added
assert 'e->data.ipv4.l2.meter = saved;' in added
assert 'acnt_matches == 1' in added and 'state == AIROHA_FOE_STATE_UNBIND' in added
assert 'REG_QDMA_ACNT_CFG, QDMA_ACNT_EN' not in added
with tempfile.TemporaryDirectory() as d:
    src=Path(d)/'test.c';exe=Path(d)/'test'
    src.write_text(pre+code+post)
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Wno-sign-compare','-Werror',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
