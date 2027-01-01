#!/usr/bin/env python3
"""Generate experimental transparent PPPoE software flow path against r4.

No automatic application: intentionally requires a software-only, explicit
bridge flowtable, exact session zones and fresh activation after discovery.
"""
from pathlib import Path
import difflib
import sys
root = Path(sys.argv[1])
changes = {}
def edit(name, old, new):
    if name not in changes:
        text = (root / name).read_text()
        changes[name] = [text, text]
    before = changes[name][1]
    if before.count(old) != 1:
        raise ValueError(f"{name}: expected exactly one source match for {old[:100]!r}, got {before.count(old)}")
    changes[name][1] = before.replace(old, new)
hdr = 'include/net/netfilter/nf_flow_table.h'
edit(hdr, '\tunsigned int\t\t\tflags;\t\t/* readonly in datapath */',
'''\tunsigned int\t\t\tflags;\t\t/* readonly in datapath */
\tbool\t\t\t\tbridge_pppoe_disarmed; /* one-way, recreate table */''')
newhdr = 'include/net/netfilter/nf_flow_bridge_pppoe.h'
changes[newhdr] = ['', '''/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _NF_FLOW_BRIDGE_PPPOE_H
#define _NF_FLOW_BRIDGE_PPPOE_H
#include <linux/etherdevice.h>
#include <linux/if_vlan.h>
#include <linux/if_pppox.h>
#include <linux/ip.h>
#include <linux/ipv6.h>
#include <linux/tcp.h>
#include <linux/udp.h>
#include <linux/ppp_defs.h>
#include <net/ip.h>

struct nf_flow_bridge_pppoe {
\tu16 sid;
\t__be16 proto;
\tu8 l4proto;
\tbool tcp_control;
\tu16 thoff;
};

/*
 * The contract is a complete PPPoE session frame on a *logical* bridge
 * port. A service VLAN is handled by its VLAN netdevice. Do not parse
 * inline/metadata inner VLANs, discovery/control, fragmented, GSO or
 * partial checksum traffic. Slow path remains the authoritative bridge.
 */
static inline bool
nf_flow_bridge_pppoe_parse(const struct sk_buff *skb,
\t\t\t   struct nf_flow_bridge_pppoe *info)
{
\tstruct {
\t\tstruct pppoe_hdr hdr;
\t\t__be16 ppp;
\t} __packed phbuf, *ph;
\tu16 plen;
\tunsigned int thoff;
\tu8 l4proto;

\tif (skb->protocol != htons(ETH_P_PPP_SES) ||
\t    skb_vlan_tag_present(skb) || skb_is_gso(skb) ||
\t    skb->ip_summed == CHECKSUM_PARTIAL ||
\t    skb->ip_summed == CHECKSUM_COMPLETE ||
\t    !skb_mac_header_was_set(skb) ||
\t    skb_mac_offset(skb) != -ETH_HLEN ||
\t    skb_network_offset(skb) != 0)
\t\treturn false;

\tph = skb_header_pointer(skb, 0, sizeof(phbuf), &phbuf);
\tif (!ph || ph->hdr.ver != 1 || ph->hdr.type != 1 ||
\t    ph->hdr.code || !ph->hdr.sid ||
\t    ph->hdr.sid == htons(0xffff))
\t\treturn false;

\tplen = ntohs(ph->hdr.length);
\t/* No trimming: padding or inconsistent PPPoE lengths use bridge. */
\tif (plen < sizeof(ph->ppp) ||
\t    skb->len != sizeof(ph->hdr) + plen)
\t\treturn false;

\tif (ph->ppp == htons(PPP_IP)) {
\t\tstruct iphdr ipbuf, *ip;

\t\tip = skb_header_pointer(skb, PPPOE_SES_HLEN, sizeof(ipbuf),
\t\t\t\t\t&ipbuf);
\t\tif (!ip || ip->version != 4 || ip->ihl != 5 ||
\t\t    ip_is_fragment(ip) ||
\t\t    ntohs(ip->tot_len) != plen - sizeof(ph->ppp))
\t\t\treturn false;
\t\tinfo->proto = htons(ETH_P_IP);
\t\tl4proto = ip->protocol;
\t\tthoff = PPPOE_SES_HLEN + sizeof(*ip);
\t} else if (ph->ppp == htons(PPP_IPV6)) {
\t\tstruct ipv6hdr ipbuf, *ip;

\t\tip = skb_header_pointer(skb, PPPOE_SES_HLEN, sizeof(ipbuf),
\t\t\t\t\t&ipbuf);
\t\tif (!ip || ip->version != 6 ||
\t\t    ntohs(ip->payload_len) + sizeof(*ip) !=
\t\t    plen - sizeof(ph->ppp))
\t\t\treturn false;
\t\tinfo->proto = htons(ETH_P_IPV6);
\t\tl4proto = ip->nexthdr;
\t\tthoff = PPPOE_SES_HLEN + sizeof(*ip);
\t} else {
\t\treturn false;
\t}

\tif (l4proto == IPPROTO_TCP) {
\t\tstruct tcphdr tcphp, *tcp;

\t\ttcp = skb_header_pointer(skb, thoff, sizeof(tcphp), &tcphp);
\t\tif (!tcp || tcp->doff < 5 ||
\t\t    thoff + tcp->doff * 4 > skb->len)
\t\t\treturn false;
\t\tinfo->tcp_control = tcp->syn || tcp->fin || tcp->rst;
\t} else if (l4proto == IPPROTO_UDP) {
\t\tstruct udphdr udphp, *udp;

\t\tinfo->tcp_control = false;
\t\tudp = skb_header_pointer(skb, thoff, sizeof(udphp), &udphp);
\t\tif (!udp || ntohs(udp->len) < sizeof(*udp) ||
\t\t    ntohs(udp->len) != skb->len - thoff)
\t\t\treturn false;
\t} else {
\t\treturn false;
\t}

\tif (!is_valid_ether_addr(eth_hdr(skb)->h_source) ||
\t    !is_valid_ether_addr(eth_hdr(skb)->h_dest))
\t\treturn false;

\tinfo->sid = ntohs(ph->hdr.sid);
\tinfo->l4proto = l4proto;
\tinfo->thoff = thoff;
\treturn true;
}
#endif
''']
# Bridge callback: exact FDB entries and unfiltered two-port forwarding.
edit('include/linux/netfilter.h',
'''\tbool (*fdb_valid_dst)(const struct net_device *dev,
\t\t\t      const unsigned char *addr, u16 vid);''',
'''\tbool (*fdb_valid_dst)(const struct net_device *dev,
\t\t\t      const unsigned char *addr, u16 vid);
\tbool (*pppoe_path_valid)(const struct net_device *in,
\t\t\t\t const struct net_device *out,
\t\t\t\t const unsigned char *src,
\t\t\t\t const unsigned char *dst);''')
edit('net/bridge/br_nf_utils.c', '''static const struct nf_br_utils nf_br_utils = {
\t.fdb_valid_dst\t= nf_br_fdb_valid_dst,
};''',
'''/* More restrictive than the ordinary FDB GC: require an actual live
 * destination and source entry, never treat an aged-out/missing FDB as OK.
 * The caller observes RCU throughout and falls back without mutating skb.
 */
static bool nf_br_pppoe_fdb_match(struct net_bridge *br,
\t\t\t\t const struct net_bridge_port *port,
\t\t\t\t const unsigned char *addr)
{
\tconst struct net_bridge_fdb_entry *f = br_fdb_find_rcu(br, addr, 0);
\tunsigned long hold = READ_ONCE(br->topology_change) ?
\t\tREAD_ONCE(br->forward_delay) : READ_ONCE(br->ageing_time);

\tif (!f || READ_ONCE(f->dst) != port ||
\t    test_bit(BR_FDB_LOCAL, &f->flags) ||
\t    test_bit(BR_FDB_LOCKED, &f->flags))
\t\treturn false;
\treturn test_bit(BR_FDB_STATIC, &f->flags) ||
\t       time_before(jiffies, READ_ONCE(f->updated) + hold);
}

static bool nf_br_pppoe_path_valid(const struct net_device *in,
\t\t\t\t   const struct net_device *out,
\t\t\t\t   const unsigned char *src,
\t\t\t\t   const unsigned char *dst)
{
\tconst struct net_bridge_port *p, *q, *iter;
\tstruct net_bridge *br;
\tunsigned int n = 0;

\tp = br_port_get_check_rcu(in);
\tq = br_port_get_check_rcu(out);
\tif (!p || !q || p == q || p->br != q->br ||
\t    !netif_running(in) || !netif_running(out) ||
\t    !netif_carrier_ok(in) || !netif_carrier_ok(out) ||
\t    READ_ONCE(p->state) != BR_STATE_FORWARDING ||
\t    READ_ONCE(q->state) != BR_STATE_FORWARDING)
\t\treturn false;

\t/* Any nonordinary per-port policy is handled by the bridge itself. */
\tif ((READ_ONCE(p->flags) | READ_ONCE(q->flags)) &
\t    ~(BR_LEARNING | BR_FLOOD | BR_MCAST_FLOOD | BR_BCAST_FLOOD |
\t      BR_PROMISC | BR_LEARNING_SYNC))
\t\treturn false;

\tbr = p->br;
\tif (br_opt_get(br, BROPT_VLAN_ENABLED) ||
\t    (READ_ONCE(br->dev->flags) & IFF_PROMISC))
\t\treturn false;
\tlist_for_each_entry_rcu(iter, &br->port_list, list)
\t\tif (++n > 2)
\t\t\treturn false;
\tif (n != 2)
\t\treturn false;

\treturn nf_br_pppoe_fdb_match(br, p, src) &&
\t       nf_br_pppoe_fdb_match(br, q, dst);
}

static const struct nf_br_utils nf_br_utils = {
\t.fdb_valid_dst\t= nf_br_fdb_valid_dst,
\t.pppoe_path_valid = nf_br_pppoe_path_valid,
};''')
# helper and bridge route init.
path='net/netfilter/nf_flow_table_path.c'
edit(path, '#include <net/netfilter/nf_flow_table.h>',
'''#include <net/netfilter/nf_flow_table.h>
#include <net/netfilter/nf_flow_bridge_pppoe.h>''')
edit(path, '''int flow_offload_bridge_init(struct flow_offload *flow,''',
'''static bool nf_flow_bridge_pppoe_ct_match(const struct sk_buff *skb,
\t\t\t\t   const struct nf_flow_bridge_pppoe *info,
\t\t\t\t   const struct flow_offload_tuple *t)
{
\tstruct { __be16 src, dst; } pbuf, *ports;

\tif (t->l4proto != info->l4proto)
\t\treturn false;
\tports = skb_header_pointer(skb, info->thoff, sizeof(pbuf), &pbuf);
\tif (!ports || ports->src != t->src_port || ports->dst != t->dst_port)
\t\treturn false;

\tif (info->proto == htons(ETH_P_IP)) {
\t\tstruct iphdr ibuf, *ip;

\t\tip = skb_header_pointer(skb, PPPOE_SES_HLEN, sizeof(ibuf),
\t\t\t\t\t&ibuf);
\t\treturn ip && t->l3proto == AF_INET &&
\t\t       ip->saddr == t->src_v4.s_addr &&
\t\t       ip->daddr == t->dst_v4.s_addr;
\t} else {
\t\tstruct ipv6hdr ibuf, *ip;

\t\tip = skb_header_pointer(skb, PPPOE_SES_HLEN, sizeof(ibuf),
\t\t\t\t\t&ibuf);
\t\treturn ip && t->l3proto == AF_INET6 &&
\t\t       ipv6_addr_equal(&ip->saddr, &t->src_v6) &&
\t\t       ipv6_addr_equal(&ip->daddr, &t->dst_v6);
\t}
}

static int
nf_flow_bridge_pppoe_init(struct flow_offload *flow, const struct nft_pktinfo *pkt,
\t\t\t  enum ip_conntrack_dir dir, struct nft_flowtable *ft,
\t\t\t  const struct net_device *in, const struct net_device *out)
{
\tconst struct ethhdr *eth = eth_hdr(pkt->skb);
\tconst struct nf_br_utils *utils;
\tstruct nf_flow_bridge_pppoe info;
\tbool valid;
\tint d;

\t/* HW needs a proven ingress-aware SID/VID/MAC key and eviction.
\t * This qualification candidate must not submit an unqualified rule.
\t */
\tif (nf_flowtable_hw_offload(&ft->data) ||
\t    READ_ONCE(ft->data.bridge_pppoe_disarmed) ||
\t    nf_ct_zone_id(nf_ct_zone(flow->ct), dir) == NF_CT_DEFAULT_ZONE_ID ||
\t    nf_ct_zone_id(nf_ct_zone(flow->ct), !dir) !=
\t    nf_ct_zone_id(nf_ct_zone(flow->ct), dir) ||
\t    (flow->ct->status & IPS_NAT_MASK) ||
\t    !nf_flow_bridge_pppoe_parse(pkt->skb, &info) ||
\t    info.tcp_control)
\t\treturn -EOPNOTSUPP;

\tif (!nf_flow_bridge_pppoe_ct_match(pkt->skb, &info,
\t\t\t\t   &flow->tuplehash[dir].tuple))
\t\treturn -EOPNOTSUPP;

\trcu_read_lock();
\tutils = rcu_dereference(nf_br_utils_hook);
\tvalid = utils && utils->pppoe_path_valid &&
\t\tutils->pppoe_path_valid(in, out, eth->h_source, eth->h_dest);
\trcu_read_unlock();
\tif (!valid)
\t\treturn -EOPNOTSUPP;

\t/* Use the exact logical egress port (including its service VLAN
\t * netdevice), never a physical lower device or generic FDB redirect.
\t * PPPoE framing is not stripped or reconstructed.
\t */
\tfor (d = 0; d < FLOW_OFFLOAD_DIR_MAX; d++) {
\t\tstruct flow_offload_tuple *t = &flow->tuplehash[d].tuple;
\t\tconst struct net_device *src = d == dir ? in : out;
\t\tconst struct net_device *dst = d == dir ? out : in;

\t\tt->iifidx = src->ifindex;
\t\tt->encap[0].id = info.sid;
\t\tt->encap[0].proto = htons(ETH_P_PPP_SES);
\t\tt->encap_num = 1;
\t\tt->mtu = dst->mtu;
\t\tt->out.ifidx = dst->ifindex;
\t\tt->out.hw_ifidx = dst->ifindex;
\t\tether_addr_copy(t->out.h_source,
\t\t\t\td == dir ? eth->h_source : eth->h_dest);
\t\tether_addr_copy(t->out.h_dest,
\t\t\t\td == dir ? eth->h_dest : eth->h_source);
\t\tt->xmit_type = FLOW_OFFLOAD_XMIT_DIRECT;
\t}

\treturn 0;
}

int flow_offload_bridge_init(struct flow_offload *flow,''')
edit(path, '''\ttuple =  &flow->tuplehash[!dir].tuple;

\t/* The 6.18 direct bridge xmit path''',
'''\tif (pkt->skb->protocol == htons(ETH_P_PPP_SES))
\t\treturn nf_flow_bridge_pppoe_init(flow, pkt, dir, ft, in_dev, out_dev);

\ttuple =  &flow->tuplehash[!dir].tuple;

\t/* The 6.18 direct bridge xmit path''')
# Flow add TCP PPPoE offset fix isolated to flow expression, not global nft meta.
expr='net/netfilter/nft_flow_offload.c'
edit(expr, '#include <net/netfilter/nf_flow_table.h>',
'''#include <net/netfilter/nf_flow_table.h>
#include <net/netfilter/nf_flow_bridge_pppoe.h>''')
edit(expr, '''\t\tthoff = nft_thoff(pkt);
\t\tif (thoff == 0)''',
'''\t\tthoff = nft_thoff(pkt);
\t\tif (!routing && pkt->skb->protocol == htons(ETH_P_PPP_SES)) {
\t\t\tstruct nf_flow_bridge_pppoe info;

\t\t\tif (!nf_flow_bridge_pppoe_parse(pkt->skb, &info) ||
\t\t\t    info.l4proto != IPPROTO_TCP || info.tcp_control)
\t\t\t\tgoto out;
\t\t\tthoff = info.thoff;
\t\t}
\t\tif (thoff == 0)''')
# No software fastpath for any PPPoE flowtable after discovery (including PADT).
inet='net/netfilter/nf_flow_table_inet.c'
edit(inet, '''\tstruct vlan_ethhdr *veth;
\t__be16 proto;

\tswitch''',
'''\tstruct nf_flowtable *flowtable = priv;
\tstruct vlan_ethhdr *veth;
\t__be16 proto;

\t/* Session discovery/PADT invalidates all experimental PPPoE flows.
\t * New admission is disarmed until this explicitly configured table is
\t * destroyed and recreated with fresh conntrack session zones.
\t */
\tif (flowtable->type->family == NFPROTO_BRIDGE &&
\t    skb->protocol == htons(ETH_P_PPP_DISC)) {
\t\tWRITE_ONCE(flowtable->bridge_pppoe_disarmed, true);
\t\treturn NF_ACCEPT;
\t}

\tswitch''')
# software forwarding helper. Uses current packet geometry and skb original PPPoE bytes.
ip='net/netfilter/nf_flow_table_ip.c'
edit(ip, '#include <net/netfilter/nf_flow_table.h>',
'''#include <net/netfilter/nf_flow_table.h>
#include <net/netfilter/nf_flow_bridge_pppoe.h>''')
edit(ip, '''static struct flow_offload_tuple_rhash *
nf_flow_offload_lookup''',
'''static unsigned int
nf_flow_bridge_pppoe_xmit(struct nf_flowtable *flow_table,
\t\t\t   struct flow_offload_tuple_rhash *tuplehash,
\t\t\t   struct sk_buff *skb,
\t\t\t   const struct nf_hook_state *state)
{
\tconst struct flow_offload_tuple *tuple = &tuplehash->tuple;
\tconst struct ethhdr *eth = eth_hdr(skb);
\tconst struct nf_br_utils *utils;
\tstruct nf_flow_bridge_pppoe info;
\tstruct flow_offload *flow;
\tstruct nf_flow_xmit xmit;
\tbool valid;

\t/* Every check precedes skb modification. No decapsulation, NAT,
\t * TTL decrement or synthetic PPPoE re-encapsulation.
\t */
\tif (nf_flowtable_hw_offload(flow_table) ||
\t    !nf_flow_bridge_pppoe_parse(skb, &info) ||
\t    tuple->encap_num != 1 ||
\t    tuple->encap[0].proto != htons(ETH_P_PPP_SES) ||
\t    tuple->encap[0].id != info.sid ||
\t    tuple->iifidx != state->in->ifindex ||
\t    tuple->xmit_type != FLOW_OFFLOAD_XMIT_DIRECT ||
\t    !ether_addr_equal(eth->h_source, tuple->out.h_source) ||
\t    !ether_addr_equal(eth->h_dest, tuple->out.h_dest))
\t\treturn NF_ACCEPT;

\tflow = container_of(tuplehash, struct flow_offload,
\t\t\t    tuplehash[tuple->dir]);
\tif (READ_ONCE(flow_table->bridge_pppoe_disarmed) || info.tcp_control ||
\t    (flow->ct->status & IPS_NAT_MASK)) {
\t\tflow_offload_teardown(flow);
\t\treturn NF_ACCEPT;
\t}

\txmit.outdev = dev_get_by_index_rcu(state->net, tuple->out.ifidx);
\tutils = rcu_dereference(nf_br_utils_hook);
\tvalid = xmit.outdev && utils && utils->pppoe_path_valid &&
\t\tutils->pppoe_path_valid(state->in, xmit.outdev,
\t\t\t\t\teth->h_source, eth->h_dest);
\tif (!valid) {
\t\tflow_offload_teardown(flow);
\t\treturn NF_ACCEPT;
\t}

\t/* Logical Ethernet MTU includes the PPPoE overhead here. */
\tif (skb->len > min_t(unsigned int, tuple->mtu, xmit.outdev->mtu))
\t\treturn NF_ACCEPT;

\tflow_offload_refresh(flow_table, flow, false);
\tif (flow_table->flags & NF_FLOWTABLE_COUNTER)
\t\tnf_ct_acct_update(flow->ct, tuple->dir,
\t\t\t\t  skb->len - PPPOE_SES_HLEN);

\t/* Rebuild only Ethernet header using saved exact MAC pair. The
\t * outgoing VLAN netdev inserts the service tag if configured.
\t */
\txmit.source = tuple->out.h_source;
\txmit.dest = tuple->out.h_dest;
\tskb_clear_tstamp(skb);
\treturn nf_flow_queue_xmit(state->net, skb, &xmit);
}

static struct flow_offload_tuple_rhash *
nf_flow_offload_lookup''')
edit(ip, '''\tret = nf_flow_offload_forward(&ctx, flow_table, tuplehash, skb);''',
'''\tif (flow_table->type->family == NFPROTO_BRIDGE &&
\t    skb->protocol == htons(ETH_P_PPP_SES))
\t\treturn nf_flow_bridge_pppoe_xmit(flow_table, tuplehash, skb, state);

\tret = nf_flow_offload_forward(&ctx, flow_table, tuplehash, skb);''')
edit(ip, '''\tret = nf_flow_offload_ipv6_forward(&ctx, flow_table, tuplehash, skb);''',
'''\tif (flow_table->type->family == NFPROTO_BRIDGE &&
\t    skb->protocol == htons(ETH_P_PPP_SES))
\t\treturn nf_flow_bridge_pppoe_xmit(flow_table, tuplehash, skb, state);

\tret = nf_flow_offload_ipv6_forward(&ctx, flow_table, tuplehash, skb);''')
# ensure any PPPoE frame not matched by strict parser skips generic IP flow lookup before mutation.
edit(ip, '''\tint ret;

\ttuplehash = nf_flow_offload_lookup(&ctx, flow_table, skb);''',
'''\tint ret;

\tif (flow_table->type->family == NFPROTO_BRIDGE &&
\t    skb->protocol == htons(ETH_P_PPP_SES)) {
\t\tstruct nf_flow_bridge_pppoe info;

\t\tif (!nf_flow_bridge_pppoe_parse(skb, &info) ||
\t\t    info.proto != htons(ETH_P_IP))
\t\t\treturn NF_ACCEPT;
\t}

\ttuplehash = nf_flow_offload_lookup(&ctx, flow_table, skb);''')
edit(ip, '''\tint ret;

\ttuplehash = nf_flow_offload_ipv6_lookup(&ctx, flow_table, skb);''',
'''\tint ret;

\tif (flow_table->type->family == NFPROTO_BRIDGE &&
\t    skb->protocol == htons(ETH_P_PPP_SES)) {
\t\tstruct nf_flow_bridge_pppoe info;

\t\tif (!nf_flow_bridge_pppoe_parse(skb, &info) ||
\t\t    info.proto != htons(ETH_P_IPV6))
\t\t\treturn NF_ACCEPT;
\t}

\ttuplehash = nf_flow_offload_ipv6_lookup(&ctx, flow_table, skb);''')
# initialize explicit field and enforce HW driver rejection independently.
core='net/netfilter/nf_flow_table_core.c'
edit(core, '\tINIT_DELAYED_WORK(&flowtable->gc_work, nf_flow_offload_work_gc);',
'''\tWRITE_ONCE(flowtable->bridge_pppoe_disarmed, false);
\tINIT_DELAYED_WORK(&flowtable->gc_work, nf_flow_offload_work_gc);''')
ppe='drivers/net/ethernet/airoha/airoha_ppe.c'
edit(ppe, '''\t\tcase FLOW_ACTION_PPPOE_PUSH:
\t\t\tif (data.pppoe.num == 1 || data.vlan.num == 2)''',
'''\t\tcase FLOW_ACTION_PPPOE_PUSH:
\t\t\t/* The known hardware PPPoE action carries an egress SID,
\t\t\t * not a proven ingress match. No transparent bridge claim.
\t\t\t */
\t\t\tif (rule->is_bridge)
\t\t\t\treturn -EOPNOTSUPP;
\t\t\tif (data.pppoe.num == 1 || data.vlan.num == 2)''')
print("Subject: [PATCH] netfilter: experimental transparent PPPoE session software path\n\n"
      "Requires Graphite z13. Only a software flowtable, explicit session zones,\n"
      "exact logical-port and MAC/SID identity, no nested VLAN and no hardware\n"
      "claim. Preserve the PPPoE frame; disarm at discovery/PADT.\n\n---")
for name,(before,after) in changes.items():
    print(''.join(difflib.unified_diff(before.splitlines(keepends=True),
                         after.splitlines(keepends=True),
                         '/dev/null' if not before else 'a/'+name,'b/'+name)), end='')
