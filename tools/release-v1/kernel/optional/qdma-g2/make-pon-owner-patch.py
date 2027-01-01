#!/usr/bin/env python3
"""Generate separate, default-off routed PON one-flow fixture."""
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
	u8 acnt_pon_dir;

	/* Must be last''')
edit('airoha_eth.h','struct airoha_eth {', '''/* Test fixture: exactly one prospectively selected IPv4 NAT tuple. */
#define AIROHA_ACNT_PON_UP 125U
#define AIROHA_ACNT_PON_DOWN 126U
struct airoha_acnt_pon_target {
	u8 host_mac[ETH_ALEN];
	u32 host_ip, remote_ip;
	u16 local_port, nat_port, remote_port;
	u8 proto;
	char ppp_name[IFNAMSIZ];
};

struct airoha_acnt_pon_path {
	u32 wan_ip;
	int ppp_ifindex, pon_ifindex;
	u16 vlan, sid, gem;
	u8 tcont;
	u8 peer_mac[ETH_ALEN], local_mac[ETH_ALEN];
};

struct airoha_acnt_pon_fixture {
	bool allow, armed, invalidated;
	struct airoha_acnt_pon_target target;
	struct airoha_acnt_pon_path path;
	u64 baseline_bytes[AIROHA_MAX_NUM_QDMA][2];
	u64 baseline_packets[AIROHA_MAX_NUM_QDMA][2];
	atomic64_t binds[2];
};

struct airoha_eth {''')
edit('airoha_eth.h','\tstruct airoha_qdma qdma[AIROHA_MAX_NUM_QDMA];','''\tstruct airoha_qdma qdma[AIROHA_MAX_NUM_QDMA];
	struct airoha_acnt_pon_fixture acnt_pon;''')
edit('airoha_eth.h','void airoha_ppe_check_skb(struct airoha_ppe_dev *dev, struct sk_buff *skb,','''void airoha_ppe_g2_pon_validate(struct airoha_eth *eth);
int airoha_ppe_g2_pon_arm(struct airoha_eth *eth,
			  const struct airoha_acnt_pon_target *target);
void airoha_ppe_check_skb_pon(struct airoha_ppe_dev *dev,
			      struct sk_buff *skb, u16 hash, u16 gem);
void airoha_ppe_check_skb(struct airoha_ppe_dev *dev, struct sk_buff *skb,''')
edit('airoha_eth.c','\tairoha_qdma_g2_lab_start(eth);\n\terr = airoha_ppe_init(eth);','''\tairoha_qdma_g2_lab_start(eth);
	eth->acnt_pon.allow = !IS_ENABLED(CONFIG_NET_AIROHA_FLOW_STATS) &&
		eth->qdma[0].acnt_observe && eth->qdma[1].acnt_observe &&
		!eth->qdma[0].acnt_lab_requested &&
		!eth->qdma[1].acnt_lab_requested &&
		of_property_read_bool(eth->dev->of_node,
				      "graphite,lab-qdma-g2-pon-arm");
	err = airoha_ppe_init(eth);''')
edit('airoha_eth.c','\t\tif (reason == PPE_CPU_REASON_HIT_UNBIND_RATE_REACHED)\n\t\t\tairoha_ppe_check_skb(&eth->ppe->dev, q->skb, hash,\n\t\t\t\t\t     false);','''\t\tif (reason == PPE_CPU_REASON_HIT_UNBIND_RATE_REACHED) {
			if (unlikely(smp_load_acquire(&eth->acnt_pon.armed)) &&
			    !skb_is_nonlinear(q->skb) && !skb_is_gso(q->skb) &&
			    test_bit(AIROHA_DEV_F_PON, &dev->flags))
				airoha_ppe_check_skb_pon(&eth->ppe->dev, q->skb,
						     hash, FIELD_GET(QDMA_ETH_RXMSG_GEM_MASK, msg0));
			else
				airoha_ppe_check_skb(&eth->ppe->dev, q->skb, hash,
						 false);
		}''')
edit('airoha_eth.c','\tmutex_lock(&flow_offload_mutex);\n\tdrain = READ_ONCE(dev->pon_qdma_tag) != 0;', '''\tmutex_lock(&flow_offload_mutex);
	if (smp_load_acquire(&dev->eth->acnt_pon.armed))
		WRITE_ONCE(dev->eth->acnt_pon.invalidated, true);
	drain = READ_ONCE(dev->pon_qdma_tag) != 0;''')
edit('airoha_ppe.c','#include <linux/ip.h>','''#include <linux/ip.h>
#include <linux/inetdevice.h>
#include <linux/if_arp.h>''')
edit('airoha_ppe.c','static struct net_device *\nairoha_ppe_resolve_bridge_port', '''/*
 * Discover current native PPPoE session and PON mapping from the same
 * kernel forward-path API used by nft offload. Do not guess WAN IP/SID.
 * The caller serializes mapping replacement with flow_offload_mutex.
 */
static int airoha_acnt_pon_path(struct airoha_eth *eth,
				const struct airoha_acnt_pon_target *target,
				struct airoha_acnt_pon_path *out)
{
	struct net_device_path_ctx ctx = {};
	struct net_device_path_stack stack;
	struct airoha_flow_data data = {};
	struct airoha_gdm_dev *pon;
	struct net_device *ppp;
	struct in_device *in;
	struct in_ifaddr *ifa;
	u32 tag;
	int addr_count = 0, err = -EOPNOTSUPP;

	lockdep_assert_held(&flow_offload_mutex);
	memset(out, 0, sizeof(*out));
	ppp = dev_get_by_name(&init_net, target->ppp_name);
	if (!ppp)
		return -ENODEV;
	if (ppp->type != ARPHRD_PPP || !netif_running(ppp))
		goto put;
	ctx.dev = ppp;
	rcu_read_lock();
	in = __in_dev_get_rcu(ppp);
	if (in)
		in_dev_for_each_ifa_rcu(ifa, in) {
			if (!ifa->ifa_local)
				continue;
			out->wan_ip = ntohl(ifa->ifa_local);
			addr_count++;
		}
	if (addr_count != 1 || dev_fill_forward_path(&ctx, &stack) ||
	    stack.num_paths != 3 ||
	    stack.path[0].type != DEV_PATH_PPPOE ||
	    stack.path[0].dev != ppp ||
	    stack.path[1].type != DEV_PATH_VLAN ||
	    stack.path[2].type != DEV_PATH_ETHERNET ||
	    stack.path[0].encap.proto != htons(ETH_P_PPP_SES) ||
	    stack.path[1].encap.proto != htons(ETH_P_8021Q) ||
	    !stack.path[2].dev || !stack.path[1].dev)
		goto unlock;
	pon = netdev_priv(stack.path[2].dev);
	if (!airoha_is_valid_gdm_dev(eth, pon) ||
	    pon->port->id != 2 ||
	    !test_bit(AIROHA_DEV_F_PON, &pon->flags) ||
	    !netif_running(stack.path[2].dev) ||
	    !netif_carrier_ok(stack.path[2].dev) ||
	    !stack.path[0].encap.id || !stack.path[1].encap.id ||
	    stack.path[1].encap.id >= 4095 ||
	    !is_valid_ether_addr(stack.path[0].encap.h_dest) ||
	    !is_valid_ether_addr(stack.path[1].dev->dev_addr))
		goto unlock;
	out->ppp_ifindex = ppp->ifindex;
	out->pon_ifindex = stack.path[2].dev->ifindex;
	out->sid = stack.path[0].encap.id;
	out->vlan = stack.path[1].encap.id;
	ether_addr_copy(out->peer_mac, stack.path[0].encap.h_dest);
	ether_addr_copy(out->local_mac, stack.path[1].dev->dev_addr);
	/* PON mapping dereference is already protected by flow_offload_mutex. */
	data.vlan.num = 1;
	data.vlan.hdr[0].id = out->vlan;
	data.vlan.hdr[0].proto = htons(ETH_P_8021Q);
	err = airoha_ppe_pon_select_flow(pon, &data, &tag);
	if (err)
		goto unlock;
	if (!(tag & AIROHA_PON_QDMA_VALID) || (tag & AIROHA_PON_QDMA_EPON)) {
		err = -EOPNOTSUPP;
		goto unlock;
	}
	out->gem = FIELD_GET(AIROHA_PON_QDMA_GEM_MASK, tag);
	out->tcont = FIELD_GET(AIROHA_PON_QDMA_TCONT_MASK, tag);
	err = 0;
unlock:
	rcu_read_unlock();
put:
	dev_put(ppp);
	return err;
}

static bool airoha_acnt_pon_target_valid(const struct airoha_acnt_pon_target *t)
{
	u32 ip = t->host_ip;

	/* RFC1918 owner only; one exact transport tuple. */
	if ((ip & 0xff000000) != 0x0a000000 &&
	    (ip & 0xfff00000) != 0xac100000 &&
	    (ip & 0xffff0000) != 0xc0a80000)
		return false;
	return is_valid_ether_addr(t->host_mac) &&
		t->remote_ip && t->remote_ip != t->host_ip &&
		(t->remote_ip >> 28) < 0xe && t->remote_port &&
		t->local_port && t->nat_port &&
		(t->proto == IPPROTO_TCP || t->proto == IPPROTO_UDP) &&
		t->ppp_name[0];
}

int airoha_ppe_g2_pon_arm(struct airoha_eth *eth,
			  const struct airoha_acnt_pon_target *target)
{
	struct airoha_acnt_pon_fixture *f = &eth->acnt_pon;
	struct airoha_acnt_pon_path path, verify;
	unsigned int q, dir;
	u64 bytes, packets;
	int err = -EOPNOTSUPP;

	if (!f->allow || !airoha_acnt_pon_target_valid(target))
		return -EINVAL;
	mutex_lock(&flow_offload_mutex);
	if (smp_load_acquire(&f->armed)) {
		err = -EBUSY;
		goto out;
	}
	if (rcu_access_pointer(eth->npu))
		goto out;
	err = airoha_acnt_pon_path(eth, target, &path);
	if (err)
		goto out;
	if (path.wan_ip == target->host_ip ||
	    path.wan_ip == target->remote_ip ||
	    ether_addr_equal(path.peer_mac, target->host_mac) ||
	    ether_addr_equal(path.local_mac, target->host_mac)) {
		err = -EOPNOTSUPP;
		goto out;
	}
	for (q = 0; q < ARRAY_SIZE(eth->qdma); q++) {
		struct airoha_qdma *qdma = &eth->qdma[q];

		err = -EBUSY;
		if (!qdma->acnt_observe || qdma->acnt_lab_owned ||
		    qdma->acnt_lab_requested || qdma->acnt_fault ||
		    airoha_qdma_rr(qdma, REG_QDMA_ACNT_CFG) !=
			(QDMA_ACNT_EN | QDMA_ACNT_CPU_RX_EN))
			goto out;
		for (dir = 0; dir < 2; dir++) {
			unsigned int slot = AIROHA_ACNT_PON_UP + dir;

			err = airoha_qdma_g2_read(qdma, slot, &bytes, &packets);
			if (err)
				goto out;
			err = -EBUSY;
			if (bytes > U64_MAX - (1ULL << 40) ||
			    packets > U64_MAX - (1ULL << 40))
				goto out;
			f->baseline_bytes[q][dir] = bytes;
			f->baseline_packets[q][dir] = packets;
			err = airoha_qdma_g2_read(qdma, slot, &bytes, &packets);
			if (err)
				goto out;
			err = -EBUSY;
			if (bytes != f->baseline_bytes[q][dir] ||
			    packets != f->baseline_packets[q][dir])
				goto out;
		}
	}
	err = airoha_acnt_pon_path(eth, target, &verify);
	if (err)
		goto out;
	if (memcmp(&path, &verify, sizeof(path))) {
		err = -ESTALE;
		goto out;
	}
	f->target = *target;
	f->path = path;
	atomic64_set(&f->binds[0], 0);
	atomic64_set(&f->binds[1], 0);
	smp_store_release(&f->armed, true);
	err = 0;
out:
	mutex_unlock(&flow_offload_mutex);
	return err;
}

void airoha_ppe_g2_pon_validate(struct airoha_eth *eth)
{
	struct airoha_acnt_pon_fixture *f = &eth->acnt_pon;
	struct airoha_acnt_pon_path check;
	unsigned int i;

	if (!smp_load_acquire(&f->armed) || READ_ONCE(f->invalidated))
		return;
	mutex_lock(&flow_offload_mutex);
	if (airoha_acnt_pon_path(eth, &f->target, &check) ||
	    memcmp(&check, &f->path, sizeof(check)) ||
	    rcu_access_pointer(eth->npu))
		WRITE_ONCE(f->invalidated, true);
	for (i = 0; i < ARRAY_SIZE(eth->qdma); i++)
		if (READ_ONCE(eth->qdma[i].acnt_fault) ||
		    airoha_qdma_rr(&eth->qdma[i], REG_QDMA_ACNT_CFG) !=
			(QDMA_ACNT_EN | QDMA_ACNT_CPU_RX_EN))
			WRITE_ONCE(f->invalidated, true);
	mutex_unlock(&flow_offload_mutex);
}

static struct net_device *
airoha_ppe_resolve_bridge_port''')
print('From: PonWrt Graphite\nSubject: [PATCH] net: airoha: opt-in routed PON one-shot accounting fixture\n\nRequires qdma-g2-observe.patch and qdma-g2-activation-lab.patch.\n')
# Remaining driver insertions added below before emitting.
def emit():
    for name, modified in files.items():
        path='drivers/net/ethernet/airoha/'+name
        print(''.join(difflib.unified_diff((base/name).read_text().splitlines(True),modified.splitlines(True),fromfile='a/'+path,tofile='b/'+path)),end='')
edit('airoha_ppe.c','static void airoha_ppe_foe_insert_entry(struct airoha_ppe *ppe,', '''/*
 * Exact NAT directions, including unchanged remote tuple and prospectively
 * selected local/translated port. Return 1=upload, 2=download, 0=unknown.
 */
static u8 airoha_acnt_pon_dir(const struct airoha_acnt_pon_target *t,
			      const struct airoha_acnt_pon_path *p,
			      const struct airoha_foe_ipv4_tuple *orig,
			      const struct airoha_foe_ipv4_tuple *next)
{
	if (orig->src_ip == t->host_ip && orig->src_port == t->local_port &&
	    orig->dest_ip == t->remote_ip && orig->dest_port == t->remote_port &&
	    next->src_ip == p->wan_ip && next->src_port == t->nat_port &&
	    next->dest_ip == t->remote_ip && next->dest_port == t->remote_port)
		return 1;
	if (orig->src_ip == t->remote_ip && orig->src_port == t->remote_port &&
	    orig->dest_ip == p->wan_ip && orig->dest_port == t->nat_port &&
	    next->src_ip == t->remote_ip && next->src_port == t->remote_port &&
	    next->dest_ip == t->host_ip && next->dest_port == t->local_port)
		return 2;
	return 0;
}

static bool airoha_acnt_pon_rx_tuple(struct sk_buff *skb,
				     const struct airoha_acnt_pon_fixture *f,
				     const struct airoha_foe_ipv4_tuple *orig,
				     bool down, bool pon_rx, u16 gem)
{
	const struct airoha_acnt_pon_target *t = &f->target;
	const struct airoha_acnt_pon_path *p = &f->path;
	const struct ethhdr *eh;
	struct vlan_hdr vh;
	struct iphdr ip;
	u8 ph[PPPOE_SES_HLEN], ports[4];
	int offset, plen = 0;
	__be16 proto;

	if (!skb_mac_header_was_set(skb) || !skb->dev ||
	    !net_eq(dev_net(skb->dev), &init_net) ||
	    skb_is_nonlinear(skb) || skb_is_gso(skb))
		return false;
	eh = eth_hdr(skb);
	offset = skb_mac_offset(skb) + ETH_HLEN;
	if (offset < 0 || offset > skb->len)
		return false;
	proto = eh->h_proto;
	if (down) {
		if (!pon_rx || gem != p->gem ||
		    skb->dev->ifindex != p->pon_ifindex ||
		    !ether_addr_equal(eh->h_source, p->peer_mac) ||
		    !ether_addr_equal(eh->h_dest, p->local_mac) ||
		    proto != htons(ETH_P_8021Q) ||
		    skb_copy_bits(skb, offset, &vh, sizeof(vh)) ||
		    (ntohs(vh.h_vlan_TCI) & VLAN_VID_MASK) != p->vlan ||
		    vh.h_vlan_encapsulated_proto != htons(ETH_P_PPP_SES))
			return false;
		offset += VLAN_HLEN;
		if (skb_copy_bits(skb, offset, ph, sizeof(ph)) ||
		    ph[0] != 0x11 || ph[1] ||
		    get_unaligned_be16(ph + 2) != p->sid ||
		    get_unaligned_be16(ph + 6) != PPP_IP)
			return false;
		plen = get_unaligned_be16(ph + 4) - 2;
		if (plen < sizeof(ip) + 8)
			return false;
		offset += PPPOE_SES_HLEN;
	} else if (pon_rx || proto != htons(ETH_P_IP) ||
		   !ether_addr_equal(eh->h_source, t->host_mac)) {
		return false;
	}

	if (skb_copy_bits(skb, offset, &ip, sizeof(ip)) ||
	    ip.version != 4 || ip.ihl != 5 || ip_is_fragment(&ip) ||
	    ip.protocol != t->proto ||
	    ntohl(ip.saddr) != orig->src_ip ||
	    ntohl(ip.daddr) != orig->dest_ip ||
	    ntohs(ip.tot_len) < sizeof(ip) +
		(t->proto == IPPROTO_TCP ? 20 : 8) ||
	    offset + ntohs(ip.tot_len) > skb->len ||
	    (down && plen != ntohs(ip.tot_len)))
		return false;
	if (skb_copy_bits(skb, offset + sizeof(ip), ports, sizeof(ports)))
		return false;
	return get_unaligned_be16(ports) == orig->src_port &&
		get_unaligned_be16(ports + 2) == orig->dest_port;
}

static bool airoha_acnt_pon_bind(struct airoha_eth *eth,
				 struct airoha_flow_table_entry *e,
				 struct sk_buff *skb, bool rx_wlan,
				 bool pon_rx, u16 gem)
{
	struct airoha_acnt_pon_fixture *f = &eth->acnt_pon;
	struct airoha_gdm_dev *ingress;
	unsigned int i;

	if (!smp_load_acquire(&f->armed) || READ_ONCE(f->invalidated) ||
	    !e->acnt_pon_dir || rx_wlan || rcu_access_pointer(eth->npu) ||
	    !skb->dev || e->data.ipv4.l2.meter)
		return false;
	ingress = netdev_priv(skb->dev);
	if (!airoha_is_valid_gdm_dev(eth, ingress))
		return false;
	if (e->acnt_pon_dir == 1) {
		if (ingress->port->id != 4 || ingress->nbq ||
		    !airoha_is_lan_gdm_dev(ingress))
			return false;
	} else if (ingress->port->id != 2 ||
		   !test_bit(AIROHA_DEV_F_PON, &ingress->flags)) {
		return false;
	}
	for (i = 0; i < ARRAY_SIZE(eth->qdma); i++) {
		struct airoha_qdma *q = &eth->qdma[i];

		if (READ_ONCE(q->acnt_fault) ||
		    airoha_qdma_rr(q, REG_QDMA_ACNT_CFG) !=
			(QDMA_ACNT_EN | QDMA_ACNT_CPU_RX_EN))
			return false;
	}
	return airoha_acnt_pon_rx_tuple(skb, f, &e->data.ipv4.orig_tuple,
				       e->acnt_pon_dir == 2, pon_rx, gem);
}

static void airoha_ppe_foe_insert_entry(struct airoha_ppe *ppe,''')
edit('airoha_ppe.c','\t\t\t\t\tbool fin_relearn)\n{\n\tstruct airoha_flow_table_entry *e;', '''\t\t\t\t\tbool fin_relearn, bool pon_rx, u16 gem)
{
	struct airoha_flow_table_entry *e;''')
edit('airoha_ppe.c','\tu32 index, state;\n\n\tspin_lock_bh(&ppe_lock);','''\tu32 index, state;
	unsigned int acnt_matches = 0;

	spin_lock_bh(&ppe_lock);''')
edit('airoha_ppe.c','\tindex = airoha_ppe_foe_get_entry_hash(ppe, hwe);\n\thlist_for_each_entry_safe(e, n, &ppe->foe_flow[index], list)', '''\tindex = airoha_ppe_foe_get_entry_hash(ppe, hwe);
	if (unlikely(smp_load_acquire(&ppe->eth->acnt_pon.armed)) &&
	    !READ_ONCE(ppe->eth->acnt_pon.invalidated) &&
	    state == AIROHA_FOE_STATE_UNBIND && !fin_relearn && !rx_wlan) {
		struct airoha_flow_table_entry *other;

		hlist_for_each_entry(other, &ppe->foe_flow[index], list) {
			if (other->type != FLOW_TYPE_L2_SUBFLOW &&
			    airoha_ppe_foe_compare_entry(other, hwe))
				acnt_matches++;
			if (acnt_matches > 1)
				break;
		}
	}
	hlist_for_each_entry_safe(e, n, &ppe->foe_flow[index], list)''')
edit('airoha_ppe.c','\t\tairoha_ppe_foe_commit_entry(ppe, &e->data, hash, rx_wlan);\n\t\tcommit_done = true;', '''\t\tif (unlikely(acnt_matches == 1 &&
			     airoha_acnt_pon_bind(ppe->eth, e, skb, rx_wlan,
						  pon_rx, gem))) {
			u32 saved = e->data.ipv4.l2.meter;
			u32 slot = AIROHA_ACNT_PON_UP + e->acnt_pon_dir - 1;

			u32p_replace_bits(&e->data.ipv4.l2.meter, slot,
					  AIROHA_FOE_ACNT_GRP3);
			if (!airoha_ppe_foe_commit_entry(ppe, &e->data, hash, rx_wlan))
				atomic64_inc(&ppe->eth->acnt_pon.binds[e->acnt_pon_dir - 1]);
			e->data.ipv4.l2.meter = saved;
		} else {
			airoha_ppe_foe_commit_entry(ppe, &e->data, hash, rx_wlan);
		}
		commit_done = true;''')
edit('airoha_ppe.c','static int airoha_ppe_flow_offload_replace(struct airoha_eth *eth,','''static void airoha_acnt_pon_prepare(struct airoha_eth *eth,
				    struct airoha_flow_table_entry *e,
				    struct flow_rule *rule, u8 proto)
{
	struct airoha_acnt_pon_fixture *f = &eth->acnt_pon;
	struct airoha_acnt_pon_path check;
	struct airoha_foe_entry *h = &e->data;
	struct airoha_foe_mac_info *mac = &h->ipv4.l2;
	struct flow_match_ipv4_addrs addr;
	struct flow_match_ports ports;
	struct flow_match_meta meta;
	struct flow_match_vlan vlan;
	struct net_device *in;
	struct airoha_gdm_dev *dev;
	const u8 *dst;
	u32 ib1 = h->ib1, ib2 = h->ipv4.ib2;
	u8 dir;

	if (!smp_load_acquire(&f->armed) || READ_ONCE(f->invalidated) ||
	    !e->egress_dev || rule->is_bridge ||
	    proto != f->target.proto ||
	    FIELD_GET(AIROHA_FOE_IB1_BIND_PACKET_TYPE, ib1) != PPE_PKT_TYPE_IPV4_HNAPT ||
	    !(ib1 & AIROHA_FOE_IB1_BIND_TTL) ||
	    !(ib2 & AIROHA_FOE_IB2_PSE_QOS) ||
	    (ib2 & AIROHA_FOE_IB2_MULTICAST) || mac->meter)
		return;
	dir = airoha_acnt_pon_dir(&f->target, &f->path,
				  &h->ipv4.orig_tuple, &h->ipv4.new_tuple);
	if (!dir)
		return;
	dst = dir == 1 ? f->path.peer_mac : f->target.host_mac;
	if (mac->common.dest_mac_hi != get_unaligned_be32(dst) ||
	    mac->common.dest_mac_lo != get_unaligned_be16(dst + 4) ||
	    FIELD_GET(AIROHA_FOE_IB2_PSE_PORT, ib2) !=
		(dir == 1 ? FE_PSE_PORT_GDM2 : FE_PSE_PORT_GDM4))
		return;

	if (!flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_IPV4_ADDRS) ||
	    !flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_PORTS) ||
	    !flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_META) ||
	    flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_CVLAN))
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

	if (dir == 1) {
		if (e->egress_dev->port->id != 2 ||
		    !test_bit(AIROHA_DEV_F_PON, &e->egress_dev->flags) ||
		    !(ib1 & AIROHA_FOE_IB1_BIND_PPPOE) ||
		    FIELD_GET(AIROHA_FOE_IB1_BIND_VLAN_LAYER, ib1) != 1 ||
		    mac->common.vlan1 != f->path.vlan ||
		    mac->pppoe_id != f->path.sid ||
		    mac->common.etype != f->path.gem ||
		    FIELD_GET(AIROHA_FOE_CHANNEL, h->ipv4.data) != f->path.tcont ||
		    FIELD_GET(AIROHA_FOE_IB2_NBQ, ib2) != f->path.tcont ||
		    mac->common.src_mac_hi != get_unaligned_be32(f->path.local_mac) ||
		    mac->src_mac_lo != get_unaligned_be16(f->path.local_mac + 4) ||
		    flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_VLAN))
			return;
	} else {
		if (e->egress_dev->port->id != 4 || e->egress_dev->nbq ||
		    !airoha_is_lan_gdm_dev(e->egress_dev) ||
		    (ib1 & (AIROHA_FOE_IB1_BIND_PPPOE |
			    AIROHA_FOE_IB1_BIND_VLAN_LAYER)) ||
		    !flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_VLAN))
			return;
		flow_rule_match_vlan(rule, &vlan);
		if (vlan.key->vlan_id != f->path.vlan ||
		    vlan.mask->vlan_id != VLAN_VID_MASK ||
		    vlan.key->vlan_tpid != htons(ETH_P_8021Q) ||
		    vlan.mask->vlan_tpid != htons(U16_MAX))
			return;
	}

	in = dev_get_by_index(&init_net, meta.key->ingress_ifindex);
	if (!in)
		return;
	dev = netdev_priv(in);
	if (!airoha_is_valid_gdm_dev(eth, dev) ||
	    (dir == 1 ? (dev->port->id != 4 || dev->nbq ||
			 !airoha_is_lan_gdm_dev(dev)) :
			(dev->port->id != 2 || in->ifindex != f->path.pon_ifindex ||
			 !test_bit(AIROHA_DEV_F_PON, &dev->flags)))) {
		dev_put(in);
		return;
	}
	dev_put(in);
	/* Recheck live PPPoE address/session/path and native bearer mapping.
	 * Any drift expires coverage for this boot, never allows re-arm.
	 */
	if (airoha_acnt_pon_path(eth, &f->target, &check) ||
	    memcmp(&check, &f->path, sizeof(check))) {
		WRITE_ONCE(f->invalidated, true);
		return;
	}
	e->acnt_pon_dir = dir;
}

static int airoha_ppe_flow_offload_replace(struct airoha_eth *eth,''')
edit('airoha_ppe.c','\tmemcpy(&e->data, &hwe, sizeof(e->data));\n\n\terr = airoha_ppe_foe_flow_commit_entry', '''\tmemcpy(&e->data, &hwe, sizeof(e->data));
	airoha_acnt_pon_prepare(eth, e, rule, l4proto);

	err = airoha_ppe_foe_flow_commit_entry''')
edit('airoha_ppe.c','bool rx_wlan, bool fin_relearn)\n{\n\tstruct airoha_ppe *ppe', '''bool rx_wlan, bool fin_relearn,
						  bool pon_rx, u16 gem)
{
	struct airoha_ppe *ppe''')
edit('airoha_ppe.c','\tairoha_ppe_foe_insert_entry(ppe, skb, hash, rx_wlan, fin_relearn);','''\tairoha_ppe_foe_insert_entry(ppe, skb, hash, rx_wlan, fin_relearn,
				    pon_rx, gem);''')
edit('airoha_ppe.c','\tairoha_ppe_check_skb_internal(dev, skb, hash, rx_wlan, false);\n}', '''\tairoha_ppe_check_skb_internal(dev, skb, hash, rx_wlan, false, false, 0);
}

void airoha_ppe_check_skb_pon(struct airoha_ppe_dev *dev,
			      struct sk_buff *skb, u16 hash, u16 gem)
{
	airoha_ppe_check_skb_internal(dev, skb, hash, false, false, true, gem);
}''')
edit('airoha_ppe.c','\tairoha_ppe_check_skb_internal(dev, skb, hash, true, true);','''\tairoha_ppe_check_skb_internal(dev, skb, hash, true, true, false, 0);''')
edit('airoha_ppe_debugfs.c','#include "airoha_regs.h"','''#include <linux/capability.h>
#include <linux/inet.h>
#include "airoha_regs.h"''')
edit('airoha_ppe_debugfs.c','\tseq_puts(m, "assignment: disabled; G0/G1 reserved\\n");','''\tif (smp_load_acquire(&ppe->eth->acnt_pon.armed)) {
		struct airoha_acnt_pon_fixture *f = &ppe->eth->acnt_pon;
		unsigned int engine, dir;

		airoha_ppe_g2_pon_validate(ppe->eth);
		seq_printf(m, "assignment: PON fixture expired=%u binds=%lld/%lld up=%u down=%u\\n",
			   READ_ONCE(f->invalidated), atomic64_read(&f->binds[0]),
			   atomic64_read(&f->binds[1]), AIROHA_ACNT_PON_UP,
			   AIROHA_ACNT_PON_DOWN);
		seq_printf(m, "PON path ifindex=%d ppp=%d vlan=%u sid=%u gem=%u tcont=%u\\n",
			   f->path.pon_ifindex, f->path.ppp_ifindex, f->path.vlan,
			   f->path.sid, f->path.gem, f->path.tcont);
		for (engine = 0; engine < ARRAY_SIZE(ppe->eth->qdma); engine++)
			for (dir = 0; dir < 2; dir++)
				seq_printf(m, "baseline qdma%u slot=%u bytes=%llu packets=%llu\\n",
					   engine, AIROHA_ACNT_PON_UP + dir,
					   f->baseline_bytes[engine][dir],
					   f->baseline_packets[engine][dir]);
	} else {
		seq_puts(m, "assignment: disabled; G0/G1 reserved\\n");
	}''')
edit('airoha_ppe_debugfs.c','int airoha_ppe_debugfs_init(struct airoha_ppe *ppe)', '''/* Root-only one-shot arm; static exact tuple, no policy or device writes.
 * Format: owner-mac owner-ip remote-ip remote-port tcp|udp local-port
 * translated-port ppp-ifname
 */
static ssize_t airoha_acnt_pon_arm_write(struct file *file,
					const char __user *user,
					size_t count, loff_t *pos)
{
	struct airoha_ppe *ppe = file->private_data;
	struct airoha_acnt_pon_target t = {};
	const char *end;
	char buf[256], *cursor, *tok[8], *v;
	__be32 addr;
	unsigned int n = 0;
	int err;

	if (!ns_capable(&init_user_ns, CAP_NET_ADMIN))
		return -EPERM;
	if (!count || count >= sizeof(buf) || *pos)
		return -EINVAL;
	if (copy_from_user(buf, user, count))
		return -EFAULT;
	if (memchr(buf, 0, count))
		return -EINVAL;
	buf[count] = 0;
	cursor = strim(buf);
	while ((v = strsep(&cursor, " \\t\\r\\n")) != NULL) {
		if (!*v)
			continue;
		if (n >= ARRAY_SIZE(tok))
			return -EINVAL;
		tok[n++] = v;
	}
	if (n != ARRAY_SIZE(tok) || strlen(tok[0]) != 17 ||
	    !mac_pton(tok[0], t.host_mac))
		return -EINVAL;
	if (!in4_pton(tok[1], -1, (u8 *)&addr, -1, &end) || *end)
		return -EINVAL;
	t.host_ip = ntohl(addr);
	if (!in4_pton(tok[2], -1, (u8 *)&addr, -1, &end) || *end)
		return -EINVAL;
	t.remote_ip = ntohl(addr);
	if (kstrtou16(tok[3], 10, &t.remote_port) ||
	    kstrtou16(tok[5], 10, &t.local_port) ||
	    kstrtou16(tok[6], 10, &t.nat_port) ||
	    strlen(tok[7]) >= sizeof(t.ppp_name) || !dev_valid_name(tok[7]))
		return -EINVAL;
	if (!strcmp(tok[4], "tcp"))
		t.proto = IPPROTO_TCP;
	else if (!strcmp(tok[4], "udp"))
		t.proto = IPPROTO_UDP;
	else
		return -EINVAL;
	strscpy(t.ppp_name, tok[7], sizeof(t.ppp_name));
	err = airoha_ppe_g2_pon_arm(ppe->eth, &t);
	if (err)
		return err;
	*pos += count;
	return count;
}

static const struct file_operations airoha_acnt_pon_arm_fops = {
	.owner = THIS_MODULE,
	.open = simple_open,
	.write = airoha_acnt_pon_arm_write,
};

int airoha_ppe_debugfs_init(struct airoha_ppe *ppe)''')
edit('airoha_ppe_debugfs.c','\tppe->debugfs_dir = debugfs_create_dir("ppe", NULL);','''\tppe->debugfs_dir = debugfs_create_dir("ppe", NULL);
	if (ppe->eth->acnt_pon.allow)
		debugfs_create_file("qdma_g2_pon_arm", 0200, ppe->debugfs_dir,
				    ppe, &airoha_acnt_pon_arm_fops);''')
emit()
