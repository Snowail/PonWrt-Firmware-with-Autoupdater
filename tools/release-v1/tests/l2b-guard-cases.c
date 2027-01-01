/* SPDX-License-Identifier: GPL-2.0-only */
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#include <arpa/inet.h>
#define htons(x) __builtin_bswap16(x)
#define ETH_P_IP 0x0800
#define ETH_P_IPV6 0x86dd
#define ETH_P_8021Q 0x8100
#define ETH_P_8021AD 0x88a8
#define ETH_P_PPP_SES 0x8864
#define ETH_P_PPP_DISC 0x8863
#define ETH_HLEN 14
#define NF_FLOW_TABLE_ENCAP_MAX 2
#define VLAN_VID_MASK 0xfff
struct vlan_hdr {uint16_t h_vlan_TCI, h_vlan_encapsulated_proto;};
struct ethhdr {uint16_t h_proto;};
struct sk_buff { bool meta, truncated; uint16_t vlan_proto, tag; struct vlan_hdr vh;};
struct nft_pktinfo {struct sk_buff *skb;};
struct flow_offload_tuple {struct {uint16_t id, proto;} encap[2]; int encap_num;};
#define skb_vlan_tag_present(skb) ((skb)->meta)
#define skb_vlan_tag_get_id(skb) ((skb)->tag & VLAN_VID_MASK)
#define skb_mac_offset(skb) (0)
static struct vlan_hdr *skb_header_pointer(struct sk_buff *skb,int offset,int size,struct vlan_hdr *out)
{
 assert(offset==14 && size==4);
 if(skb->truncated)return NULL;
 *out=skb->vh;
 return out;
}
static int parse(const struct nft_pktinfo *pkt,const struct ethhdr *eth,struct flow_offload_tuple *tuple)
{
 int i=0;
#include "guard-under-test.inc"
 return 0;
}
int main(void)
{
 unsigned n=0;
 const uint16_t types[]={ETH_P_IP,ETH_P_IPV6,ETH_P_PPP_SES,ETH_P_PPP_DISC,ETH_P_8021Q,ETH_P_8021AD,0x0806};
 for(unsigned m=0;m<3;m++)for(unsigned i=0;i<7;i++)for(unsigned j=0;j<7;j++)for(unsigned t=0;t<2;t++){
  struct sk_buff s={.meta=m!=0,.truncated=t,.vlan_proto=htons(m==2?ETH_P_8021AD:ETH_P_8021Q),.tag=0xb02a,.vh={htons(0xd051),htons(types[j])}};
  struct nft_pktinfo p={&s};struct ethhdr eth={htons(types[i])};
  struct flow_offload_tuple tuple={0};
  int result=parse(&p,&eth,&tuple);
  bool expected=m!=2&&(i<2||(i==4&&!t&&j<2));
  assert((result==0)==expected);
  if(expected){assert(tuple.encap_num==(m!=0)+(i==4));if(m)assert(tuple.encap[0].id==42);if(i==4)assert(tuple.encap[m!=0].id==81);}
  n++;
 }
 printf("%u exact source-branch PPPoE/VLAN/IPv4/v6 cases passed\n",n);
}
