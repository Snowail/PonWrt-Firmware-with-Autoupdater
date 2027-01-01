#!/usr/bin/env python3
"""Standalone r7 exact two-owner shared-G2 experiment; no automatic assignment."""
from pathlib import Path as P
import sys,difflib
k=P(sys.argv[1]);out=P(sys.argv[2]);assert not out.exists()
rel=P('drivers/net/ethernet/airoha'); changes={}
def edit(file,a,b):
 p=rel/file
 old,new=changes.get(p,((k/p).read_text(),(k/p).read_text()))
 assert new.count(a)==1,(file,a)
 changes[p]=(old,new.replace(a,b,1))
edit('airoha_eth.h','\tu8 acnt_pon_dir;','\tu8 acnt_pon_dir, acnt_pon_owner;')
edit('airoha_eth.h','#define AIROHA_ACNT_PON_UP 125U','#define AIROHA_ACNT_PON_SECOND 124U\n#define AIROHA_ACNT_PON_UP 125U')
edit('airoha_eth.h','\tbool allow, armed, invalidated;','\tbool allow, armed, invalidated, two_owner;')
edit('airoha_eth.h','\tstruct airoha_acnt_pon_fixture acnt_pon;','\tstruct airoha_acnt_pon_fixture acnt_pon, acnt_pon_second;')
edit('airoha_eth.h','''int airoha_ppe_g2_pon_arm(struct airoha_eth *eth,
\t\t\t  const struct airoha_acnt_pon_target *target);''','''int airoha_ppe_g2_pon_arm(struct airoha_eth *eth,
\t\t\t  const struct airoha_acnt_pon_target *target,
\t\t\t  const struct airoha_acnt_pon_target *second);''')
edit('airoha_eth.c','''\t\t\t\t      "graphite,lab-qdma-g2-pon-arm");
\terr = airoha_ppe_init(eth);''','''\t\t\t\t      "graphite,lab-qdma-g2-pon-arm");
\teth->acnt_pon.two_owner = eth->acnt_pon.allow &&
\t\tof_property_read_bool(eth->dev->of_node,
\t\t\t\t      "graphite,lab-qdma-g2-pon-two-owner");
\terr = airoha_ppe_init(eth);''')
edit('airoha_ppe.c','''int airoha_ppe_g2_pon_arm(struct airoha_eth *eth,
\t\t\t  const struct airoha_acnt_pon_target *target)
{
\tstruct airoha_acnt_pon_fixture *f = &eth->acnt_pon;''','''static bool airoha_acnt_pon_distinct(const struct airoha_acnt_pon_target *a,
\t\t\t\t     const struct airoha_acnt_pon_target *b)
{
\treturn airoha_acnt_pon_target_valid(a) &&
\t       airoha_acnt_pon_target_valid(b) &&
\t       !ether_addr_equal(a->host_mac, b->host_mac) &&
\t       a->host_ip != b->host_ip && a->nat_port != b->nat_port &&
\t       a->host_ip != b->remote_ip && b->host_ip != a->remote_ip &&
\t       !strcmp(a->ppp_name, b->ppp_name);
}

int airoha_ppe_g2_pon_arm(struct airoha_eth *eth,
\t\t\t  const struct airoha_acnt_pon_target *target,
\t\t\t  const struct airoha_acnt_pon_target *second)
{
\tstruct airoha_acnt_pon_fixture *f = &eth->acnt_pon;
\tstruct airoha_acnt_pon_fixture *f2 = &eth->acnt_pon_second;''')
edit('airoha_ppe.c','''\tif (!f->allow || !airoha_acnt_pon_target_valid(target))
\t\treturn -EINVAL;''','''\tif (!f->allow || !airoha_acnt_pon_target_valid(target) ||
\t    (!!second != f->two_owner) ||
\t    (second && !airoha_acnt_pon_distinct(target, second)))
\t\treturn -EINVAL;''')
edit('airoha_ppe.c','''\tfor (q = 0; q < ARRAY_SIZE(eth->qdma); q++) {
\t\tstruct airoha_qdma *qdma = &eth->qdma[q];''','''\tif (second && (path.wan_ip == second->host_ip ||
\t\t       path.wan_ip == second->remote_ip ||
\t\t       ether_addr_equal(path.peer_mac, second->host_mac) ||
\t\t       ether_addr_equal(path.local_mac, second->host_mac))) {
\t\terr = -EOPNOTSUPP;
\t\tgoto out;
\t}
\tfor (q = 0; q < ARRAY_SIZE(eth->qdma); q++) {
\t\tstruct airoha_qdma *qdma = &eth->qdma[q];''')
a='''\t\tfor (dir = 0; dir < 2; dir++) {
\t\t\tunsigned int slot = AIROHA_ACNT_PON_UP + dir;'''
b='''\t\tfor (dir = 0; dir < (second ? 3 : 2); dir++) {
\t\t\tstruct airoha_acnt_pon_fixture *owner = dir == 2 ? f2 : f;
\t\t\tunsigned int slot = dir == 2 ? AIROHA_ACNT_PON_SECOND :
\t\t\t\t\t    AIROHA_ACNT_PON_UP + dir;
\t\t\tunsigned int idx = dir == 2 ? 0 : dir;'''
edit('airoha_ppe.c',a,b)
edit('airoha_ppe.c','''\t\t\tf->baseline_bytes[q][dir] = bytes;
\t\t\tf->baseline_packets[q][dir] = packets;''','''\t\t\towner->baseline_bytes[q][idx] = bytes;
\t\t\towner->baseline_packets[q][idx] = packets;''')
edit('airoha_ppe.c','''\t\t\tif (bytes != f->baseline_bytes[q][dir] ||
\t\t\t    packets != f->baseline_packets[q][dir])''','''\t\t\tif (bytes != owner->baseline_bytes[q][idx] ||
\t\t\t    packets != owner->baseline_packets[q][idx])''')
edit('airoha_ppe.c','''\tf->target = *target;
\tf->path = path;
\tatomic64_set(&f->binds[0], 0);''','''\t/* Both share the verified same PPP interface; publish secondary
\t * before the primary global gate, only after all six baselines.
\t */
\tif (second) {
\t\tf2->target = *second;
\t\tf2->path = path;
\t\tatomic64_set(&f2->binds[0], 0);
\t\tatomic64_set(&f2->binds[1], 0);
\t\tsmp_store_release(&f2->armed, true);
\t}
\tf->target = *target;
\tf->path = path;
\tatomic64_set(&f->binds[0], 0);''')
# Need explicit exact selector after diag direction function; global gate first.
needle='''static void airoha_pon_diag_note(struct airoha_acnt_pon_fixture *f, u8 dir,'''
helper='''static struct airoha_acnt_pon_fixture *
airoha_acnt_pon_select(struct airoha_eth *eth, const struct airoha_foe_entry *h)
{
\tstruct airoha_acnt_pon_fixture *f = &eth->acnt_pon;
\tstruct airoha_acnt_pon_fixture *f2 = &eth->acnt_pon_second;
\tbool primary, secondary;

\tif (!smp_load_acquire(&f->armed) || READ_ONCE(f->invalidated))
\t\treturn NULL;
\tprimary = !!airoha_pon_diag_dir(f, h);
\tsecondary = f->two_owner && !!airoha_pon_diag_dir(f2, h);
\tif (primary == secondary)
\t\treturn NULL;
\treturn primary ? f : f2;
}

'''
edit('airoha_ppe.c',needle,helper+needle)
edit('airoha_ppe.c','''\tstruct airoha_acnt_pon_fixture *f = &eth->acnt_pon;
\tstruct airoha_gdm_dev *ingress;
\tunsigned int i;
\tu8 diag_dir = airoha_pon_diag_dir(f, &e->data);''','''\tstruct airoha_acnt_pon_fixture *f = airoha_acnt_pon_select(eth, &e->data);
\tstruct airoha_gdm_dev *ingress;
\tunsigned int i;
\tu8 diag_dir;''')
edit('airoha_ppe.c','''\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_BIND_SEEN);

\tif (!smp_load_acquire(&f->armed) || READ_ONCE(f->invalidated) ||''','''\tif (!f)
\t\treturn false;
\tdiag_dir = airoha_pon_diag_dir(f, &e->data);
\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_BIND_SEEN);

\tif (!smp_load_acquire(&f->armed) || READ_ONCE(eth->acnt_pon.invalidated) ||
\t    e->acnt_pon_owner != (f == &eth->acnt_pon_second) ||
\t    e->acnt_pon_dir != diag_dir ||''')
edit('airoha_ppe.c','''\t\t\tstruct airoha_acnt_pon_fixture *f = &ppe->eth->acnt_pon;
\t\t\tairoha_pon_diag_note(f, airoha_pon_diag_dir(f, &e->data),
\t\t\t\t\t     AIROHA_PON_DIAG_BIND_NOT_UNIQUE_NEW);''','''\t\t\tstruct airoha_acnt_pon_fixture *f =
\t\t\t\tairoha_acnt_pon_select(ppe->eth, &e->data);
\t\t\tif (f)
\t\t\t\tairoha_pon_diag_note(f, airoha_pon_diag_dir(f, &e->data),
\t\t\t\t\t\t\t     AIROHA_PON_DIAG_BIND_NOT_UNIQUE_NEW);''')
edit('airoha_ppe.c','''\t\t\tu32 saved = e->data.ipv4.l2.meter;
\t\t\tu32 slot = AIROHA_ACNT_PON_UP + e->acnt_pon_dir - 1;''','''\t\t\tstruct airoha_acnt_pon_fixture *f = e->acnt_pon_owner ?
\t\t\t\t&ppe->eth->acnt_pon_second : &ppe->eth->acnt_pon;
\t\t\tu32 saved = e->data.ipv4.l2.meter;
\t\t\tu32 slot = e->acnt_pon_owner ? AIROHA_ACNT_PON_SECOND :
\t\t\t\t   ppe->eth->acnt_pon.two_owner ? AIROHA_ACNT_PON_UP :
\t\t\t\t   AIROHA_ACNT_PON_UP + e->acnt_pon_dir - 1;''')
edit('airoha_ppe.c','''\t\t\t\tatomic64_inc(&ppe->eth->acnt_pon.binds[e->acnt_pon_dir - 1]);
\t\t\t\tairoha_pon_diag_note(&ppe->eth->acnt_pon, e->acnt_pon_dir,''','''\t\t\t\tatomic64_inc(&f->binds[e->acnt_pon_dir - 1]);
\t\t\t\tairoha_pon_diag_note(f, e->acnt_pon_dir,''')
edit('airoha_ppe.c','''\t\t\t\tairoha_pon_diag_note(&ppe->eth->acnt_pon, e->acnt_pon_dir,
\t\t\t\t\t\t     AIROHA_PON_DIAG_BIND_COMMIT_FAIL);''','''\t\t\t\tairoha_pon_diag_note(f, e->acnt_pon_dir,
\t\t\t\t\t\t\t     AIROHA_PON_DIAG_BIND_COMMIT_FAIL);''')
edit('airoha_ppe.c','''\tstruct airoha_acnt_pon_fixture *f = &eth->acnt_pon;
\tstruct airoha_acnt_pon_path check;
\tstruct airoha_foe_entry *h = &e->data;''','''\tstruct airoha_foe_entry *h = &e->data;
\tstruct airoha_acnt_pon_fixture *f = airoha_acnt_pon_select(eth, h);
\tstruct airoha_acnt_pon_path check;''')
edit('airoha_ppe.c','''\tu8 dir, diag_dir = airoha_pon_diag_dir(f, h);

\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_PREP_SEEN);''','''\tu8 dir, diag_dir;

\tif (!f)
\t\treturn;
\tdiag_dir = airoha_pon_diag_dir(f, h);
\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_PREP_SEEN);''')
edit('airoha_ppe.c','''\t\tWRITE_ONCE(f->invalidated, true);
\t\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_PREP_PATH_CHANGED);''','''\t\tWRITE_ONCE(eth->acnt_pon.invalidated, true);
\t\tairoha_pon_diag_note(f, diag_dir, AIROHA_PON_DIAG_PREP_PATH_CHANGED);''')
edit('airoha_ppe.c','''\te->acnt_pon_dir = dir;
\tairoha_pon_diag_note''','''\te->acnt_pon_dir = dir;
\te->acnt_pon_owner = f == &eth->acnt_pon_second;
\tairoha_pon_diag_note''')
# debugfs: retain primary format and add secondary owner separately, same stage names.
edit('airoha_ppe_debugfs.c','''\t\t\t   AIROHA_ACNT_PON_DOWN);
\t\tseq_printf(m, "PON path''','''\t\t\t   f->two_owner ? AIROHA_ACNT_PON_UP : AIROHA_ACNT_PON_DOWN);
\t\tif (f->two_owner) {
\t\t\tstruct airoha_acnt_pon_fixture *second = &ppe->eth->acnt_pon_second;
\t\t\tseq_printf(m, "PON owner 1 expired=%u binds=%lld/%lld up=%u down=%u control=%u\\n",
\t\t\t\t   READ_ONCE(f->invalidated), atomic64_read(&second->binds[0]),
\t\t\t\t   atomic64_read(&second->binds[1]), AIROHA_ACNT_PON_SECOND,
\t\t\t\t   AIROHA_ACNT_PON_SECOND, AIROHA_ACNT_PON_DOWN);
\t\t}
\t\tseq_printf(m, "PON path''')
edit('airoha_ppe_debugfs.c','''\t\t\t\t\t\t   atomic64_read(&f->diag[dir][stage]));
\t\t}''','''\t\t\t\t\t\t   atomic64_read(&f->diag[dir][stage]));
\t\t\tif (f->two_owner) {
\t\t\t\tstruct airoha_acnt_pon_fixture *second = &ppe->eth->acnt_pon_second;
\t\t\t\tfor (dir = 0; dir < 2; dir++)
\t\t\t\t\tfor (stage = 0; stage < AIROHA_PON_DIAG_MAX; stage++)
\t\t\t\t\t\tseq_printf(m, "PON owner 1 diagnostic %s %s=%lld\\n",
\t\t\t\t\t\t\t   dir ? "down" : "up", names[stage],
\t\t\t\t\t\t\t   atomic64_read(&second->diag[dir][stage]));
\t\t\t}
\t\t}''')
edit('airoha_ppe_debugfs.c','''\t\t\t\t\t   f->baseline_packets[engine][dir]);
\t} else {''','''\t\t\t\t\t   f->baseline_packets[engine][dir]);
\t\tif (f->two_owner)
\t\t\tfor (engine = 0; engine < ARRAY_SIZE(ppe->eth->qdma); engine++)
\t\t\t\tseq_printf(m, "baseline qdma%u slot=%u bytes=%llu packets=%llu\\n",
\t\t\t\t\t   engine, AIROHA_ACNT_PON_SECOND,
\t\t\t\t\t   ppe->eth->acnt_pon_second.baseline_bytes[engine][0],
\t\t\t\t\t   ppe->eth->acnt_pon_second.baseline_packets[engine][0]);
\t} else {''')
# Parser: extract existing exact target parser as function, keep previous one-write checks.
p=rel/'airoha_ppe_debugfs.c';old,cur=changes[p]
a=cur.index('static ssize_t airoha_acnt_pon_arm_write(');z=cur.index('\nstatic const struct file_operations airoha_acnt_pon_arm_fops',a)
body=cur[a:z]
parse=body[body.index('\tif (n != ARRAY_SIZE(tok)'):body.index('\terr = airoha_ppe_g2_pon_arm')]
parse=parse.replace('n != ARRAY_SIZE(tok) || ','').replace('t.','t->')
parse=parse.replace('if (strlen(tok[0])','if (strlen(tok[0])') # preserve exact syntax
token_parser='''static int airoha_acnt_pon_parse_target(char **tok,
\t\t\t\t\tstruct airoha_acnt_pon_target *t)
{
\tconst char *end;
\t__be32 addr;

'''+parse+'''\treturn 0;
}

'''
write=body[:body.index('\tif (n != ARRAY_SIZE(tok)')].replace('struct airoha_acnt_pon_target t = {};','struct airoha_acnt_pon_target t = {}, second = {};').replace('\tconst char *end;\n','').replace('char buf[256], *cursor, *tok[8], *v;','char buf[512], *cursor, *tok[16], *v;').replace('\t__be32 addr;\n','')
write+='''\tif (n != (ppe->eth->acnt_pon.two_owner ? 16 : 8))
\t\treturn -EINVAL;
\terr = airoha_acnt_pon_parse_target(tok, &t);
\tif (err)
\t\treturn err;
\tif (n == 16) {
\t\terr = airoha_acnt_pon_parse_target(tok + 8, &second);
\t\tif (err)
\t\t\treturn err;
\t}
\terr = airoha_ppe_g2_pon_arm(ppe->eth, &t, n == 16 ? &second : NULL);
\tif (err)
\t\treturn err;
\t*pos += count;
\treturn count;
}
'''
changes[p]=(old,cur[:a]+token_parser+write+cur[z:])
diff=''.join(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+str(p),'b/'+str(p))) for p,(old,new) in changes.items())
out.write_text(diff)
