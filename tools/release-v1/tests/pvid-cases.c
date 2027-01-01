/* Host fixture: include the real patched kernel functions; stub device lookups. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <arpa/inet.h>
#include <assert.h>
typedef uint8_t u8; typedef uint16_t u16, __u16, __be16;
#define IS_BUILTIN(x) (x)
#define IS_ERR_OR_NULL(x) (!(x))
#define ETH_ALEN 6
#define BIT(x) (1U << (x))
#define NF_FLOW_TABLE_ENCAP_MAX 2
enum { DEV_PATH_ETHERNET, DEV_PATH_IEEE80211, DEV_PATH_DSA, DEV_PATH_MTK_WDMA,
       DEV_PATH_VLAN, DEV_PATH_PPPOE, DEV_PATH_BRIDGE };
enum { DEV_PATH_BR_VLAN_KEEP, DEV_PATH_BR_VLAN_TAG, DEV_PATH_BR_VLAN_UNTAG,
       DEV_PATH_BR_VLAN_UNTAG_HW, DEV_PATH_BR_VLAN_KEEP_HW };
enum flow_offload_xmit_type { FLOW_OFFLOAD_XMIT_DIRECT=1 };
struct sw {bool untag_vlan_aware_bridge_pvid;};
struct dsa_port {struct sw *ds; struct dsa_port *cpu_dp;};
struct net_device {u8 dev_addr[6];bool master,enabled;u16 proto,pvid;struct dsa_port *dp;struct net_device *upper;};
struct net_device_path {int type;const struct net_device *dev;
 struct {u16 id,proto;u8 h_dest[6];} encap;
 struct {int vlan_mode;u16 vlan_id,vlan_proto;} bridge;};
struct net_device_path_stack {int num_paths;struct net_device_path path[8];};
struct nf_flowtable { int dummy; };
#define netif_is_bridge_master(b) ((b)->master)
#define dsa_port_from_netdev(d) ((d)?(d)->dp:NULL)
#define netdev_master_upper_dev_get_rcu(d) ((d)->upper)
#define br_vlan_enabled(d) ((d)->enabled)
#define br_vlan_get_proto(d,p) ((*(p)=(d)->proto)==0)
#define br_vlan_get_pvid_rcu(d,p) ((*(p)=(d)->pvid)==0)
#define nf_flowtable_hw_offload(f) 0
#define nft_is_valid_ether_device(d) (!!(d))
#define rcu_read_lock() ((void)0)
#define rcu_read_unlock() ((void)0)
#define is_zero_ether_addr(a) (!memcmp((a),(u8[6]){0},6))
#include "path-under-test.inc"
enum { NORMAL, FLAG_OFF, OUTER_TAG, BAD_PROTO, BAD_VID, TRUNK, NO_FILTER,
       OTHER_BR, NON_DSA, NO_PVID, STACKED, OVERFLOW, WRONG_MODE, NO_ENCAP };
static int cases;
static void check(int mode,int scenario,int proto)
{
 struct sw sw={true},other={true};struct dsa_port cpu={&sw,NULL},dp={&sw,&cpu};
 struct net_device b={{1},true,true,proto},p={{2},false,false,0,81,&dp,&b};
 struct net_device v={{3}};struct nf_flowtable ft={0};struct nft_forward_info info={0};
 struct net_device_path_stack st={0};u8 ha[6]={4};int n=0,rc,expected,mask;
 bool tagged=mode==DEV_PATH_BR_VLAN_UNTAG_HW;
 if(scenario==OVERFLOW){for(int j=0;j<2;j++)st.path[n++]=(struct net_device_path){DEV_PATH_VLAN,&v,{(u16)(j+1),htons(proto)}};}
 if(tagged&&scenario!=NO_ENCAP)st.path[n++]=(struct net_device_path){DEV_PATH_VLAN,&v,{81,htons(proto)}};
 st.path[n]=(struct net_device_path){.type=DEV_PATH_BRIDGE,.dev=&b,.bridge={mode,81,htons(proto)}};
 int bridge=n++;
 st.path[n++]=(struct net_device_path){.type=DEV_PATH_DSA,.dev=&p};
 switch(scenario){
 case FLAG_OFF:sw.untag_vlan_aware_bridge_pvid=false;break;
 case OUTER_TAG:st.path[0].encap.id=82;break;
 case BAD_VID:p.pvid=82;break;
 case BAD_PROTO:b.proto=(proto==0x8100)?0x88a8:0x8100;break;
 case TRUNK:st.path[bridge].bridge.vlan_mode=DEV_PATH_BR_VLAN_KEEP;break;
 case NO_FILTER:b.enabled=false;break;
 case OTHER_BR:p.upper=NULL;break;
 case NON_DSA:st.path[n-1].type=DEV_PATH_ETHERNET;break;
 case NO_PVID:p.pvid=0;break;
 case STACKED:cpu.ds=&other;break;
 case OVERFLOW:sw.untag_vlan_aware_bridge_pvid=false;break;
 case WRONG_MODE:st.path[bridge].bridge.vlan_mode=DEV_PATH_BR_VLAN_UNTAG;break;
 }
 st.num_paths=n;rc=nft_dev_path_info(&st,&info,ha,&ft);cases++;
 if(scenario==OVERFLOW||scenario==NO_ENCAP){assert(rc<0);return;}
 assert(rc==0);
 if(scenario==NORMAL&&CONFIG_NET_DSA){expected=0;mask=0;}
 else if(scenario==TRUNK){expected=tagged;mask=0;}
 else if(scenario==WRONG_MODE){expected=0;mask=0;}
 else {expected=1;mask=1;}
 assert(info.num_encaps==expected && info.ingress_vlans==mask);
 if(expected)assert(info.encap[0].id==(scenario==OUTER_TAG?82:81));
}
int main(void){
 for(int pt=0;pt<2;pt++){
  int proto=pt?0x88a8:0x8100;
  for(int mode=DEV_PATH_BR_VLAN_UNTAG_HW;mode<=DEV_PATH_BR_VLAN_KEEP_HW;mode++){
   for(int c=0;c<=NO_ENCAP;c++){
    if((c==OUTER_TAG||c==WRONG_MODE||c==NO_ENCAP)&&mode!=DEV_PATH_BR_VLAN_UNTAG_HW)continue;
    check(mode,c,proto);
   }
  }
 }
 printf("%d real C flow-path cases passed (DSA=%d)\n",cases,CONFIG_NET_DSA);return 0;
}
