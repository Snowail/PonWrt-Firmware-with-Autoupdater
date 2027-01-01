#!/usr/bin/env python3
"""Host compile actual candidate parser with bounded fragmented skb mock."""
from pathlib import Path
import re,subprocess,tempfile,ast
here=Path(__file__).resolve().parent
r6=Path.home()/'ponwrt/v08-kernel-953-skyhigh/src/build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7581/linux-6.18.67'
rel=Path('drivers/net/ethernet/airoha')
with tempfile.TemporaryDirectory() as d:
    lab=Path(d);(lab/rel).mkdir(parents=True)
    for p in (r6/rel).glob('*.[ch]'):(lab/rel/p.name).write_bytes(p.read_bytes())
    subprocess.run(['patch','--batch','--fuzz=0','-p1','-i',str(here.parent/'qdma-g2-pon-rx-scatter-lab.patch')],cwd=lab,check=True)
    full=(lab/rel/'airoha_ppe.c').read_text()
    hdr=(lab/rel/'airoha_eth.h').read_text()
    dbg=(lab/rel/'airoha_ppe_debugfs.c').read_text()
def function(name):
    start=full.index(name);start=full.rfind('\n',0,start)+1
    # The shape function has separate return type line.
    if name=='airoha_acnt_pon_rx_shape(':start=full.rfind('\n',0,start-1)+1
    end=full.index('\n}',start)+2
    return full[start:end]
enum=re.search(r'enum airoha_pon_diag_stage \{.*?\n\};',hdr,re.S).group()
stages=re.findall(r'AIROHA_PON_DIAG_(\w+)',enum)[:-1]
assert len(stages)==30 and len(stages)==len(set(stages))
for st in stages:assert dbg.count('[AIROHA_PON_DIAG_'+st+'] = "'+st.lower()+'"')==1
# Preserve old fixture target/packet semantics but use independent bounded skb implementation.
pre=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <arpa/inet.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint16_t __be16;
#define ETH_ALEN 6
#define ETH_HLEN 14
#define VLAN_HLEN 4
#define VLAN_VID_MASK 0xfff
#define ETH_P_8021Q 0x8100
#define ETH_P_PPP_SES 0x8864
#define ETH_P_IP 0x0800
#define PPPOE_SES_HLEN 8
#define PPP_IP 0x21
struct airoha_acnt_pon_target{u8 host_mac[6];u32 host_ip,remote_ip;u16 local_port,nat_port,remote_port;u8 proto;};
struct airoha_acnt_pon_path{u32 wan_ip;int ppp_ifindex,pon_ifindex;u16 vlan,sid,gem;u8 tcont,peer_mac[6],local_mac[6];};
struct airoha_acnt_pon_fixture{struct airoha_acnt_pon_target target;struct airoha_acnt_pon_path path;};
struct airoha_foe_ipv4_tuple{u32 src_ip,dest_ip;u16 src_port,dest_port;};
struct net{int n;};static struct net init_net;
struct net_device{int ifindex;struct net *net;};
struct ethhdr{u8 h_dest[6],h_source[6];__be16 h_proto;};
struct vlan_hdr{__be16 h_vlan_TCI,h_vlan_encapsulated_proto;};
struct iphdr{u8 ihl:4,version:4;u8 tos;u16 tot_len,id,frag_off;u8 ttl,protocol;u16 check;u32 saddr,daddr;};
struct sk_buff{struct net_device*dev;bool mac,gso;unsigned len,headlen,headroom;int macoff;u8 macbuf[14],head[128],frag[128];};
static bool skb_mac_header_was_set(struct sk_buff*s){return s->mac;}
static bool skb_is_gso(struct sk_buff*s){return s->gso;}
static bool skb_is_nonlinear(struct sk_buff*s){return s->headlen<s->len;}
static unsigned skb_headroom(struct sk_buff*s){return s->headroom;}
static unsigned skb_headlen(struct sk_buff*s){return s->headlen;}
static int skb_mac_offset(struct sk_buff*s){return s->macoff;}
static bool net_eq(struct net*a,struct net*b){return a==b;}
static struct net*dev_net(struct net_device*d){return d->net;}
static bool ether_addr_equal(const u8*a,const u8*b){return !memcmp(a,b,6);}
static u16 get_unaligned_be16(const u8*p){return ((u16)p[0]<<8)|p[1];}
static bool ip_is_fragment(const struct iphdr*p){return ntohs(p->frag_off)&0x3fff;}
static unsigned copies,frag_copies;
static int skb_copy_bits(struct sk_buff*s,int off,void*d,int n){
 u8 *out=d;copies++;
 if(off<-(int)s->headroom||off>(int)s->len-n||off<-14)return -1;
 for(int i=0;i<n;i++,off++){
  if(off<0)out[i]=s->macbuf[off+14];
  else if((unsigned)off<s->headlen)out[i]=s->head[off];
  else {out[i]=s->frag[off-s->headlen];frag_copies++;}
 }
 return 0;
}
'''
post=r'''
static void be16(u8*p,u16 x){p[0]=x>>8;p[1]=x&255;}
static void make(struct sk_buff*s,const struct airoha_acnt_pon_fixture*f,const struct airoha_foe_ipv4_tuple*o,bool down,unsigned head){
 u8 raw[128]={};unsigned off=down?12:0;unsigned l4=f->target.proto==IPPROTO_TCP?20:8;
 struct iphdr ip={.version=4,.ihl=5,.tot_len=htons(20+l4),.protocol=f->target.proto,.saddr=htonl(o->src_ip),.daddr=htonl(o->dest_ip)};
 struct ethhdr eh={.h_proto=htons(down?ETH_P_8021Q:ETH_P_IP)};
 memcpy(eh.h_source,down?f->path.peer_mac:f->target.host_mac,6);memcpy(eh.h_dest,f->path.local_mac,6);
 if(down){be16(raw,f->path.vlan);be16(raw+2,ETH_P_PPP_SES);raw[4]=0x11;be16(raw+6,f->path.sid);be16(raw+8,22+l4);be16(raw+10,PPP_IP);}
 memcpy(raw+off,&ip,sizeof(ip));be16(raw+off+20,o->src_port);be16(raw+off+22,o->dest_port);
 s->len=off+20+l4;s->mac=true;s->gso=false;s->macoff=-14;s->headroom=14;
 s->headlen=head<s->len?head:s->len;memcpy(s->macbuf,&eh,14);
 memcpy(s->head,raw,s->headlen);memcpy(s->frag,raw+s->headlen,s->len-s->headlen);
}
int main(void){
 struct airoha_acnt_pon_fixture f={.target={.host_mac={2,1,2,3,4,5},.host_ip=10,.remote_ip=20,.local_port=300,.nat_port=300,.remote_port=80,.proto=IPPROTO_TCP},
 .path={.wan_ip=30,.pon_ifindex=4,.vlan=81,.sid=1234,.gem=1024,.peer_mac={2,3,4,5,6,7},.local_mac={2,6,7,8,9,10}}};
 struct airoha_foe_ipv4_tuple up={10,20,300,80},down={20,30,80,300};
 struct net_device lan={.ifindex=1,.net=&init_net},pon={.ifindex=4,.net=&init_net};struct sk_buff s={.dev=&lan};
 for(unsigned proto=0;proto<2;proto++){
  f.target.proto=proto?IPPROTO_UDP:IPPROTO_TCP;
  for(unsigned h=0;h<=60;h++){
   make(&s,&f,&up,false,h);frag_copies=0;
   assert(airoha_acnt_pon_rx_shape(&s,false)==AIROHA_PON_DIAG_MAX);
   assert(airoha_acnt_pon_rx_tuple(&s,&f,&up,false,false,0));
   if(h<24)assert(frag_copies>0);
   s.gso=true;assert(airoha_acnt_pon_rx_shape(&s,false)==AIROHA_PON_DIAG_BIND_RX_GSO);
   assert(!airoha_acnt_pon_rx_tuple(&s,&f,&up,false,false,0));
  }
 }
 f.target.proto=IPPROTO_TCP;
 make(&s,&f,&up,false,12);s.frag[8]^=1;assert(!airoha_acnt_pon_rx_tuple(&s,&f,&up,false,false,0));
 make(&s,&f,&up,false,12);s.macbuf[6]^=1;assert(!airoha_acnt_pon_rx_tuple(&s,&f,&up,false,false,0));
 make(&s,&f,&up,false,12);s.len=39;assert(!airoha_acnt_pon_rx_tuple(&s,&f,&up,false,false,0));
 make(&s,&f,&up,false,12);s.headroom=13;copies=0;assert(airoha_acnt_pon_rx_shape(&s,false)==AIROHA_PON_DIAG_BIND_RX_OTHER);
 assert(!airoha_acnt_pon_rx_tuple(&s,&f,&up,false,false,0)&&copies==0);
 make(&s,&f,&up,false,12);s.macoff=4;copies=0;assert(!airoha_acnt_pon_rx_tuple(&s,&f,&up,false,false,0)&&copies==0);
 make(&s,&f,&up,false,12);s.mac=false;assert(!airoha_acnt_pon_rx_tuple(&s,&f,&up,false,false,0));
 s.dev=&pon;make(&s,&f,&down,true,128);assert(airoha_acnt_pon_rx_tuple(&s,&f,&down,true,true,1024));
 assert(!airoha_acnt_pon_rx_tuple(&s,&f,&down,true,true,1025));
 make(&s,&f,&down,true,30);assert(airoha_acnt_pon_rx_shape(&s,true)==AIROHA_PON_DIAG_BIND_RX_NONLINEAR_REJECT);
 assert(!airoha_acnt_pon_rx_tuple(&s,&f,&down,true,true,1024));
 puts("scatter: 122 TCP/UDP head splits; GSO excluded, bad fragment MAC/port/length/headroom rejected, downstream GEM/scatter gate preserved");
}
'''
with tempfile.TemporaryDirectory() as d:
    src=Path(d)/'parser.c'; exe=Path(d)/'parser'
    src.write_text(pre+enum+'\n'+function('airoha_acnt_pon_rx_shape(')+'\n'+function('airoha_acnt_pon_rx_tuple(')+post)
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-sign-compare',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
