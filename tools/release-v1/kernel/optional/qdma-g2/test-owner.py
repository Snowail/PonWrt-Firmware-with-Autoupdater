#!/usr/bin/env python3
"""Compile actual optional driver rules under deterministic fake netdev/MIB."""
from pathlib import Path
import subprocess,tempfile
here=Path(__file__).resolve().parent
p=(here.parent/'qdma-g2-static-owner-lab.patch').read_text()
added='\n'.join(l[1:] for l in p.splitlines() if l.startswith('+') and not l.startswith('+++'))
def func(name):
    start=added.index(name)
    start=added.rfind('\n',0,start)+1
    end=added.index('\n}',start)+2
    return added[start:end]
code='\n'.join(func(n) for n in ('airoha_qdma_g2_test_start(', 'airoha_ppe_g2_test_port(', 'airoha_ppe_g2_test_prepare(', 'airoha_ppe_g2_test_bind('))
pre=r'''
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#include <stdio.h>
#include <arpa/inet.h>
typedef uint8_t u8; typedef int8_t s8; typedef uint32_t u32; typedef uint64_t u64;
#define ETH_ALEN 6
#define U64_MAX UINT64_MAX
#define U32_MAX UINT32_MAX
#define U16_MAX UINT16_MAX
#define CONFIG_NET_AIROHA_FLOW_STATS 0
#define IS_ENABLED(x) (x)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define WRITE_ONCE(a,b) ((a)=(b))
#define READ_ONCE(a) (a)
#define QDMA_ACNT_EN (1U<<31)
#define QDMA_ACNT_CPU_RX_EN (1U<<3)
#define REG_QDMA_ACNT_CFG 0x800
#define AIROHA_ACNT_TEST_UP 125
#define AIROHA_ACNT_TEST_DOWN 126
#define AIROHA_FOE_IB1_BIND_PACKET_TYPE (7U<<25)
#define AIROHA_FOE_IB1_BIND_TTL (1U<<24)
#define AIROHA_FOE_IB1_BIND_PPPOE (1U<<22)
#define AIROHA_FOE_IB1_BIND_VLAN_LAYER (15U<<16)
#define PPE_PKT_TYPE_IPV4_HNAPT 0
#define AIROHA_FOE_IB2_PSE_QOS (1U<<9)
#define AIROHA_FOE_IB2_MULTICAST (1U<<11)
#define AIROHA_FOE_IB2_PSE_PORT (15U<<5)
#define FE_PSE_PORT_GDM1 1
#define FE_PSE_PORT_GDM4 4
#define FIELD_GET(mask,x) (((x)&(mask))>>__builtin_ctz(mask))
#define ETH_P_IP 0x0800
#define FLOW_DISSECTOR_KEY_IPV4_ADDRS 0
#define FLOW_DISSECTOR_KEY_PORTS 1
#define FLOW_DISSECTOR_KEY_META 2
#define METADATA_HW_PORT_MUX 1
#define rcu_access_pointer(p) (p)
struct airoha_gdm_port { int id; };
struct airoha_gdm_dev { int nbq; bool valid,lan; struct airoha_gdm_port *port; };
struct net { int x; }; static struct net init_net;
struct net_device { int ifindex, port; struct net *net; struct airoha_gdm_dev *priv; struct net_device *conduit; };
struct device_node {bool qualified, malformed;u32 host_ip,peer_ip,peer_port;u8 host_mac[6],peer_mac[6];};
struct device {struct device_node *of_node;};
struct airoha_qdma {bool acnt_observe,acnt_lab_requested,acnt_lab_owned,acnt_fault;u32 cfg;u64 bytes[2],pkts[2];int reads, fail_at, unstable_at;};
struct airoha_acnt_test_owner {bool ready;u8 host_mac[6],peer_mac[6];u32 host_ip,peer_ip,peer_port;u64 baseline_bytes[2][2],baseline_packets[2][2];long binds[2];};
struct airoha_eth {struct device *dev;struct airoha_qdma qdma[2];struct airoha_acnt_test_owner acnt_test;void *npu;};
struct airoha_foe_ipv4_tuple {u32 src_ip,dest_ip;uint16_t src_port,dest_port;};
struct airoha_foe_entry {u32 ib1;struct {struct airoha_foe_ipv4_tuple orig_tuple,new_tuple;u32 ib2;struct {u32 meter;struct {u32 dest_mac_hi;uint16_t dest_mac_lo;}common;}l2;}ipv4;};
struct airoha_flow_table_entry {struct airoha_foe_entry data;struct airoha_gdm_dev *egress_dev;int acnt_test_ingress;s8 acnt_test_dsa;u8 acnt_test_dir;};
struct addr {u32 src,dst;}; struct ports {uint16_t src,dst;}; struct meta {int ingress_ifindex;};
struct flow_match_ipv4_addrs {struct addr *mask;};
struct flow_match_ports {struct ports *mask;};
struct flow_match_meta {struct meta *key,*mask;};
struct flow_rule {bool is_bridge;unsigned keys;struct addr addr;struct ports ports;struct meta meta,mask;};
struct metadata_dst {int type;union{struct{int port_id;}port_info;}u;};
struct ethhdr {u8 h_source[6];};
struct sk_buff {struct net_device *dev;uint16_t protocol;bool mac;struct metadata_dst *md;struct ethhdr eth;};
static struct net_device *in_map[8];
static inline bool net_eq(struct net *a,struct net *b){return a==b;}
static inline struct net *dev_net(struct net_device *d){return d->net;}
static inline void *netdev_priv(struct net_device *d){return d->priv;}
static inline bool airoha_is_valid_gdm_dev(struct airoha_eth *e,struct airoha_gdm_dev *d){(void)e;return d&&d->valid;}
static inline bool airoha_is_lan_gdm_dev(struct airoha_gdm_dev *d){return d->lan;}
static inline int airoha_get_dsa_port(struct net_device **d){int p=(*d)->port;if(p>=0)*d=(*d)->conduit;return p;}
static inline struct net_device *dev_get_by_index(struct net *n,int i){(void)n;return i>0&&i<8?in_map[i]:NULL;}
static inline void dev_put(struct net_device *d){(void)d;}
static inline bool flow_rule_match_key(struct flow_rule *r,unsigned int k){return r->keys&(1U<<k);}
static inline void flow_rule_match_ipv4_addrs(struct flow_rule *r,struct flow_match_ipv4_addrs *o){o->mask=&r->addr;}
static inline void flow_rule_match_ports(struct flow_rule *r,struct flow_match_ports *o){o->mask=&r->ports;}
static inline void flow_rule_match_meta(struct flow_rule *r,struct flow_match_meta *o){o->key=&r->meta;o->mask=&r->mask;}
static inline bool ether_addr_equal(const u8 *a,const u8 *b){return !memcmp(a,b,6);}
static inline bool is_valid_ether_addr(const u8 *a){static const u8 zero[6]={0};return !(a[0]&1)&&!ether_addr_equal(a,zero);}
static inline uint16_t get_unaligned_be16(const u8 *p){return (p[0]<<8)|p[1];}
static inline u32 get_unaligned_be32(const u8 *p){return ((u32)p[0]<<24)|((u32)p[1]<<16)|((u32)p[2]<<8)|p[3];}
static inline bool skb_mac_header_was_set(struct sk_buff *s){return s->mac;}
static inline struct ethhdr *eth_hdr(struct sk_buff *s){return &s->eth;}
static inline struct metadata_dst *skb_metadata_dst(struct sk_buff *s){return s->md;}
static inline bool of_property_read_bool(struct device_node *n,const char *k){(void)k;return n->qualified;}
static inline int of_property_read_u32(struct device_node *n,const char *k,u32 *v){
 if(n->malformed)return -1;
 *v=strstr(k,"host-ip")?n->host_ip:strstr(k,"peer-ip")?n->peer_ip:n->peer_port;return 0;
}
static inline int of_property_count_u8_elems(struct device_node *n,const char *k){(void)k;return n->malformed?5:6;}
static inline int of_property_read_u8_array(struct device_node *n,const char *k,u8 *v,int len){memcpy(v,strstr(k,"host")?n->host_mac:n->peer_mac,len);return 0;}
static inline u32 airoha_qdma_rr(struct airoha_qdma *q,u32 r){assert(r==REG_QDMA_ACNT_CFG);return q->cfg;}
static inline int airoha_qdma_g2_read(struct airoha_qdma *q,unsigned int slot,u64 *b,u64 *p){
 assert(slot>=125&&slot<=126);q->reads++;
 if(q->fail_at==q->reads)return -1;
 *b=q->bytes[slot-125]+(q->unstable_at==q->reads);*p=q->pkts[slot-125];return 0;
}
#define atomic64_set(addr,val) (*(addr)=val)
#define dev_info(d,...) ((void)(d))
'''
post=r'''
static void fill(struct airoha_flow_table_entry *e,struct airoha_eth *eth,bool up){
 struct airoha_acnt_test_owner *t=&eth->acnt_test;
 memset(e,0,sizeof(*e));e->data.ib1=AIROHA_FOE_IB1_BIND_TTL;
 e->data.ipv4.ib2=AIROHA_FOE_IB2_PSE_QOS|((up?FE_PSE_PORT_GDM1:FE_PSE_PORT_GDM4)<<5);
 struct airoha_foe_ipv4_tuple tuple={up?t->host_ip:t->peer_ip,up?t->peer_ip:t->host_ip,1000,2000};
 e->data.ipv4.orig_tuple=e->data.ipv4.new_tuple=tuple;
 const u8 *dest=up?t->peer_mac:t->host_mac;
 e->data.ipv4.l2.common.dest_mac_hi=get_unaligned_be32(dest);
 e->data.ipv4.l2.common.dest_mac_lo=get_unaligned_be16(dest+4);
}
int main(void){
 struct device_node dt={.qualified=true,.host_ip=0xc0000202,.peer_ip=0xc6336402,.peer_port=2,
 .host_mac={2,1,2,3,4,5},.peer_mac={2,6,7,8,9,10}};
 struct device dev={.of_node=&dt};
 struct airoha_eth eth={.dev=&dev};
 for(int i=0;i<2;i++){
  eth.qdma[i].acnt_observe=true;eth.qdma[i].cfg=QDMA_ACNT_EN|QDMA_ACNT_CPU_RX_EN;
  eth.qdma[i].bytes[0]=5490581958037837044ULL;eth.qdma[i].bytes[1]=3172520635607469415ULL;
  eth.qdma[i].pkts[0]=1806465906894871212ULL;eth.qdma[i].pkts[1]=12279757700948788667ULL;
 }
 dt.qualified=false;airoha_qdma_g2_test_start(&eth);assert(!eth.acnt_test.ready&&!eth.qdma[0].reads);
 dt.qualified=true;eth.qdma[1].cfg=0;airoha_qdma_g2_test_start(&eth);assert(!eth.acnt_test.ready);
 eth.qdma[1].cfg=QDMA_ACNT_EN|QDMA_ACNT_CPU_RX_EN;eth.qdma[0].reads=0;eth.qdma[0].unstable_at=2;
 airoha_qdma_g2_test_start(&eth);assert(!eth.acnt_test.ready);
 eth.qdma[0].unstable_at=0;airoha_qdma_g2_test_start(&eth);assert(eth.acnt_test.ready);
 assert(eth.acnt_test.baseline_bytes[0][0]==5490581958037837044ULL);
 struct airoha_gdm_port gp4={4},gp1={1};
 struct airoha_gdm_dev g4={0,true,true,&gp4},g1={0,true,true,&gp1};
 struct net_device lan1={1,-1,&init_net,&g4,NULL},conduit={2,-1,&init_net,&g1,NULL},lan2={3,2,&init_net,NULL,&conduit};
 in_map[1]=&lan1;in_map[3]=&lan2;
 struct flow_rule rule={.keys=7,.addr={UINT32_MAX,UINT32_MAX},.ports={UINT16_MAX,UINT16_MAX},.meta={1},.mask={-1}};
 struct airoha_flow_table_entry e;
 fill(&e,&eth,true);e.egress_dev=&g1;
 airoha_ppe_g2_test_prepare(&eth,&e,&rule,&lan2,IPPROTO_UDP);
 assert(e.acnt_test_dir==1&&e.acnt_test_ingress==1&&e.acnt_test_dsa==-1);
 struct sk_buff skb={.dev=&lan1,.protocol=htons(ETH_P_IP),.mac=true};memcpy(skb.eth.h_source,dt.host_mac,6);
 assert(airoha_ppe_g2_test_bind(&eth,&e,&skb,false));
 assert(!airoha_ppe_g2_test_bind(&eth,&e,&skb,true));
 skb.eth.h_source[1]^=1;assert(!airoha_ppe_g2_test_bind(&eth,&e,&skb,false));skb.eth.h_source[1]^=1;
 eth.npu=&dev;assert(!airoha_ppe_g2_test_bind(&eth,&e,&skb,false));eth.npu=NULL;
 eth.qdma[1].acnt_fault=true;assert(!airoha_ppe_g2_test_bind(&eth,&e,&skb,false));eth.qdma[1].acnt_fault=false;
 fill(&e,&eth,false);e.egress_dev=&g4;rule.meta.ingress_ifindex=3;
 airoha_ppe_g2_test_prepare(&eth,&e,&rule,&lan1,IPPROTO_TCP);
 assert(e.acnt_test_dir==2&&e.acnt_test_ingress==2&&e.acnt_test_dsa==2);
 skb.dev=&conduit;memcpy(skb.eth.h_source,dt.peer_mac,6);
 assert(!airoha_ppe_g2_test_bind(&eth,&e,&skb,false));
 struct metadata_dst md={.type=METADATA_HW_PORT_MUX,.u.port_info.port_id=2};skb.md=&md;
 assert(airoha_ppe_g2_test_bind(&eth,&e,&skb,false));
 md.u.port_info.port_id=3;assert(!airoha_ppe_g2_test_bind(&eth,&e,&skb,false));
 for(int n=0;n<7;n++){
  fill(&e,&eth,false);e.egress_dev=&g4;rule.meta.ingress_ifindex=3;rule.is_bridge=false;rule.addr.src=UINT32_MAX;
  if(n==0)e.data.ipv4.new_tuple.dest_ip++;
  if(n==1)e.data.ib1|=AIROHA_FOE_IB1_BIND_PPPOE;
  if(n==2)e.data.ipv4.ib2&=~AIROHA_FOE_IB2_PSE_QOS;
  if(n==3)e.data.ipv4.l2.meter=1;
  if(n==4)rule.is_bridge=true;
  if(n==5)rule.addr.src=0;
  if(n==6)e.data.ipv4.l2.common.dest_mac_hi++;
  airoha_ppe_g2_test_prepare(&eth,&e,&rule,&lan1,IPPROTO_TCP);
  assert(!e.acnt_test_dir);
 }
 puts("static owner mock: arbitrary stable baseline, false gates, direct/DSA ingress, source/destination MAC, exact route, no NPU, rejected NAT/VLAN/bridge/meter/masks passed");
}
'''
# Assert the actual new BIND code writes only G2 bits and restores software.
assert 'acnt_matches == 1' in added and 'rcu_access_pointer(eth->npu)' in added
assert 'u32p_replace_bits(&e->data.ipv4.l2.meter, slot,' in added
assert 'AIROHA_FOE_ACNT_GRP3);' in added and 'e->data.ipv4.l2.meter = saved;' in added
assert 'REG_QDMA_ACNT_CFG, QDMA_ACNT_EN' not in added
with tempfile.TemporaryDirectory() as d:
    src=Path(d)/'owner.c'; exe=Path(d)/'owner'
    src.write_text(pre+code+post)
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Wno-sign-compare','-Werror',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
