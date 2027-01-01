/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <arpa/inet.h>
#include <linux/ip.h>
#include <linux/ipv6.h>
#include <linux/tcp.h>
#include <linux/udp.h>
#include <linux/if_ether.h>
typedef uint16_t u16;
typedef uint8_t u8;
#define __packed __attribute__((packed))
#define PPPOE_SES_HLEN 8
#define PPP_IP 0x21
#define PPP_IPV6 0x57
#define CHECKSUM_NONE 0
#define CHECKSUM_UNNECESSARY 1
#define CHECKSUM_COMPLETE 2
#define CHECKSUM_PARTIAL 3
#define NF_ACCEPT 1
#define NF_STOLEN 2
#define IPS_NAT_MASK 3
#define NF_FLOWTABLE_COUNTER 2
#define FLOW_OFFLOAD_XMIT_DIRECT 2
struct pppoe_hdr {
#if __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
    u8 type:4, ver:4;
#else
    u8 ver:4, type:4;
#endif
    u8 code;
    __be16 sid, length;
} __packed;
struct sk_buff {
    __be16 protocol;
    unsigned int len;
    unsigned int ip_summed;
    bool vlan,gso,mac_set;
    int macoff,netoff;
    unsigned char wire[1600];
};
static bool skb_vlan_tag_present(const struct sk_buff *s) { return s->vlan; }
static bool skb_is_gso(const struct sk_buff *s) { return s->gso; }
static bool skb_mac_header_was_set(const struct sk_buff *s) { return s->mac_set; }
static int skb_mac_offset(const struct sk_buff *s) { return s->macoff; }
static int skb_network_offset(const struct sk_buff *s) { return s->netoff; }
static void *skb_header_pointer(const struct sk_buff *s, int off, size_t n, void *buf) {
    if (off<0 || (size_t)off+n>s->len) return NULL;
    memcpy(buf,s->wire+ETH_HLEN+off,n); return buf;
}
static const struct ethhdr *eth_hdr(const struct sk_buff *s) { return (const void *)s->wire; }
static bool is_valid_ether_addr(const unsigned char *a) {
    static const unsigned char zero[6]; return !(a[0]&1)&&memcmp(a,zero,6);
}
static bool ip_is_fragment(const struct iphdr *i) { return ntohs(i->frag_off)&0x3fff; }
#include "parser.inc"

struct net_device { int ifindex; unsigned int mtu; };
struct nf_hook_state { int net; struct net_device *in; };
struct nf_flowtable { unsigned flags; bool bridge_pppoe_disarmed,hw; };
struct flow_offload_tuple {
    u8 encap_num;
    struct { u16 id; __be16 proto; } encap[1];
    int iifidx, xmit_type, dir;
    u16 mtu;
    struct { int ifidx; unsigned char h_source[6],h_dest[6]; } out;
};
struct flow_offload_tuple_rhash { struct flow_offload_tuple tuple; };
struct ct { unsigned status; };
struct flow_offload { struct flow_offload_tuple_rhash tuplehash[2]; struct ct *ct; };
struct nf_flow_xmit { const void *dest,*source; struct net_device *outdev; };
struct nf_br_utils { bool (*pppoe_path_valid)(const struct net_device *,const struct net_device *,const unsigned char *,const unsigned char *); };
static bool path_ok=true, device_ok=true;
static unsigned int refreshed,teardown,acct,transmitted;
static unsigned char original[1600];
static size_t original_len;
static struct net_device out={.ifindex=2,.mtu=1500};
static bool cb(const struct net_device *i,const struct net_device *o,const unsigned char *s,const unsigned char *d) {
    return path_ok&&i->ifindex==1&&o==&out&&is_valid_ether_addr(s)&&is_valid_ether_addr(d);
}
static struct nf_br_utils u={.pppoe_path_valid=cb};
static struct nf_br_utils *nf_br_utils_hook=&u;
#define READ_ONCE(x) (x)
#define rcu_dereference(x) (x)
#define min_t(t,a,b) ((t)(a)<(t)(b)?(t)(a):(t)(b))
#define container_of(ptr, type,member) ((type *)((char *)(ptr)-offsetof(type,member)))
static bool nf_flowtable_hw_offload(const struct nf_flowtable *t) { return t->hw; }
static bool ether_addr_equal(const unsigned char *a,const unsigned char *b) { return !memcmp(a,b,6); }
static void flow_offload_teardown(struct flow_offload *f) { assert(f); ++teardown; }
static void flow_offload_refresh(struct nf_flowtable *t,struct flow_offload *f,bool b) { assert(t&&f&&!b); ++refreshed; }
static void nf_ct_acct_update(struct ct *ct,int dir,unsigned int len) { assert(ct&&!dir); acct+=len; }
static struct net_device *dev_get_by_index_rcu(int net,int idx) { assert(net==1&&idx==2); return device_ok?&out:NULL; }
static void skb_clear_tstamp(struct sk_buff *skb) { assert(skb); }
static unsigned nf_flow_queue_xmit(int net,struct sk_buff *s,struct nf_flow_xmit *x) {
    assert(net==1&&x->outdev==&out);
    assert(!memcmp(x->source,s->wire+6,6)&&!memcmp(x->dest,s->wire,6));
    assert(s->protocol==htons(ETH_P_PPP_SES)&&s->len==original_len-ETH_HLEN);
    assert(!memcmp(s->wire,original,original_len));
    ++transmitted;
    return NF_STOLEN;
}
#include "xmit.inc"

static struct sk_buff frame(bool v6,bool tcp) {
    struct sk_buff s={.protocol=htons(ETH_P_PPP_SES),.mac_set=true,.macoff=-ETH_HLEN};
    unsigned char src[6]={2,1,2,3,4,5},dst[6]={2,6,7,8,9,10};
    struct ethhdr *e=(void *)s.wire;
    memcpy(e->h_source,src,6);memcpy(e->h_dest,dst,6);e->h_proto=s.protocol;
    struct pppoe_hdr *h=(void *)(s.wire+ETH_HLEN);
    h->ver=h->type=1;h->sid=htons(42);
    __be16 ppp=htons(v6?PPP_IPV6:PPP_IP);
    memcpy(s.wire+ETH_HLEN+sizeof(*h),&ppp,2);
    unsigned char *inner=s.wire+ETH_HLEN+PPPOE_SES_HLEN;
    size_t ipsz=v6?sizeof(struct ipv6hdr):sizeof(struct iphdr);
    size_t l4sz=tcp?sizeof(struct tcphdr):sizeof(struct udphdr);
    size_t payload=24;
    if(v6) {
        struct ipv6hdr *i=(void *)inner;i->version=6;i->hop_limit=64;i->nexthdr=tcp?IPPROTO_TCP:IPPROTO_UDP;
        i->payload_len=htons(l4sz+payload);
    } else {
        struct iphdr *i=(void *)inner;i->version=4;i->ihl=5;i->ttl=64;i->protocol=tcp?IPPROTO_TCP:IPPROTO_UDP;
        i->tot_len=htons(ipsz+l4sz+payload);
    }
    if(tcp) {
        struct tcphdr *t=(void *)(inner+ipsz); t->doff=5; t->ack=1;
    } else {
        struct udphdr *u=(void *)(inner+ipsz);u->len=htons(l4sz+payload);
    }
    for(size_t i=0;i<payload;i++) inner[ipsz+l4sz+i]=(unsigned char)(i*7+3);
    h->length=htons(2+ipsz+l4sz+payload);
    s.len=sizeof(*h)+ntohs(h->length);
    return s;
}
static unsigned checked;
static void bad(struct sk_buff s) {
    struct nf_flow_bridge_pppoe x;
    assert(!nf_flow_bridge_pppoe_parse(&s,&x));++checked;
}
int main(void) {
    for(int v6=0;v6<2;v6++) for(int tcp=0;tcp<2;tcp++) {
        struct sk_buff s=frame(v6,tcp), b;
        struct nf_flow_bridge_pppoe info;
        assert(nf_flow_bridge_pppoe_parse(&s,&info));
        assert(info.sid==42&&info.proto==htons(v6?ETH_P_IPV6:ETH_P_IP));
        assert(info.l4proto==(tcp?IPPROTO_TCP:IPPROTO_UDP));
        assert(info.thoff==PPPOE_SES_HLEN+(v6?sizeof(struct ipv6hdr):sizeof(struct iphdr)));
        ++checked;
#define BAD_SET(expr) do { b=s; expr; bad(b); } while(0)
        BAD_SET(b.protocol=htons(ETH_P_PPP_DISC));BAD_SET(b.vlan=true);
        BAD_SET(b.gso=true);BAD_SET(b.ip_summed=CHECKSUM_PARTIAL);
        BAD_SET(b.ip_summed=CHECKSUM_COMPLETE);BAD_SET(b.mac_set=false);
        BAD_SET(b.macoff=0);BAD_SET(b.netoff=4);
        BAD_SET(b.wire[ETH_HLEN]=0x21);BAD_SET(b.wire[ETH_HLEN+1]=0x09);
        BAD_SET(b.wire[ETH_HLEN+2]=0;b.wire[ETH_HLEN+3]=0);
        BAD_SET(b.wire[ETH_HLEN+2]=0xff;b.wire[ETH_HLEN+3]=0xff);
        BAD_SET(b.wire[ETH_HLEN+5]--);BAD_SET(b.len--);BAD_SET(b.len++);
        BAD_SET(b.len=7);
        BAD_SET(b.wire[ETH_HLEN+7]=0xc1);BAD_SET(b.wire[0]|=1);
        BAD_SET(b.wire[6]|=1);
        if(v6) {
            BAD_SET(((struct ipv6hdr*)(b.wire+ETH_HLEN+8))->nexthdr=44);
            BAD_SET(((struct ipv6hdr*)(b.wire+ETH_HLEN+8))->payload_len=0);
        } else {
            BAD_SET(((struct iphdr*)(b.wire+ETH_HLEN+8))->frag_off=htons(0x2000));
            BAD_SET(((struct iphdr*)(b.wire+ETH_HLEN+8))->ihl=6);
        }
        if(tcp) {
            
            
            
            BAD_SET(((struct tcphdr*)(b.wire+ETH_HLEN+info.thoff))->doff=4);
        } else {
            BAD_SET(((struct udphdr*)(b.wire+ETH_HLEN+info.thoff))->len=htons(7));
        }
        struct nf_flowtable ft={.flags=NF_FLOWTABLE_COUNTER};
        struct net_device in={.ifindex=1,.mtu=1500};
        struct nf_hook_state state={.net=1,.in=&in};
        struct ct ct={};
        struct flow_offload flow={.ct=&ct};
        struct flow_offload_tuple_rhash *t=&flow.tuplehash[0];
        t->tuple=(struct flow_offload_tuple){.encap_num=1,.encap={{42,htons(ETH_P_PPP_SES)}},
            .iifidx=1,.xmit_type=FLOW_OFFLOAD_XMIT_DIRECT,.mtu=1500,.out.ifidx=2};
        memcpy(t->tuple.out.h_source,s.wire+6,6);memcpy(t->tuple.out.h_dest,s.wire,6);
        original_len=s.len+ETH_HLEN; memcpy(original,s.wire,original_len);
        refreshed=teardown=acct=transmitted=0;
        assert(nf_flow_bridge_pppoe_xmit(&ft,t,&s,&state)==NF_STOLEN);
        assert(transmitted==1&&refreshed==1&&acct==s.len-PPPOE_SES_HLEN&&!teardown);
        checked++;
#define SLOW(expr,reset) do { expr; assert(nf_flow_bridge_pppoe_xmit(&ft,t,&s,&state)==NF_ACCEPT); reset; \
    assert(!memcmp(original,s.wire,original_len)); assert(transmitted==1&&refreshed==1); checked++; } while(0)
        SLOW(ft.hw=true,ft.hw=false);SLOW(t->tuple.encap[0].id=43,t->tuple.encap[0].id=42);
        SLOW(t->tuple.iifidx=3,t->tuple.iifidx=1);
        SLOW(t->tuple.out.h_source[2]^=1,t->tuple.out.h_source[2]^=1);
        SLOW(t->tuple.out.h_dest[2]^=1,t->tuple.out.h_dest[2]^=1);
        SLOW(t->tuple.mtu=s.len-1,t->tuple.mtu=1500);
        SLOW(out.mtu=s.len-1,out.mtu=1500);
        SLOW(path_ok=false,path_ok=true);SLOW(device_ok=false,device_ok=true);
        SLOW(nf_br_utils_hook=NULL,nf_br_utils_hook=&u);
        SLOW(ct.status=IPS_NAT_MASK,ct.status=0);
        SLOW(ft.bridge_pppoe_disarmed=true,ft.bridge_pppoe_disarmed=false);
        assert(teardown==5);
        if(tcp) {
            for(int flag=0;flag<3;flag++) {
                b=s;
                struct tcphdr *th=(void *)(b.wire+ETH_HLEN+info.thoff);
                if(flag==0) th->syn=1;
                if(flag==1) th->fin=1;
                if(flag==2) th->rst=1;
                assert(nf_flow_bridge_pppoe_parse(&b,&info)&&info.tcp_control);
                unsigned char before[1600];
                memcpy(before,b.wire,original_len);
                assert(nf_flow_bridge_pppoe_xmit(&ft,t,&b,&state)==NF_ACCEPT);
                assert(!memcmp(before,b.wire,original_len));
                checked++;
            }
            assert(teardown==8);
        }
    }
    printf("actual candidate parser + xmit mock: %u frame / fallback assertions passed; original bytes preserved\n",checked);
}
