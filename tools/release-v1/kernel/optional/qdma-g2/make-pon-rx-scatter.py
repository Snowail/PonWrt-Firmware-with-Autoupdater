#!/usr/bin/env python3
"""Generate exact r6 source-only correction for an armed upstream scattered skb."""
from pathlib import Path as P
import sys,difflib
k=P(sys.argv[1]);out=P(sys.argv[2]);assert not out.exists()
rel=P('drivers/net/ethernet/airoha'); changes={}
def edit(file,a,b):
    p=rel/file
    old,new=changes.get(p,((k/p).read_text(),(k/p).read_text()))
    assert new.count(a)==1,(file,a)
    changes[p]=(old,new.replace(a,b,1))
edit('airoha_eth.h','\tAIROHA_PON_DIAG_BIND_RX_SHAPE,\n','''\tAIROHA_PON_DIAG_BIND_RX_SHAPE,
\tAIROHA_PON_DIAG_BIND_RX_NONLINEAR_SEEN,
\tAIROHA_PON_DIAG_BIND_RX_GSO,
\tAIROHA_PON_DIAG_BIND_RX_NONLINEAR_REJECT,
\tAIROHA_PON_DIAG_BIND_RX_OTHER,
''')
needle='static bool airoha_acnt_pon_rx_tuple('
helper='''/* The normal GDM RX check runs before napi_gro_receive(). Non-linear
 * upstream data may be a single frame scattered across QDMA descriptors.
 * Do not use GSO aggregates or scattered downstream PON GEM metadata.
 */
static enum airoha_pon_diag_stage
airoha_acnt_pon_rx_shape(struct sk_buff *skb, bool down)
{
\tint macoff;

\tif (skb_is_gso(skb))
\t\treturn AIROHA_PON_DIAG_BIND_RX_GSO;
\tif (down && skb_is_nonlinear(skb))
\t\treturn AIROHA_PON_DIAG_BIND_RX_NONLINEAR_REJECT;
\tif (!skb_mac_header_was_set(skb) || !skb->dev ||
\t    !net_eq(dev_net(skb->dev), &init_net))
\t\treturn AIROHA_PON_DIAG_BIND_RX_OTHER;
\tmacoff = skb_mac_offset(skb);
\t/* This MAC header was pulled by eth_type_trans(). Validate its
\t * entire extent before skb_copy_bits may read negative headroom.
\t */
\tif (macoff < -(int)skb_headroom(skb) ||
\t    macoff > (int)skb_headlen(skb) - ETH_HLEN)
\t\treturn AIROHA_PON_DIAG_BIND_RX_OTHER;
\treturn AIROHA_PON_DIAG_MAX;
}

'''
edit('airoha_ppe.c',needle,helper+needle)
edit('airoha_ppe.c','\tconst struct ethhdr *eh;\n\tstruct vlan_hdr vh;','\tstruct ethhdr eh;\n\tstruct vlan_hdr vh;')
edit('airoha_ppe.c','''\tif (!skb_mac_header_was_set(skb) || !skb->dev ||
\t    !net_eq(dev_net(skb->dev), &init_net) ||
\t    skb_is_nonlinear(skb) || skb_is_gso(skb))
\t\treturn false;
\teh = eth_hdr(skb);
\toffset = skb_mac_offset(skb) + ETH_HLEN;
\tif (offset < 0 || offset > skb->len)
\t\treturn false;
\tproto = eh->h_proto;''','''\tif (airoha_acnt_pon_rx_shape(skb, down) != AIROHA_PON_DIAG_MAX)
\t\treturn false;
\toffset = skb_mac_offset(skb);
\tif (skb_copy_bits(skb, offset, &eh, sizeof(eh)))
\t\treturn false;
\toffset += ETH_HLEN;
\tif (offset < 0 || offset > skb->len)
\t\treturn false;
\tproto = eh.h_proto;''')
edit('airoha_ppe.c','''!ether_addr_equal(eh->h_source, p->peer_mac) ||
\t\t    !ether_addr_equal(eh->h_dest, p->local_mac)''','''!ether_addr_equal(eh.h_source, p->peer_mac) ||
\t\t    !ether_addr_equal(eh.h_dest, p->local_mac)''')
edit('airoha_ppe.c','!ether_addr_equal(eh->h_source, t->host_mac)','!ether_addr_equal(eh.h_source, t->host_mac)')
edit('airoha_ppe.c','''\t    offset + ntohs(ip.tot_len) > skb->len ||''','''\t    offset > skb->len || ntohs(ip.tot_len) > skb->len - offset ||''')
edit('airoha_ppe.c','''\tu8 diag_dir = airoha_pon_diag_dir(f, &e->data);

\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_BIND_SEEN);''','''\tu8 diag_dir = airoha_pon_diag_dir(f, &e->data);
\tenum airoha_pon_diag_stage shape;

\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_BIND_SEEN);''')
edit('airoha_ppe.c','''\tif (!airoha_acnt_pon_rx_tuple(skb, f, &e->data.ipv4.orig_tuple,
\t\t\t\t       e->acnt_pon_dir == 2, pon_rx, gem)) {
\t\tairoha_pon_diag_note(f, diag_dir,
\t\t\t(skb_is_nonlinear(skb) || skb_is_gso(skb)) ?
\t\t\tAIROHA_PON_DIAG_BIND_RX_SHAPE : AIROHA_PON_DIAG_BIND_RX_TUPLE);
\t\treturn false;
\t}''','''\tif (skb_is_nonlinear(skb))
\t\tairoha_pon_diag_note(f, diag_dir,
\t\t\t\t     AIROHA_PON_DIAG_BIND_RX_NONLINEAR_SEEN);
\tshape = airoha_acnt_pon_rx_shape(skb, e->acnt_pon_dir == 2);
\tif (shape != AIROHA_PON_DIAG_MAX) {
\t\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_BIND_RX_SHAPE);
\t\tairoha_pon_diag_note(f, diag_dir, shape);
\t\treturn false;
\t}
\tif (!airoha_acnt_pon_rx_tuple(skb, f, &e->data.ipv4.orig_tuple,
\t\t\t\t       e->acnt_pon_dir == 2, pon_rx, gem)) {
\t\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_BIND_RX_TUPLE);
\t\treturn false;
\t}''')
edit('airoha_ppe_debugfs.c','\t\t\t\t[AIROHA_PON_DIAG_BIND_RX_SHAPE] = "bind_rx_shape",\n','''\t\t\t\t[AIROHA_PON_DIAG_BIND_RX_SHAPE] = "bind_rx_shape",
\t\t\t\t[AIROHA_PON_DIAG_BIND_RX_NONLINEAR_SEEN] = "bind_rx_nonlinear_seen",
\t\t\t\t[AIROHA_PON_DIAG_BIND_RX_GSO] = "bind_rx_gso",
\t\t\t\t[AIROHA_PON_DIAG_BIND_RX_NONLINEAR_REJECT] = "bind_rx_nonlinear_reject",
\t\t\t\t[AIROHA_PON_DIAG_BIND_RX_OTHER] = "bind_rx_other",
''')
diff=''.join(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+str(p),'b/'+str(p))) for p,(old,new) in changes.items())
out.write_text(diff)
print('generated',out)
