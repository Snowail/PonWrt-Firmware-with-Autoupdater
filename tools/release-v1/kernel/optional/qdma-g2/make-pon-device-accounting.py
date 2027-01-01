#!/usr/bin/env python3
"""Source-only standard MD per-terminal QDMA candidate, default off."""
from pathlib import Path as P
import sys,difflib,re
k=P(sys.argv[1]);out=P(sys.argv[2]);assert not out.exists()
rel=P('drivers/net/ethernet/airoha'); changes={}
def edit(file,a,b):
 p=rel/file
 old,new=changes.get(p,((k/p).read_text(),(k/p).read_text()))
 assert new.count(a)==1,(file,a)
 changes[p]=(old,new.replace(a,b,1))
def inject(file,a,b):edit(file,a,b+'\n'+a)
edit('airoha_eth.h','\tu8 acnt_pon_dir, acnt_pon_owner;','\tu8 acnt_pon_dir, acnt_pon_owner;\n\tu8 acnt_dev_slot, acnt_dev_dir;')
inject('airoha_eth.h','struct airoha_eth {','''#define AIROHA_ACNT_DEV_MAX 96
struct airoha_acnt_dev_owner {
\tbool active;
\tu8 mac[ETH_ALEN];
\tu32 ip;
\tu64 base_bytes[2], base_packets[2];
\tu64 last_bytes[2], last_packets[2];
\tatomic64_t binds[2]; /* engine: QDMA0 DOWN, QDMA1 UP */
};

struct airoha_acnt_dev_state {
\tbool enabled, invalidated;
\tunsigned int count;
\tu64 epoch;
\tchar ppp_name[IFNAMSIZ];
\tstruct airoha_acnt_pon_path path;
\tstruct airoha_acnt_dev_owner owner[AIROHA_ACNT_DEV_MAX];
};
''')
edit('airoha_eth.h','\tstruct airoha_acnt_pon_fixture acnt_pon, acnt_pon_second;','\tstruct airoha_acnt_pon_fixture acnt_pon, acnt_pon_second;\n\tstruct airoha_acnt_dev_state *acnt_dev;')
inject('airoha_eth.h','void airoha_ppe_g2_pon_validate(struct airoha_eth *eth);','''struct seq_file;
int airoha_acnt_dev_add(struct airoha_eth *eth, const u8 *mac, u32 ip,
\t\t\tconst char *ppp_name);
int airoha_acnt_dev_show(struct airoha_eth *eth, struct seq_file *m);
static inline bool airoha_acnt_dev_enabled(struct airoha_eth *eth)
{
\treturn eth->acnt_dev && smp_load_acquire(&eth->acnt_dev->enabled) &&
\t       !READ_ONCE(eth->acnt_dev->invalidated);
}
''')
edit('airoha_eth.c','''\t\tof_property_read_bool(eth->dev->of_node,
\t\t\t\t      "graphite,lab-qdma-g2-observe");''','''\t\t(of_property_read_bool(eth->dev->of_node,
\t\t\t\t       "graphite,lab-qdma-g2-observe") ||
\t\t of_property_read_bool(eth->dev->of_node,
\t\t\t\t       "graphite,qdma-g2-device-accounting"));''')
# Suppress activation itself on conflicting production property; both paths disabled.
edit('airoha_eth.c','''\tif (!of_property_read_bool(eth->dev->of_node,
\t\t\t\t   "graphite,lab-qdma-g2-activate"))''','''\tif (of_property_read_bool(eth->dev->of_node,
\t\t\t\t  "graphite,qdma-g2-device-accounting") ||
\t    !of_property_read_bool(eth->dev->of_node,
\t\t\t\t   "graphite,lab-qdma-g2-activate"))''')
# Lab and production cannot coexist; feature alloc failure is native fallback.
edit('airoha_eth.c','''\teth->acnt_pon.allow = !IS_ENABLED(CONFIG_NET_AIROHA_FLOW_STATS) &&''','''\teth->acnt_pon.allow = !IS_ENABLED(CONFIG_NET_AIROHA_FLOW_STATS) &&
\t\t!of_property_read_bool(eth->dev->of_node,
\t\t\t\t       "graphite,qdma-g2-device-accounting") &&''')
edit('airoha_eth.c','''\t\t\t\t      "graphite,lab-qdma-g2-pon-two-owner");
\terr = airoha_ppe_init(eth);''','''\t\t\t\t      "graphite,lab-qdma-g2-pon-two-owner");
\tif (!IS_ENABLED(CONFIG_NET_AIROHA_FLOW_STATS) &&
\t    eth->qdma[0].acnt_observe && eth->qdma[1].acnt_observe &&
\t    !eth->qdma[0].acnt_lab_requested && !eth->qdma[1].acnt_lab_requested &&
\t    !of_property_read_bool(eth->dev->of_node, "graphite,lab-qdma-g2-activate") &&\n\t    !of_property_read_bool(eth->dev->of_node, "graphite,lab-qdma-g2-observe") &&
\t    !of_property_read_bool(eth->dev->of_node, "graphite,lab-qdma-g2-pon-arm") &&
\t    !of_property_read_bool(eth->dev->of_node, "graphite,lab-qdma-g2-pon-two-owner") &&
\t    of_property_read_bool(eth->dev->of_node, "graphite,qdma-g2-device-accounting"))
\t\teth->acnt_dev = devm_kzalloc(eth->dev, sizeof(*eth->acnt_dev),
\t\t\t\t\t    GFP_KERNEL);
\terr = airoha_ppe_init(eth);''')
edit('airoha_eth.c','''\t\t\tif (unlikely(smp_load_acquire(&eth->acnt_pon.armed)) &&
\t\t\t    !skb_is_nonlinear(q->skb)''','''\t\t\tif (unlikely(smp_load_acquire(&eth->acnt_pon.armed) ||
\t\t\t\t     airoha_acnt_dev_enabled(eth)) &&
\t\t\t    !skb_is_nonlinear(q->skb)''')
edit('airoha_eth.c','''\tif (smp_load_acquire(&dev->eth->acnt_pon.armed))
\t\tWRITE_ONCE(dev->eth->acnt_pon.invalidated, true);''','''\tif (smp_load_acquire(&dev->eth->acnt_pon.armed))
\t\tWRITE_ONCE(dev->eth->acnt_pon.invalidated, true);
\tif (airoha_acnt_dev_enabled(dev->eth))
\t\tWRITE_ONCE(dev->eth->acnt_dev->invalidated, true);''')
# Factor original parser to target/path, unchanged guards.
edit('airoha_ppe.c','''\t\t\t\t     const struct airoha_acnt_pon_fixture *f,
\t\t\t\t     const struct airoha_foe_ipv4_tuple *orig,
\t\t\t\t     bool down, bool pon_rx, u16 gem)
{
\tconst struct airoha_acnt_pon_target *t = &f->target;
\tconst struct airoha_acnt_pon_path *p = &f->path;''','''\t\t\t\t     const struct airoha_acnt_pon_target *t,
\t\t\t\t     const struct airoha_acnt_pon_path *p,
\t\t\t\t     const struct airoha_foe_ipv4_tuple *orig,
\t\t\t\t     bool down, bool pon_rx, u16 gem)
{''')
edit('airoha_ppe.c','''airoha_acnt_pon_rx_tuple(skb, f, &e->data.ipv4.orig_tuple,''','''airoha_acnt_pon_rx_tuple(skb, &f->target, &f->path,
\t\t\t\t       &e->data.ipv4.orig_tuple,''')
# Insert verified process-context registration and monotonic snapshot before L2 resolver.
needle='''static struct net_device *
airoha_ppe_resolve_bridge_port(struct net_device *netdev,'''
control=r'''
static bool airoha_acnt_dev_cfg(struct airoha_eth *eth)
{
\tunsigned int q;
\tif (rcu_access_pointer(eth->npu))
\t\treturn false;
\tfor (q = 0; q < ARRAY_SIZE(eth->qdma); q++) {
\t\tstruct airoha_qdma *d = &eth->qdma[q];
\t\tif (!d->acnt_observe || READ_ONCE(d->acnt_fault) ||
\t\t    d->acnt_lab_owned || d->acnt_lab_requested ||
\t\t    airoha_qdma_rr(d, REG_QDMA_ACNT_CFG) !=
\t\t\t(QDMA_ACNT_EN | QDMA_ACNT_CPU_RX_EN))
\t\t\treturn false;
\t}
\treturn true;
}

static bool airoha_acnt_dev_path_valid(struct airoha_eth *eth)
{
\tstruct airoha_acnt_dev_state *s = eth->acnt_dev;
\tstruct airoha_acnt_pon_target t = {};
\tstruct airoha_acnt_pon_path p;

\tlockdep_assert_held(&flow_offload_mutex);
\tif (!airoha_acnt_dev_enabled(eth))
\t\treturn false;
\tstrscpy(t.ppp_name, s->ppp_name, sizeof(t.ppp_name));
\tif (!airoha_acnt_dev_cfg(eth) ||
\t    airoha_acnt_pon_path(eth, &t, &p) || memcmp(&p, &s->path, sizeof(p))) {
\t\tWRITE_ONCE(s->invalidated, true);
\t\treturn false;
\t}
\treturn true;
}

static bool airoha_acnt_dev_ip(u32 ip)
{
\treturn (ip & 0xff000000) == 0x0a000000 ||
\t       (ip & 0xfff00000) == 0xac100000 ||
\t       (ip & 0xffff0000) == 0xc0a80000;
}

int airoha_acnt_dev_add(struct airoha_eth *eth, const u8 *mac, u32 ip,
\t\t\tconst char *ppp_name)
{
\tstruct airoha_acnt_dev_state *s = eth->acnt_dev;
\tstruct airoha_acnt_dev_owner *o;
\tstruct airoha_acnt_pon_target t = {};
\tstruct airoha_acnt_pon_path p, verify;
\tunsigned int q, i, slot;
\tu64 bytes, packets, again_bytes, again_packets;
\tint err = -EOPNOTSUPP;

\tif (!s || !is_valid_ether_addr(mac) || !airoha_acnt_dev_ip(ip) ||
\t    !dev_valid_name(ppp_name) || strlen(ppp_name) >= sizeof(t.ppp_name))
\t\treturn -EINVAL;
\tstrscpy(t.ppp_name, ppp_name, sizeof(t.ppp_name));
\tmutex_lock(&flow_offload_mutex);
\tif (READ_ONCE(s->invalidated))
\t\tgoto out;
\tif (!airoha_acnt_dev_cfg(eth)) {
\t\tif (s->enabled)
\t\t\tWRITE_ONCE(s->invalidated, true);
\t\tgoto out;
\t}
\tif (smp_load_acquire(&s->enabled) &&
\t    (!airoha_acnt_dev_path_valid(eth) || strcmp(s->ppp_name, ppp_name)))
\t\tgoto out;
\terr = airoha_acnt_pon_path(eth, &t, &p);
\tif (err)
\t\tgoto out;
\tif (ip == p.wan_ip || ether_addr_equal(mac, p.peer_mac) ||
\t    ether_addr_equal(mac, p.local_mac)) {
\t\terr = -EINVAL;
\t\tgoto out;
\t}
\tfor (i = 0; i < s->count; i++) {
\t\to = &s->owner[i];
\t\tif (ether_addr_equal(mac, o->mac) || ip == o->ip) {
\t\t\terr = ether_addr_equal(mac, o->mac) && ip == o->ip ? 0 : -EEXIST;
\t\t\tgoto out;
\t\t}
\t}
\tif (s->count == AIROHA_ACNT_DEV_MAX) {
\t\terr = -ENOSPC;
\t\tgoto out;
\t}
\tslot = s->count + 1;
\to = &s->owner[slot - 1];
\t/* Read a never assigned slot before publication. No reset, no reuse. */
\tfor (q = 0; q < ARRAY_SIZE(eth->qdma); q++) {
\t\terr = airoha_qdma_g2_read(&eth->qdma[q], slot, &bytes, &packets);
\t\tif (!err)
\t\t\terr = airoha_qdma_g2_read(&eth->qdma[q], slot, &again_bytes, &again_packets);
\t\tif (err || bytes != again_bytes || packets != again_packets ||
\t\t    bytes > U64_MAX - (1ULL << 40) || packets > U64_MAX - (1ULL << 40)) {
\t\t\tWRITE_ONCE(s->invalidated, true);
\t\t\terr = err ?: -EBUSY;
\t\t\tgoto out;
\t\t}
\t\to->base_bytes[q] = o->last_bytes[q] = bytes;
\t\to->base_packets[q] = o->last_packets[q] = packets;
\t}
\terr = airoha_acnt_pon_path(eth, &t, &verify);
\tif (err || memcmp(&p, &verify, sizeof(p)) || !airoha_acnt_dev_cfg(eth) ||
\t    (s->enabled && memcmp(&p, &s->path, sizeof(p)))) {
\t\tWRITE_ONCE(s->invalidated, true);
\t\terr = err ?: -ESTALE;
\t\tgoto out;
\t}
\tif (!s->enabled) {
\t\ts->path = p;
\t\tstrscpy(s->ppp_name, ppp_name, sizeof(s->ppp_name));
\t\ts->epoch = ktime_get_boottime_ns();
\t}
\tether_addr_copy(o->mac, mac);
\to->ip = ip;
\tatomic64_set(&o->binds[0], 0);
\tatomic64_set(&o->binds[1], 0);
\tsmp_store_release(&o->active, true);
\ts->count++;
\tsmp_store_release(&s->enabled, true);
\terr = 0;
out:
\tmutex_unlock(&flow_offload_mutex);
\treturn err;
}

int airoha_acnt_dev_show(struct airoha_eth *eth, struct seq_file *m)
{
\tstruct airoha_acnt_dev_state *s = eth->acnt_dev;
\tunsigned int i, q;
\tu64 bytes, packets;
\tbool valid;

\tif (!s)
\t\treturn -EOPNOTSUPP;
\tmutex_lock(&flow_offload_mutex);
\tvalid = airoha_acnt_dev_path_valid(eth);
\tfor (i = 0; valid && i < s->count; i++) {
\t\tstruct airoha_acnt_dev_owner *o = &s->owner[i];

\t\tfor (q = 0; q < ARRAY_SIZE(eth->qdma); q++) {
\t\t\tif (airoha_qdma_g2_read(&eth->qdma[q], i + 1, &bytes, &packets) ||
\t\t\t    bytes < o->last_bytes[q] || packets < o->last_packets[q] ||
\t\t\t    (!atomic64_read(&o->binds[q]) &&
\t\t\t     (bytes != o->base_bytes[q] || packets != o->base_packets[q]))) {
\t\t\t\tWRITE_ONCE(s->invalidated, true);
\t\t\t\tvalid = false;
\t\t\t\tbreak;
\t\t\t}
\t\t\to->last_bytes[q] = bytes;
\t\t\to->last_packets[q] = packets;
\t\t}
\t}
\t/* Revalidate after sampling; a bad epoch never publishes numeric rows. */
\tvalid = valid && airoha_acnt_dev_path_valid(eth);
\tseq_puts(m, "schema graphite-qdma-g2-device-v1\nscope routed_ipv4_nat_pon_lan1_hw\n");
\tseq_printf(m, "epoch %llu state %s owners %u capacity %u\n",
\t\t   s->epoch, valid ? "valid" : READ_ONCE(s->invalidated) ? "invalid" :
\t\t   "disabled", s->count, AIROHA_ACNT_DEV_MAX);
\tfor (i = 0; i < s->count; i++) {
\t\tstruct airoha_acnt_dev_owner *o = &s->owner[i];

\t\tfor (q = 0; q < ARRAY_SIZE(eth->qdma); q++) {
\t\t\tbool measured = valid && atomic64_read(&o->binds[q]);

\t\t\tseq_printf(m, "owner %pM slot %u direction %s %s",
\t\t\t\t   o->mac, i + 1, q ? "up" : "down",
\t\t\t\t   measured ? "measured" : "unknown");
\t\t\tif (measured)
\t\t\t\tseq_printf(m, " bytes %llu packets %llu",
\t\t\t\t\t   o->last_bytes[q] - o->base_bytes[q],
\t\t\t\t\t   o->last_packets[q] - o->base_packets[q]);
\t\t\tseq_putc(m, '\n');
\t\t}
\t}
\tmutex_unlock(&flow_offload_mutex);
\treturn 0;
}
'''
inject('airoha_ppe.c',needle,control)
# NOTE raw strings above contain literal backslash-t from generator; normalize before diff.
p=rel/'airoha_ppe.c';old,cur=changes[p];changes[p]=(old,cur.replace('\\t','\t'))
# Insert dynamic target helper before selector; exact tuple checker reused.
needle='''static struct airoha_acnt_pon_fixture *
airoha_acnt_pon_select'''
target=r'''
static bool airoha_acnt_dev_target(const struct airoha_acnt_dev_state *s,
\t\t\t\t  const struct airoha_acnt_dev_owner *o,
\t\t\t\t  const struct airoha_foe_entry *h, u8 dir,
\t\t\t\t  u8 proto, struct airoha_acnt_pon_target *t)
{
\tconst struct airoha_foe_ipv4_tuple *orig = &h->ipv4.orig_tuple;
\tconst struct airoha_foe_ipv4_tuple *next = &h->ipv4.new_tuple;

\tif (!smp_load_acquire(&o->active) ||
\t    (dir != 1 && dir != 2) ||
\t    (dir == 1 ? orig->src_ip : next->dest_ip) != o->ip ||
\t    FIELD_GET(AIROHA_FOE_IB1_BIND_PACKET_TYPE, h->ib1) != PPE_PKT_TYPE_IPV4_HNAPT ||
\t    (proto != IPPROTO_TCP && proto != IPPROTO_UDP) ||
\t    !!(h->ib1 & AIROHA_FOE_IB1_BIND_UDP) != (proto == IPPROTO_UDP))
\t\treturn false;
\tmemset(t, 0, sizeof(*t));
\tether_addr_copy(t->host_mac, o->mac);
\tt->host_ip = o->ip;
\tt->proto = proto;
\tstrscpy(t->ppp_name, s->ppp_name, sizeof(t->ppp_name));
\tif (dir == 1) {
\t\tt->remote_ip = orig->dest_ip;
\t\tt->remote_port = orig->dest_port;
\t\tt->local_port = orig->src_port;
\t\tt->nat_port = next->src_port;
\t} else if (dir == 2) {
\t\tt->remote_ip = orig->src_ip;
\t\tt->remote_port = orig->src_port;
\t\tt->local_port = next->dest_port;
\t\tt->nat_port = orig->dest_port;
\t} else {
\t\treturn false;
\t}
\treturn t->remote_ip != s->path.wan_ip && airoha_acnt_pon_target_valid(t) &&
\t       airoha_acnt_pon_dir(t, &s->path, orig, next) == dir;
}
'''
inject('airoha_ppe.c',needle,target.replace('\\t','\t'))
# Derive production TC qualification from exactly the original guard body.
p=rel/'airoha_ppe.c';old,cur=changes[p]
a=old.index('static void airoha_acnt_pon_prepare(');z=old.index('\nstatic int airoha_ppe_flow_offload_replace',a)
f=old[a:z]
start=f.index('\tstruct flow_match_ipv4_addrs addr;')
decl=f[start:f.index('\tu8 dir, diag_dir;')]
body=f[f.index('\tif (!smp_load_acquire(&f->armed)'):f.index('\t/* Recheck live PPPoE')]
body=re.sub(r'^\s*airoha_pon_diag_note\(f, diag_dir, AIROHA_PON_DIAG_[A-Z_]+\);\n','\n',body,flags=re.M)
body=body.replace('!smp_load_acquire(&f->armed) || READ_ONCE(f->invalidated) ||\n\t    ','').replace('proto != f->target.proto ||\n\t    ','')
x=body.index('\tdir = airoha_acnt_pon_dir(');y=body.index('\tdst =',x)
body=body[:x]+'''\tdir = e->egress_dev->port->id == 2 ? 1 :
\t      e->egress_dev->port->id == 4 ? 2 : 0;
\tif (!dir)
\t\treturn;
\tfor (i = 0; i < s->count; i++) {
\t\tif (airoha_acnt_dev_target(s, &s->owner[i], h, dir, proto, &t))
\t\t\tbreak;
\t}
\tif (i == s->count)
\t\treturn;
'''+body[y:]
body=body.replace('f->path','s->path').replace('f->target','t')
# Remove empty extra newline inside braces only; all existing returns remain.
body=body.replace('{\n\n','{\n')
prod='''static void airoha_acnt_dev_prepare(struct airoha_eth *eth,
\t\t\t\t    struct airoha_flow_table_entry *e,
\t\t\t\t    struct flow_rule *rule, u8 proto)
{
\tstruct airoha_acnt_dev_state *s = eth->acnt_dev;
\tstruct airoha_foe_entry *h = &e->data;
\tstruct airoha_foe_mac_info *mac = &h->ipv4.l2;
\tstruct airoha_acnt_pon_target t;
'''+decl+'''\tu8 dir;
\tunsigned int i;

\tif (!airoha_acnt_dev_enabled(eth))
\t\treturn;
'''+body+'''\tif (!airoha_acnt_dev_path_valid(eth))
\t\treturn;
\te->acnt_dev_slot = i + 1;
\te->acnt_dev_dir = dir;
}

'''
changes[p]=(old,cur.replace('\nstatic int airoha_ppe_flow_offload_replace','\n'+prod+'static int airoha_ppe_flow_offload_replace',1))
edit('airoha_ppe.c','\tairoha_acnt_pon_prepare(eth, e, rule, l4proto);','\tairoha_acnt_pon_prepare(eth, e, rule, l4proto);\n\tairoha_acnt_dev_prepare(eth, e, rule, l4proto);')
# Bind only already qualified new native template, count duplicates only for this path.
bind=r'''
static struct airoha_acnt_dev_owner *
airoha_acnt_dev_bind(struct airoha_eth *eth, struct airoha_flow_table_entry *e,
\t\t\tstruct sk_buff *skb, bool rx_wlan, bool pon_rx, u16 gem)
{
\tstruct airoha_acnt_dev_state *s = eth->acnt_dev;
\tstruct airoha_acnt_dev_owner *o;
\tstruct airoha_acnt_pon_target t;
\tstruct airoha_gdm_dev *in;
\tu8 dir = e->acnt_dev_dir;
\tu8 proto = (e->data.ib1 & AIROHA_FOE_IB1_BIND_UDP) ? IPPROTO_UDP : IPPROTO_TCP;

\tif (!airoha_acnt_dev_enabled(eth) || !e->acnt_dev_slot ||
\t    e->acnt_dev_slot > AIROHA_ACNT_DEV_MAX || (dir != 1 && dir != 2) ||
\t    rx_wlan || !skb->dev || e->data.ipv4.l2.meter)
\t\treturn NULL;
\tif (!airoha_acnt_dev_cfg(eth)) {
\t\tWRITE_ONCE(s->invalidated, true);
\t\treturn NULL;
\t}
\to = &s->owner[e->acnt_dev_slot - 1];
\tif (!airoha_acnt_dev_target(s, o, &e->data, dir, proto, &t))
\t\treturn NULL;
\tin = netdev_priv(skb->dev);
\tif (!airoha_is_valid_gdm_dev(eth, in) ||
\t    (dir == 1 ? (in->port->id != 4 || in->nbq || !airoha_is_lan_gdm_dev(in)) :
\t     (in->port->id != 2 || !test_bit(AIROHA_DEV_F_PON, &in->flags))))
\t\treturn NULL;
\tif (!airoha_acnt_pon_rx_tuple(skb, &t, &s->path,
\t\t\t\t       &e->data.ipv4.orig_tuple, dir == 2, pon_rx, gem))
\t\treturn NULL;
\treturn o;
}
static bool airoha_acnt_dev_unique(struct airoha_ppe *ppe, u32 index,
\t\t\t\t  struct airoha_foe_entry *hwe)
{
\tstruct airoha_flow_table_entry *other;
\tunsigned int matches = 0;

\thlist_for_each_entry(other, &ppe->foe_flow[index], list) {
\t\tif (other->type != FLOW_TYPE_L2_SUBFLOW &&
\t\t    airoha_ppe_foe_compare_entry(other, hwe))
\t\t\tmatches++;
\t\tif (matches > 1)
\t\t\treturn false;
\t}
\treturn matches == 1;
}
'''
inject('airoha_ppe.c','static void airoha_ppe_foe_insert_entry(struct airoha_ppe *ppe,',bind.replace('\\t','\t'))
edit('airoha_ppe.c','\tunsigned int acnt_matches = 0;','\tunsigned int acnt_matches = 0;\n\tstruct airoha_acnt_dev_owner *owner;')
edit('airoha_ppe.c','''\t\t\te->data.ipv4.l2.meter = saved;
\t\t} else {
\t\t\tairoha_ppe_foe_commit_entry(ppe, &e->data, hash, rx_wlan);''','''\t\t\te->data.ipv4.l2.meter = saved;
\t\t} else if (unlikely(e->acnt_dev_slot && state == AIROHA_FOE_STATE_UNBIND &&
\t\t\t\t    !fin_relearn && !rx_wlan &&
\t\t\t\t    (owner = airoha_acnt_dev_bind(ppe->eth, e, skb, rx_wlan,
\t\t\t\t\t\t\t    pon_rx, gem)) &&
\t\t\t\t    airoha_acnt_dev_unique(ppe, index, hwe))) {
\t\t\tu32 saved = e->data.ipv4.l2.meter;

\t\t\tu32p_replace_bits(&e->data.ipv4.l2.meter, e->acnt_dev_slot,
\t\t\t\t\t  AIROHA_FOE_ACNT_GRP3);
\t\t\tif (!airoha_ppe_foe_commit_entry(ppe, &e->data, hash, rx_wlan))
\t\t\t\tatomic64_inc(&owner->binds[e->acnt_dev_dir == 1 ? 1 : 0]);
\t\t\telse
\t\t\t\tWRITE_ONCE(ppe->eth->acnt_dev->invalidated, true);
\t\t\te->data.ipv4.l2.meter = saved;
\t\t} else {
\t\t\tairoha_ppe_foe_commit_entry(ppe, &e->data, hash, rx_wlan);''')
# Root-only strict input/output files.
needle='int airoha_ppe_debugfs_init(struct airoha_ppe *ppe)'
dbg=r'''
static ssize_t airoha_acnt_dev_add_write(struct file *file, const char __user *user,
\t\t\t\t\tsize_t count, loff_t *pos)
{
\tstruct airoha_ppe *ppe = file->private_data;
\tchar buf[128], *cursor, *tok[3], *v;
\tconst char *end;
\tunsigned int n = 0;
\tu8 mac[ETH_ALEN];
\t__be32 ip;
\tint err;

\tif (!ns_capable(&init_user_ns, CAP_NET_ADMIN))
\t\treturn -EPERM;
\tif (!count || count >= sizeof(buf) || *pos)
\t\treturn -EINVAL;
\tif (copy_from_user(buf, user, count))
\t\treturn -EFAULT;
\tif (memchr(buf, 0, count))
\t\treturn -EINVAL;
\tbuf[count] = 0;
\tcursor = strim(buf);
\twhile ((v = strsep(&cursor, " \t\r\n")) != NULL) {
\t\tif (!*v)
\t\t\tcontinue;
\t\tif (n >= ARRAY_SIZE(tok))
\t\t\treturn -EINVAL;
\t\ttok[n++] = v;
\t}
\tif (n != ARRAY_SIZE(tok) || strlen(tok[0]) != 17 || !mac_pton(tok[0], mac) ||
\t    !in4_pton(tok[1], -1, (u8 *)&ip, -1, &end) || *end)
\t\treturn -EINVAL;
\terr = airoha_acnt_dev_add(ppe->eth, mac, ntohl(ip), tok[2]);
\tif (err)
\t\treturn err;
\t*pos += count;
\treturn count;
}
static const struct file_operations airoha_acnt_dev_add_fops = {
\t.owner = THIS_MODULE,
\t.open = simple_open,
\t.write = airoha_acnt_dev_add_write,
};
static int airoha_acnt_dev_debug_show(struct seq_file *m, void *v)
{
\tstruct airoha_ppe *ppe = m->private;

\treturn airoha_acnt_dev_show(ppe->eth, m);
}
static int airoha_acnt_dev_debug_open(struct inode *inode, struct file *file)
{
\t/* 192 rows fit in this buffer; avoid seq_file overflow restarting
\t * the entire hardware snapshot for each buffer growth.
\t */
\treturn single_open_size(file, airoha_acnt_dev_debug_show,
\t\t\t\tinode->i_private, 32 * 1024);
}
static const struct file_operations airoha_acnt_dev_debug_fops = {
\t.owner = THIS_MODULE,
\t.open = airoha_acnt_dev_debug_open,
\t.read = seq_read,
\t.llseek = seq_lseek,
\t.release = single_release,
};
'''
inject('airoha_ppe_debugfs.c',needle,dbg.replace('\\t','\t'))
edit('airoha_ppe_debugfs.c','''\tdebugfs_create_file("qdma_g2_raw", 0400, ppe->debugfs_dir, ppe,''','''\tif (ppe->eth->acnt_dev) {
\t\tdebugfs_create_file("qdma_g2_devices_add", 0200, ppe->debugfs_dir, ppe,
\t\t\t\t    &airoha_acnt_dev_add_fops);
\t\tdebugfs_create_file("qdma_g2_devices", 0400, ppe->debugfs_dir, ppe,
\t\t\t\t    &airoha_acnt_dev_debug_fops);
\t}
\tdebugfs_create_file("qdma_g2_raw", 0400, ppe->debugfs_dir, ppe,''')
diff=''.join(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+str(p),'b/'+str(p))) for p,(old,new) in changes.items())
out.write_text(diff)
