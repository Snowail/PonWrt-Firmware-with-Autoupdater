#!/usr/bin/env python3
"""Actual candidate C registration, dynamic NAT qualification and read-only snapshot mocks."""
from pathlib import Path
import subprocess,tempfile
here=Path(__file__).resolve().parent
base=Path.home()/'ponwrt/v08-kernel-953-skyhigh/src/build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7581/linux-6.18.67'
rel=Path('drivers/net/ethernet/airoha')
with tempfile.TemporaryDirectory() as d:
    lab=Path(d);(lab/rel).mkdir(parents=True)
    for p in (base/rel).glob('*.[ch]'):(lab/rel/p.name).write_bytes(p.read_bytes())
    subprocess.run(['patch','--batch','--fuzz=0','-p1','-i',str(here.parent/'qdma-g2-device-accounting-candidate.patch')],cwd=lab,check=True)
    full=(lab/rel/'airoha_ppe.c').read_text()
def function(name):
    # Exact function declaration, not an earlier call site.
    import re
    m=re.search(r'(?m)^(?:static )?(?:bool|int|u8) '+re.escape(name)+r'\(',full)
    assert m,name
    start=m.start();end=full.index('\n}',start)+2
    return full[start:end]
names=['airoha_acnt_pon_target_valid','airoha_acnt_dev_cfg','airoha_acnt_dev_path_valid','airoha_acnt_dev_ip','airoha_acnt_dev_add','airoha_acnt_dev_show','airoha_acnt_pon_dir','airoha_acnt_dev_target']
code='\n'.join(map(function,names))
pre=r'''
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdarg.h>
#include <assert.h>
#include <errno.h>
#include <arpa/inet.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;typedef uint64_t u64;
#define U64_MAX UINT64_MAX
#define ETH_ALEN 6
#define IFNAMSIZ 16
#define AIROHA_ACNT_DEV_MAX 96
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define QDMA_ACNT_EN (1U<<31)
#define QDMA_ACNT_CPU_RX_EN (1U<<3)
#define REG_QDMA_ACNT_CFG 0x800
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
#define atomic64_read(a) (*(a))
#define lockdep_assert_held(p) assert(*(p))
struct airoha_acnt_pon_target{u8 host_mac[6];u32 host_ip,remote_ip;u16 local_port,nat_port,remote_port;u8 proto;char ppp_name[16];};
struct airoha_acnt_pon_path{u32 wan_ip;int ppp_ifindex,pon_ifindex;u16 vlan,sid,gem;u8 tcont,peer_mac[6],local_mac[6];};
struct airoha_acnt_dev_owner{bool active;u8 mac[6];u32 ip;u64 base_bytes[2],base_packets[2],last_bytes[2],last_packets[2];long binds[2];};
struct airoha_acnt_dev_state{bool enabled,invalidated;unsigned count;u64 epoch;char ppp_name[16];struct airoha_acnt_pon_path path;struct airoha_acnt_dev_owner owner[96];};
struct airoha_qdma{bool acnt_observe,acnt_lab_owned,acnt_lab_requested,acnt_fault;u32 cfg;unsigned reads,unstable_at;u64 b[97],p[97];};
struct airoha_eth{struct airoha_acnt_dev_state*acnt_dev;struct airoha_qdma qdma[2];void*npu;};
struct airoha_foe_ipv4_tuple{u32 src_ip,dest_ip;u16 src_port,dest_port;};
struct airoha_foe_entry{u32 ib1;struct{struct airoha_foe_ipv4_tuple orig_tuple,new_tuple;}ipv4;};
struct seq_file{char buf[32768];};
static int flow_offload_mutex,path_calls,drift_at;
static u64 now=100;
static struct airoha_acnt_pon_path current;
static void mutex_lock(int*p){assert(!*p);*p=1;}
static void mutex_unlock(int*p){assert(*p);*p=0;}
static int airoha_acnt_pon_path(struct airoha_eth*e,const struct airoha_acnt_pon_target*t,struct airoha_acnt_pon_path*o){(void)e;assert(flow_offload_mutex);if(strcmp(t->ppp_name,"pppoe-wan"))return -ENODEV;*o=current;if(++path_calls==drift_at)o->sid++;return 0;}
static u32 airoha_qdma_rr(struct airoha_qdma*q,u32 r){assert(r==REG_QDMA_ACNT_CFG);return q->cfg;}
static int airoha_qdma_g2_read(struct airoha_qdma*q,unsigned slot,u64*b,u64*p){
 assert(slot>=1&&slot<=96&&flow_offload_mutex);
 q->reads++;if(q->acnt_fault)return -EIO;*b=q->b[slot]+(q->reads==q->unstable_at);*p=q->p[slot];return 0;
}
static bool ether_addr_equal(const u8*a,const u8*b){return !memcmp(a,b,6);}
static bool is_valid_ether_addr(const u8*a){static const u8 z[6]={};return !(a[0]&1)&&!ether_addr_equal(a,z);}
static void ether_addr_copy(u8*a,const u8*b){memcpy(a,b,6);}
static bool dev_valid_name(const char*n){return n&&*n&&strlen(n)<16&&!strchr(n,' ');}
static void strscpy(char*d,const char*s,size_t n){snprintf(d,n,"%s",s);}
static u64 ktime_get_boottime_ns(void){return ++now;}
static bool airoha_acnt_dev_enabled(struct airoha_eth*e){return e->acnt_dev&&e->acnt_dev->enabled&&!e->acnt_dev->invalidated;}
static void seq_puts(struct seq_file*m,const char*s){assert(strlen(m->buf)+strlen(s)<sizeof(m->buf));strcat(m->buf,s);}
static void seq_putc(struct seq_file*m,char c){char t[2]={c,0};seq_puts(m,t);}
static void seq_printf(struct seq_file*m,const char*fmt,...){
 char b[512];va_list a;va_start(a,fmt);
 if(strstr(fmt,"%pM")){
  const u8*mac=va_arg(a,const u8*);unsigned slot=va_arg(a,unsigned);
  const char*dir=va_arg(a,const char*),*state=va_arg(a,const char*);
  snprintf(b,sizeof(b),"owner %02x:%02x:%02x:%02x:%02x:%02x slot %u direction %s %s",mac[0],mac[1],mac[2],mac[3],mac[4],mac[5],slot,dir,state);
 }else vsnprintf(b,sizeof(b),fmt,a);
 va_end(a);seq_puts(m,b);
}
'''
post=r'''
static void init(struct airoha_eth*e,struct airoha_acnt_dev_state*s){
 memset(e,0,sizeof(*e));memset(s,0,sizeof(*s));e->acnt_dev=s;path_calls=drift_at=0;
 for(unsigned q=0;q<2;q++){e->qdma[q].acnt_observe=true;e->qdma[q].cfg=QDMA_ACNT_EN|QDMA_ACNT_CPU_RX_EN;
  for(unsigned i=1;i<=96;i++){e->qdma[q].b[i]=5000000000000000000ULL+100*q+i;e->qdma[q].p[i]=1000+100*q+i;}}
}
static void mac(u8*a,unsigned i){u8 x[]={2,0,0,0,(u8)(i>>8),(u8)i};memcpy(a,x,6);}
int main(void){
 struct airoha_acnt_dev_state s;struct airoha_eth e;struct seq_file m={};u8 a[6],b[6];mac(a,1);mac(b,2);
 current=(struct airoha_acnt_pon_path){.wan_ip=0x64400002,.ppp_ifindex=3,.pon_ifindex=4,.vlan=81,.sid=1234,.gem=1024,.tcont=2,.peer_mac={2,3,4,5,6,7},.local_mac={2,6,7,8,9,10}};
 init(&e,&s);assert(!airoha_acnt_dev_show(&e,&m));assert(strstr(m.buf,"state disabled owners 0 capacity 96"));
 assert(airoha_acnt_dev_add(&e,a,0xcb007102,"pppoe-wan")==-EINVAL);
 assert(!airoha_acnt_dev_add(&e,a,0x0a000002,"pppoe-wan"));u64 epoch=s.epoch;assert(s.enabled&&s.count==1&&epoch);
 assert(!airoha_acnt_dev_add(&e,a,0x0a000002,"pppoe-wan")&&s.count==1&&s.epoch==epoch);
 assert(e.qdma[0].reads==2&&e.qdma[1].reads==2);
 assert(airoha_acnt_dev_add(&e,b,0x0a000002,"pppoe-wan")==-EEXIST);
 assert(airoha_acnt_dev_add(&e,a,0x0a000003,"pppoe-wan")==-EEXIST);
 assert(!airoha_acnt_dev_add(&e,b,0x0a000003,"pppoe-wan"));
 struct airoha_foe_entry h={.ipv4={{0x0a000002,0xcb007102,31000,443},{current.wan_ip,0xcb007102,40000,443}}};
 struct airoha_acnt_pon_target t;
 assert(airoha_acnt_dev_target(&s,&s.owner[0],&h,1,IPPROTO_TCP,&t));
 assert(t.local_port==31000&&t.nat_port==40000&&t.remote_port==443);
 assert(!airoha_acnt_dev_target(&s,&s.owner[1],&h,1,IPPROTO_TCP,&t));
 h.ipv4.new_tuple.dest_port++;assert(!airoha_acnt_dev_target(&s,&s.owner[0],&h,1,IPPROTO_TCP,&t));h.ipv4.new_tuple.dest_port--;
 h.ipv4.orig_tuple=(struct airoha_foe_ipv4_tuple){0xcb007102,current.wan_ip,443,40000};
 h.ipv4.new_tuple=(struct airoha_foe_ipv4_tuple){0xcb007102,0x0a000002,443,31000};
 assert(airoha_acnt_dev_target(&s,&s.owner[0],&h,2,IPPROTO_TCP,&t));
 assert(!airoha_acnt_dev_target(&s,&s.owner[1],&h,2,IPPROTO_TCP,&t));
 h.ib1=8;assert(!airoha_acnt_dev_target(&s,&s.owner[0],&h,2,IPPROTO_TCP,&t));
 assert(airoha_acnt_dev_target(&s,&s.owner[0],&h,2,IPPROTO_UDP,&t));
 s.owner[0].binds[1]=1;e.qdma[1].b[1]+=12345;e.qdma[1].p[1]+=15;
 m.buf[0]=0;assert(!airoha_acnt_dev_show(&e,&m));assert(strstr(m.buf,"state valid owners 2 capacity 96"));
 assert(strstr(m.buf,"slot 1 direction up measured bytes 12345 packets 15"));
 assert(strstr(m.buf,"slot 1 direction down unknown"));assert(strstr(m.buf,"slot 2 direction up unknown"));
 for(unsigned i=3;i<=96;i++){mac(b,i);assert(!airoha_acnt_dev_add(&e,b,0x0a000001+i,"pppoe-wan"));}
 assert(s.count==96&&s.epoch==epoch);mac(b,97);assert(airoha_acnt_dev_add(&e,b,0x0a000062,"pppoe-wan")==-ENOSPC);
 e.qdma[1].b[1]--;m.buf[0]=0;assert(!airoha_acnt_dev_show(&e,&m)&&s.invalidated);
 assert(strstr(m.buf,"state invalid owners 96 capacity 96")&&!strstr(m.buf," measured"));
 assert(airoha_acnt_dev_add(&e,a,0x0a000002,"pppoe-wan")==-EOPNOTSUPP);
 init(&e,&s);e.qdma[1].unstable_at=2;assert(airoha_acnt_dev_add(&e,a,0x0a000002,"pppoe-wan")==-EBUSY&&!s.enabled&&s.invalidated&&s.count==0);
 init(&e,&s);assert(!airoha_acnt_dev_add(&e,a,0x0a000002,"pppoe-wan"));e.qdma[0].b[1]++;m.buf[0]=0;
 assert(!airoha_acnt_dev_show(&e,&m)&&s.invalidated&&!strstr(m.buf," measured"));
 init(&e,&s);assert(!airoha_acnt_dev_add(&e,a,0x0a000002,"pppoe-wan"));path_calls=0;drift_at=1;m.buf[0]=0;
 assert(!airoha_acnt_dev_show(&e,&m)&&s.invalidated&&!strstr(m.buf," measured"));
 puts("96 actual C immutable groups, exact dynamic NAT, stable arbitrary baseline, unknown/unavailable snapshot, overflow/no reuse/drift/decrease/alias passed");
}
'''
# Verify production preparation preserves all previously qualified guard domains.
start=full.index('static void airoha_acnt_dev_prepare(');end=full.index('\n}',start)
guard=full[start:end]
for k in ('FLOW_DISSECTOR_KEY_IPV4_ADDRS','FLOW_DISSECTOR_KEY_PORTS','FLOW_DISSECTOR_KEY_META','FLOW_DISSECTOR_KEY_CVLAN','addr.mask->src','ports.mask->src','meta.mask->ingress_ifindex','AIROHA_FOE_IB1_BIND_PPPOE','AIROHA_FOE_IB1_BIND_VLAN_LAYER','AIROHA_FOE_CHANNEL','AIROHA_FOE_IB2_NBQ','FE_PSE_PORT_GDM2','FE_PSE_PORT_GDM4','s->path.gem','s->path.sid','s->path.tcont','s->path.peer_mac','s->path.local_mac','vlan.mask->vlan_tpid','airoha_acnt_dev_path_valid'):
    assert k in guard,k
with tempfile.TemporaryDirectory() as d:
    src=Path(d)/'dev.c';exe=Path(d)/'dev'
    src.write_text(pre+code+post)
    subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-Wno-sign-compare',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
