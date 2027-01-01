#!/usr/bin/env python3
"""Generate optional, source-only exact-target diagnostics on combined r5.
No hardware or production changes; do not weaken assignment guards."""
import sys,pathlib,re,difflib
P=pathlib.Path
k=P(sys.argv[1]);out=P(sys.argv[2]);assert not out.exists()
root=P('drivers/net/ethernet/airoha');changes={}
def edit(rel,a,b):
 p=root/rel
 old,new=changes.get(p,((k/p).read_text(),(k/p).read_text()))
 assert new.count(a)==1,(rel,a)
 changes[p]=(old,new.replace(a,b,1))
stages=['PREP_SEEN','PREP_BASE','PREP_MAC_PORT','PREP_KEYS','PREP_MASK','PREP_UP_BEARER','PREP_UP_SESSION','PREP_UP_GEM','PREP_UP_CHANNEL','PREP_UP_MAC','PREP_UP_VLAN','PREP_DOWN_PATH','PREP_DOWN_VLAN','PREP_IN_IF','PREP_PATH_CHANGED','PREP_OK','BIND_SEEN','BIND_NO_TEMPLATE','BIND_COMMON','BIND_INGRESS','BIND_CFG','BIND_RX_SHAPE','BIND_RX_TUPLE','BIND_NOT_UNIQUE_NEW','BIND_COMMIT_FAIL','BIND_OK']
enum='enum airoha_pon_diag_stage {\n'+''.join('\tAIROHA_PON_DIAG_'+s+',\n' for s in stages)+'\tAIROHA_PON_DIAG_MAX\n};\n\n'
edit('airoha_eth.h','struct airoha_acnt_pon_fixture {\n',enum+'struct airoha_acnt_pon_fixture {\n')
edit('airoha_eth.h','\tatomic64_t binds[2];\n','\tatomic64_t binds[2];\n\tatomic64_t diag[2][AIROHA_PON_DIAG_MAX];\n')
# Compute exact target only while armed, preserving untouched ordinary path.
needle='static bool airoha_acnt_pon_rx_tuple('
helper='''static u8 airoha_pon_diag_dir(struct airoha_acnt_pon_fixture *f,
                                            const struct airoha_foe_entry *h)
{
	if (!smp_load_acquire(&f->armed) || READ_ONCE(f->invalidated) ||
            FIELD_GET(AIROHA_FOE_IB1_BIND_PACKET_TYPE, h->ib1) !=
                PPE_PKT_TYPE_IPV4_HNAPT ||
            !!(h->ib1 & AIROHA_FOE_IB1_BIND_UDP) !=
                (f->target.proto == IPPROTO_UDP))
		return 0;
	return airoha_acnt_pon_dir(&f->target, &f->path,
                                  &h->ipv4.orig_tuple, &h->ipv4.new_tuple);
}

static void airoha_pon_diag_note(struct airoha_acnt_pon_fixture *f, u8 dir,
                                  enum airoha_pon_diag_stage stage)
{
	if (dir == 1 || dir == 2)
		atomic64_inc(&f->diag[dir - 1][stage]);
}

'''
edit('airoha_ppe.c',needle,helper+needle)
# Source-preserving grouped reasons: diagnostic notes only, return same.
p=root/'airoha_ppe.c';orig,cur=changes[p]
a=cur.index('static void airoha_acnt_pon_prepare(');z=cur.index('\nstatic int airoha_ppe_flow_offload_replace',a);f=cur[a:z]
f=f.replace('u8 dir;','u8 dir, diag_dir = airoha_pon_diag_dir(f, h);\n\n\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_PREP_SEEN);',1)
def annotate(s,b,a):
 n=s.count(b);assert n==1,(a,b,n)
 before,indent=b.rsplit('\n',1)
 indent=indent[:indent.index('return;')]
 return s.replace(b,before+' {\n'+indent+'airoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_'+a+');\n'+indent+'return;\n'+indent[:-1]+'}',1)
# First base condition; retain exact body and gate order.
for anchor,reason in [
 ('(ib2 & AIROHA_FOE_IB2_MULTICAST) || mac->meter)\n\t\treturn;','PREP_BASE'),
 ('(dir == 1 ? FE_PSE_PORT_GDM2 : FE_PSE_PORT_GDM4))\n\t\treturn;','PREP_MAC_PORT'),
 ('flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_CVLAN))\n\t\treturn;','PREP_KEYS'),
 ('(u32)meta.mask->ingress_ifindex != U32_MAX)\n\t\treturn;','PREP_MASK'),
 ('if (!in)\n\t\treturn;','PREP_IN_IF')]:
 f=annotate(f,anchor,reason)
# Up egress conditions originally one disjunction; split at exact boundaries,
# without removing or weakening any condition.
old='''		if (e->egress_dev->port->id != 2 ||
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
			return;'''
groups=[
 ('e->egress_dev->port->id != 2 ||\n\t\t    !test_bit(AIROHA_DEV_F_PON, &e->egress_dev->flags)','PREP_UP_BEARER'),
 ('!(ib1 & AIROHA_FOE_IB1_BIND_PPPOE) ||\n\t\t    FIELD_GET(AIROHA_FOE_IB1_BIND_VLAN_LAYER, ib1) != 1 ||\n\t\t    mac->common.vlan1 != f->path.vlan ||\n\t\t    mac->pppoe_id != f->path.sid','PREP_UP_SESSION'),
 ('mac->common.etype != f->path.gem','PREP_UP_GEM'),
 ('FIELD_GET(AIROHA_FOE_CHANNEL, h->ipv4.data) != f->path.tcont ||\n\t\t    FIELD_GET(AIROHA_FOE_IB2_NBQ, ib2) != f->path.tcont','PREP_UP_CHANNEL'),
 ('mac->common.src_mac_hi != get_unaligned_be32(f->path.local_mac) ||\n\t\t    mac->src_mac_lo != get_unaligned_be16(f->path.local_mac + 4)','PREP_UP_MAC'),
 ('flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_VLAN)','PREP_UP_VLAN')]
new='\n'.join('\t\tif ('+expr+') {\n\t\t\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_'+reason+');\n\t\t\treturn;\n\t\t}' for expr,reason in groups)
assert f.count(old)==1;f=f.replace(old,new)
for anchor,reason in [
 ('!flow_rule_match_key(rule, FLOW_DISSECTOR_KEY_VLAN))\n\t\t\treturn;','PREP_DOWN_PATH'),
 ('vlan.mask->vlan_tpid != htons(U16_MAX))\n\t\t\treturn;','PREP_DOWN_VLAN')]:
 f=annotate(f,anchor,reason)
f=f.replace('dev_put(in);\n\t\treturn;', 'dev_put(in);\n\t\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_PREP_IN_IF);\n\t\treturn;',1)
f=f.replace('WRITE_ONCE(f->invalidated, true);\n\t\treturn;', 'WRITE_ONCE(f->invalidated, true);\n\t\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_PREP_PATH_CHANGED);\n\t\treturn;',1)
f=f.replace('e->acnt_pon_dir = dir;','e->acnt_pon_dir = dir;\n\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_PREP_OK);',1)
cur=cur[:a]+f+cur[z:];changes[p]=(orig,cur)
# Bind: no change to admission; exact scoped failure stage only.
a=cur.index('static bool airoha_acnt_pon_bind(');z=cur.index('\nstatic void airoha_ppe_foe_insert_entry',a);f=cur[a:z]
f=f.replace('unsigned int i;','unsigned int i;\n\tu8 diag_dir = airoha_pon_diag_dir(f, &e->data);\n\n\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_BIND_SEEN);',1)
f=f.replace('!e->acnt_pon_dir || rx_wlan','!e->acnt_pon_dir || rx_wlan',1) # existing gate retained
f=f.replace('!skb->dev || e->data.ipv4.l2.meter)\n\t\treturn false;', '''!skb->dev || e->data.ipv4.l2.meter) {
		airoha_pon_diag_note(f, diag_dir, !e->acnt_pon_dir ?
			AIROHA_PON_DIAG_BIND_NO_TEMPLATE : AIROHA_PON_DIAG_BIND_COMMON);
		return false;
	}''',1)
f=f.replace('if (!airoha_is_valid_gdm_dev(eth, ingress))\n\t\treturn false;', 'if (!airoha_is_valid_gdm_dev(eth, ingress)) {\n\t\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_BIND_INGRESS);\n\t\treturn false;\n\t}',1)
f=f.replace('!airoha_is_lan_gdm_dev(ingress))\n\t\t\treturn false;', '!airoha_is_lan_gdm_dev(ingress)) {\n\t\t\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_BIND_INGRESS);\n\t\t\treturn false;\n\t\t}',1)
f=f.replace('!test_bit(AIROHA_DEV_F_PON, &ingress->flags)) {\n\t\treturn false;', '!test_bit(AIROHA_DEV_F_PON, &ingress->flags)) {\n\t\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_BIND_INGRESS);\n\t\treturn false;',1)
f=f.replace('(QDMA_ACNT_EN | QDMA_ACNT_CPU_RX_EN))\n\t\t\treturn false;', '(QDMA_ACNT_EN | QDMA_ACNT_CPU_RX_EN)) {\n\t\t\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_BIND_CFG);\n\t\t\treturn false;\n\t\t}',1)
old='''	return airoha_acnt_pon_rx_tuple(skb, f, &e->data.ipv4.orig_tuple,
				       e->acnt_pon_dir == 2, pon_rx, gem);'''
new='''	if (!airoha_acnt_pon_rx_tuple(skb, f, &e->data.ipv4.orig_tuple,
				       e->acnt_pon_dir == 2, pon_rx, gem)) {
		airoha_pon_diag_note(f, diag_dir,
			(skb_is_nonlinear(skb) || skb_is_gso(skb)) ?
			AIROHA_PON_DIAG_BIND_RX_SHAPE : AIROHA_PON_DIAG_BIND_RX_TUPLE);
		return false;
	}
	return true;'''
assert f.count(old)==1;f=f.replace(old,new)
cur=cur[:a]+f+cur[z:];changes[p]=(orig,cur)
edit('airoha_ppe.c','\t\tif (unlikely(acnt_matches == 1 &&\n', '''		if (unlikely(smp_load_acquire(&ppe->eth->acnt_pon.armed) &&
			     acnt_matches != 1)) {
			struct airoha_acnt_pon_fixture *f = &ppe->eth->acnt_pon;
			airoha_pon_diag_note(f, airoha_pon_diag_dir(f, &e->data),
					     AIROHA_PON_DIAG_BIND_NOT_UNIQUE_NEW);
		}
		if (unlikely(acnt_matches == 1 &&
''')
edit('airoha_ppe.c','''			if (!airoha_ppe_foe_commit_entry(ppe, &e->data, hash, rx_wlan))
				atomic64_inc(&ppe->eth->acnt_pon.binds[e->acnt_pon_dir - 1]);
			e->data.ipv4.l2.meter = saved;''','''			if (!airoha_ppe_foe_commit_entry(ppe, &e->data, hash, rx_wlan)) {
				atomic64_inc(&ppe->eth->acnt_pon.binds[e->acnt_pon_dir - 1]);
				airoha_pon_diag_note(&ppe->eth->acnt_pon, e->acnt_pon_dir,
						     AIROHA_PON_DIAG_BIND_OK);
			} else {
				airoha_pon_diag_note(&ppe->eth->acnt_pon, e->acnt_pon_dir,
						     AIROHA_PON_DIAG_BIND_COMMIT_FAIL);
			}
			e->data.ipv4.l2.meter = saved;''')
# Names in read-only existing debugfs qdma_g2_raw, no raw identity data.
anchor='\t\tfor (engine = 0; engine < ARRAY_SIZE(ppe->eth->qdma); engine++)\n'
names='''		{
			static const char * const names[AIROHA_PON_DIAG_MAX] = {
'''+''.join('\t\t\t\t[AIROHA_PON_DIAG_'+s+'] = "'+s.lower()+'",\n' for s in stages)+'''			};
			unsigned int stage;
			for (dir = 0; dir < 2; dir++)
				for (stage = 0; stage < AIROHA_PON_DIAG_MAX; stage++)
					seq_printf(m, "PON diagnostic %s %s=%lld\\n",
						   dir ? "down" : "up", names[stage],
						   atomic64_read(&f->diag[dir][stage]));
		}
'''
edit('airoha_ppe_debugfs.c',anchor,names+anchor)
patch=''.join(''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),fromfile='a/'+str(p),tofile='b/'+str(p))) for p,(a,b) in changes.items())
out.write_text(patch)
print('generated',out,len(stages),'target-only diagnostic stages')
