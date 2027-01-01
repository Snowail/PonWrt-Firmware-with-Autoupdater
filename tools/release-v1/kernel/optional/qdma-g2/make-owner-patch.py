#!/usr/bin/env python3
"""Generate third-stage static two-endpoint test assignment patch."""
from pathlib import Path
import difflib,sys
base=Path(sys.argv[1])/'drivers/net/ethernet/airoha'
files={}
def edit(name,old,new):
    orig=files.get(name,(base/name).read_text())
    assert orig.count(old)==1,(name,old)
    files[name]=orig.replace(old,new)
edit('airoha_regs.h','#define QDMA_ACNT_EN                 BIT(31)', '''#define QDMA_ACNT_EN                 BIT(31)
#define QDMA_ACNT_CPU_RX_EN          BIT(3)''')
edit('airoha_eth.h','\tstruct list_head gc_node;\n\n\t/* Must be last', '''\tstruct list_head gc_node;
	/* Optional test-only ownership; no persistent group in template. */
	int acnt_test_ingress;
	s8 acnt_test_dsa;
	u8 acnt_test_dir;

	/* Must be last''')
edit('airoha_eth.h','struct airoha_eth {', '''/* Two reserved lab slots, never cleared or reused. */
#define AIROHA_ACNT_TEST_UP 125U
#define AIROHA_ACNT_TEST_DOWN 126U
struct airoha_acnt_test_owner {
	bool ready;
	u8 host_mac[ETH_ALEN], peer_mac[ETH_ALEN];
	u32 host_ip, peer_ip, peer_port;
	u64 baseline_bytes[AIROHA_MAX_NUM_QDMA][2];
	u64 baseline_packets[AIROHA_MAX_NUM_QDMA][2];
	atomic64_t binds[2];
};

struct airoha_eth {''')
edit('airoha_eth.h','\tstruct airoha_qdma qdma[AIROHA_MAX_NUM_QDMA];','''\tstruct airoha_qdma qdma[AIROHA_MAX_NUM_QDMA];
	struct airoha_acnt_test_owner acnt_test;''')
edit('airoha_eth.c','static int airoha_qdma_init(struct platform_device', '''/*
 * Test ownership is explicitly a two-endpoint, static fixture, not a
 * production allocator. Require observe-only, unchanged known CFG and
 * stable raw baselines. Never clear any count or claim other groups.
 */
static void airoha_qdma_g2_test_start(struct airoha_eth *eth)
{
	struct airoha_acnt_test_owner *t = &eth->acnt_test;
	struct device_node *np = eth->dev->of_node;
	unsigned int i, dir;
	u64 bytes, packets;

	if (IS_ENABLED(CONFIG_NET_AIROHA_FLOW_STATS) ||
	    !of_property_read_bool(np, "graphite,lab-qdma-g2-owner-qualified"))
		return;
	if (of_property_read_u32(np, "graphite,lab-qdma-g2-host-ip",
				 &t->host_ip) ||
	    of_property_read_u32(np, "graphite,lab-qdma-g2-peer-ip",
				 &t->peer_ip) ||
	    of_property_read_u32(np, "graphite,lab-qdma-g2-peer-port",
				 &t->peer_port) ||
	    of_property_count_u8_elems(np, "graphite,lab-qdma-g2-host-mac") != ETH_ALEN ||
	    of_property_count_u8_elems(np, "graphite,lab-qdma-g2-peer-mac") != ETH_ALEN ||
	    of_property_read_u8_array(np, "graphite,lab-qdma-g2-host-mac",
				      t->host_mac, ETH_ALEN) ||
	    of_property_read_u8_array(np, "graphite,lab-qdma-g2-peer-mac",
				      t->peer_mac, ETH_ALEN))
		return;

	/* RFC 5737 lab subnets only, distinct unicast endpoints, LAN2..4. */
	if ((t->host_ip & 0xffffff00U) != 0xc0000200U ||
	    (t->peer_ip & 0xffffff00U) != 0xc6336400U ||
	    !(t->host_ip & 0xff) || (t->host_ip & 0xff) == 255 ||
	    !(t->peer_ip & 0xff) || (t->peer_ip & 0xff) == 255 ||
	    t->peer_port < 2 || t->peer_port > 4 ||
	    !is_valid_ether_addr(t->host_mac) ||
	    !is_valid_ether_addr(t->peer_mac) ||
	    ether_addr_equal(t->host_mac, t->peer_mac))
		return;

	for (i = 0; i < ARRAY_SIZE(eth->qdma); i++) {
		struct airoha_qdma *q = &eth->qdma[i];

		if (!q->acnt_observe || q->acnt_lab_requested ||
		    q->acnt_lab_owned || q->acnt_fault ||
		    airoha_qdma_rr(q, REG_QDMA_ACNT_CFG) !=
			(QDMA_ACNT_EN | QDMA_ACNT_CPU_RX_EN))
			return;
		for (dir = 0; dir < 2; dir++) {
			unsigned int slot = AIROHA_ACNT_TEST_UP + dir;

			if (airoha_qdma_g2_read(q, slot, &bytes, &packets))
				return;
			/* Arbitrary initial values are permitted, but no wrap
			 * is assumed. Keep ample headroom for bounded test.
			 */
			if (bytes > U64_MAX - (1ULL << 40) ||
			    packets > U64_MAX - (1ULL << 40))
				return;
			t->baseline_bytes[i][dir] = bytes;
			t->baseline_packets[i][dir] = packets;
			if (airoha_qdma_g2_read(q, slot, &bytes, &packets) ||
			    bytes != t->baseline_bytes[i][dir] ||
			    packets != t->baseline_packets[i][dir])
				return;
		}
	}
	atomic64_set(&t->binds[0], 0);
	atomic64_set(&t->binds[1], 0);
	WRITE_ONCE(t->ready, true);
	dev_info(eth->dev, "QDMA static fixture owner enabled (no clear, no reuse)\\n");
}

static int airoha_qdma_init(struct platform_device''')
edit('airoha_eth.c','\tairoha_qdma_g2_lab_start(eth);\n\terr = airoha_ppe_init(eth);','''\tairoha_qdma_g2_lab_start(eth);
	airoha_qdma_g2_test_start(eth);
	err = airoha_ppe_init(eth);''')
edit('airoha_ppe.c','#include <net/ip.h>', '''#include <net/dst_metadata.h>
#include <net/ip.h>''')
edit('airoha_ppe.c','static void airoha_ppe_foe_insert_entry(struct airoha_ppe *ppe,', '''/*
 * Test-only new BIND assignment, preserving the existing template.
 * Exact RX metadata is checked before DSA demux. No WED, bridge,
 * tunneling, PPPoE, VLAN, NAT or route-role heuristics.
 */
static bool airoha_ppe_g2_test_bind(struct airoha_eth *eth,
				    struct airoha_flow_table_entry *e,
				    struct sk_buff *skb, bool rx_wlan)
{
	struct airoha_acnt_test_owner *t = &eth->acnt_test;
	struct metadata_dst *md;
	const u8 *src;
	unsigned int i;

	if (!READ_ONCE(t->ready) || !e->acnt_test_dir || rx_wlan ||
	    rcu_access_pointer(eth->npu) ||
	    !skb->dev || skb->dev->ifindex != e->acnt_test_ingress ||
	    !net_eq(dev_net(skb->dev), &init_net) ||
	    !skb_mac_header_was_set(skb) || skb->protocol != htons(ETH_P_IP))
		return false;
	md = skb_metadata_dst(skb);
	if (e->acnt_test_dsa >= 0) {
		if (!md || md->type != METADATA_HW_PORT_MUX ||
		    md->u.port_info.port_id != e->acnt_test_dsa)
			return false;
	} else if (md) {
		return false;
	}
	src = e->acnt_test_dir == 1 ? t->host_mac : t->peer_mac;
	if (!ether_addr_equal(eth_hdr(skb)->h_source, src))
		return false;

	for (i = 0; i < ARRAY_SIZE(eth->qdma); i++) {
		struct airoha_qdma *q = &eth->qdma[i];

		if (READ_ONCE(q->acnt_fault) ||
		    airoha_qdma_rr(q, REG_QDMA_ACNT_CFG) !=
			(QDMA_ACNT_EN | QDMA_ACNT_CPU_RX_EN))
			return false;
	}
	return true;
}

static void airoha_ppe_foe_insert_entry(struct airoha_ppe *ppe,''')
edit('airoha_ppe.c','\tindex = airoha_ppe_foe_get_entry_hash(ppe, hwe);\n\thlist_for_each_entry_safe(e, n, &ppe->foe_flow[index], list)', """\tindex = airoha_ppe_foe_get_entry_hash(ppe, hwe);
	if (unlikely(READ_ONCE(ppe->eth->acnt_test.ready)) &&
	    state == AIROHA_FOE_STATE_UNBIND && !fin_relearn && !rx_wlan) {
		struct airoha_flow_table_entry *other;

		/* Native key excludes ingress. Any duplicate software key
		 * makes this lab's ownership unqualified; keep offload.
		 */
		hlist_for_each_entry(other, &ppe->foe_flow[index], list) {
			if (other->type != FLOW_TYPE_L2_SUBFLOW &&
			    airoha_ppe_foe_compare_entry(other, hwe))
				acnt_matches++;
			if (acnt_matches > 1)
				break;
		}
	}
	hlist_for_each_entry_safe(e, n, &ppe->foe_flow[index], list)""")
edit('airoha_ppe.c','\tu32 index, state;\n\n\tspin_lock_bh(&ppe_lock);','''\tu32 index, state;
	unsigned int acnt_matches = 0;

	spin_lock_bh(&ppe_lock);''')
edit('airoha_ppe.c','\t\tairoha_ppe_foe_commit_entry(ppe, &e->data, hash, rx_wlan);\n\t\tcommit_done = true;', '''\t\tif (unlikely(acnt_matches == 1 &&
			     airoha_ppe_g2_test_bind(ppe->eth, e, skb, rx_wlan))) {
			/* Only the known IPv4 meter field; preserve high MTU
			 * and low 9 meter bits. Restore template regardless
			 * of commit result so rebind cannot inherit ownership.
			 */
			u32 saved = e->data.ipv4.l2.meter;
			u32 slot = AIROHA_ACNT_TEST_UP + e->acnt_test_dir - 1;

			u32p_replace_bits(&e->data.ipv4.l2.meter, slot,
					  AIROHA_FOE_ACNT_GRP3);
			if (!airoha_ppe_foe_commit_entry(ppe, &e->data, hash, rx_wlan))
				atomic64_inc(&ppe->eth->acnt_test.binds[e->acnt_test_dir - 1]);
			e->data.ipv4.l2.meter = saved;
		} else {
			airoha_ppe_foe_commit_entry(ppe, &e->data, hash, rx_wlan);
		}
		commit_done = true;''')
edit('airoha_ppe.c','static int airoha_ppe_flow_offload_replace(struct airoha_eth *eth,', '''static bool airoha_ppe_g2_test_port(struct airoha_eth *eth,
				    struct net_device *ndev, bool host,
				    int *conduit, s8 *dsa)
{
	struct net_device *base = ndev;
	struct airoha_gdm_dev *dev;
	int port;

	if (!ndev || !net_eq(dev_net(ndev), &init_net))
		return false;
	port = airoha_get_dsa_port(&base);
	dev = netdev_priv(base);
	if (!airoha_is_valid_gdm_dev(eth, dev) ||
	    !airoha_is_lan_gdm_dev(dev))
		return false;
	if (host) {
		if (port >= 0 || dev->port->id != 4 || dev->nbq != 0)
			return false;
	} else if (port != eth->acnt_test.peer_port || dev->port->id != 1) {
		return false;
	}
	*conduit = base->ifindex;
	*dsa = port < 0 ? -1 : port;
	return true;
}

static void airoha_ppe_g2_test_prepare(struct airoha_eth *eth,
				       struct airoha_flow_table_entry *e,
				       struct flow_rule *rule,
				       struct net_device *odev, u8 proto)
{
	struct airoha_acnt_test_owner *t = &eth->acnt_test;
	struct airoha_foe_entry *hwe = &e->data;
	struct airoha_foe_ipv4_tuple *orig = &hwe->ipv4.orig_tuple;
	struct airoha_foe_ipv4_tuple *new = &hwe->ipv4.new_tuple;
	struct flow_match_ipv4_addrs addr;
	struct flow_match_ports ports;
	struct flow_match_meta meta;
	struct net_device *in;
	const u8 *dst;
	int in_conduit, out_conduit;
	s8 in_dsa, out_dsa;
	bool up;

	if (!READ_ONCE(t->ready) || !e->egress_dev || rule->is_bridge ||
	    !odev || (proto != IPPROTO_TCP && proto != IPPROTO_UDP) ||
	    FIELD_GET(AIROHA_FOE_IB1_BIND_PACKET_TYPE, hwe->ib1) !=
		PPE_PKT_TYPE_IPV4_HNAPT ||
	    !(hwe->ib1 & AIROHA_FOE_IB1_BIND_TTL) ||
	    (hwe->ib1 & (AIROHA_FOE_IB1_BIND_PPPOE |
			 AIROHA_FOE_IB1_BIND_VLAN_LAYER)) ||
	    !(hwe->ipv4.ib2 & AIROHA_FOE_IB2_PSE_QOS) ||
	    (hwe->ipv4.ib2 & AIROHA_FOE_IB2_MULTICAST) ||
	    hwe->ipv4.l2.meter || memcmp(orig, new, sizeof(*orig)))
		return;

	if (orig->src_ip == t->host_ip && orig->dest_ip == t->peer_ip)
		up = true;
	else if (orig->src_ip == t->peer_ip && orig->dest_ip == t->host_ip)
		up = false;
	else
		return;
	dst = up ? t->peer_mac : t->host_mac;
	if (hwe->ipv4.l2.common.dest_mac_hi != get_unaligned_be32(dst) ||
	    hwe->ipv4.l2.common.dest_mac_lo != get_unaligned_be16(dst + 4) ||
	    FIELD_GET(AIROHA_FOE_IB2_PSE_PORT, hwe->ipv4.ib2) !=
		(up ? FE_PSE_PORT_GDM1 : FE_PSE_PORT_GDM4))
		return;

	if (!flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_IPV4_ADDRS) ||
	    !flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_PORTS) ||
	    !flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_META))
		return;
	flow_rule_match_ipv4_addrs(rule, &addr);
	flow_rule_match_ports(rule, &ports);
	flow_rule_match_meta(rule, &meta);
	if (addr.mask->src != htonl(U32_MAX) ||
	    addr.mask->dst != htonl(U32_MAX) ||
	    ports.mask->src != htons(U16_MAX) ||
	    ports.mask->dst != htons(U16_MAX) ||
	    (u32)meta.mask->ingress_ifindex != U32_MAX)
		return;

	in = dev_get_by_index(&init_net, meta.key->ingress_ifindex);
	if (!in)
		return;
	if (airoha_ppe_g2_test_port(eth, in, up, &in_conduit, &in_dsa) &&
	    airoha_ppe_g2_test_port(eth, odev, !up, &out_conduit, &out_dsa)) {
		e->acnt_test_ingress = in_conduit;
		e->acnt_test_dsa = in_dsa;
		e->acnt_test_dir = up ? 1 : 2;
	}
	dev_put(in);
}

static int airoha_ppe_flow_offload_replace(struct airoha_eth *eth,''')
edit('airoha_ppe.c','\tmemcpy(&e->data, &hwe, sizeof(e->data));\n\n\terr = airoha_ppe_foe_flow_commit_entry', '''\tmemcpy(&e->data, &hwe, sizeof(e->data));
	airoha_ppe_g2_test_prepare(eth, e, rule, odev, l4proto);

	err = airoha_ppe_foe_flow_commit_entry''')
edit('airoha_ppe_debugfs.c','\tseq_puts(m, "assignment: disabled; G0/G1 reserved\\n");','''\tif (READ_ONCE(ppe->eth->acnt_test.ready)) {
		struct airoha_acnt_test_owner *t = &ppe->eth->acnt_test;
		unsigned int q, dir;

		seq_printf(m, "assignment: static fixture up=%u down=%u binds=%lld/%lld\\n",
			   AIROHA_ACNT_TEST_UP, AIROHA_ACNT_TEST_DOWN,
			   atomic64_read(&t->binds[0]), atomic64_read(&t->binds[1]));
		for (q = 0; q < ARRAY_SIZE(ppe->eth->qdma); q++)
			for (dir = 0; dir < 2; dir++)
				seq_printf(m, "baseline qdma%u slot=%u bytes=%llu packets=%llu\\n",
					   q, AIROHA_ACNT_TEST_UP + dir,
					   t->baseline_bytes[q][dir],
					   t->baseline_packets[q][dir]);
	} else {
		seq_puts(m, "assignment: disabled; G0/G1 reserved\\n");
	}''')
print('From: PonWrt Graphite\nSubject: [PATCH] net: airoha: optional static wired IPv4 accounting fixture\n\nRequires observe and activation optional patches; no production DT change.\n')
for name, modified in files.items():
    path='drivers/net/ethernet/airoha/'+name
    print(''.join(difflib.unified_diff((base/name).read_text().splitlines(True),modified.splitlines(True),fromfile='a/'+path,tofile='b/'+path)),end='')
