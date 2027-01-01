#!/usr/bin/env python3
"""Generate a default-off DT-gated native L2B observation patch."""
from pathlib import Path
import difflib, sys
root=Path(sys.argv[1])
files={}
rel='drivers/net/ethernet/airoha/'
def edit(file, old,new):
    path=rel+file
    if path not in files:
        before=(root/path).read_text()
        files[path]=[before,before]
    assert files[path][1].count(old)==1,(file,old)
    files[path][1]=files[path][1].replace(old,new)
edit('airoha_eth.h', '''void airoha_ppe_foe_entry_get_stats(struct airoha_ppe *ppe, u32 hash,''',
'''int airoha_ppe_foe_read_l2b(struct airoha_ppe *ppe, u32 hash,
\t\t\t     struct airoha_foe_entry *snapshot,
\t\t\t     u64 *generation, u8 *owner);
void airoha_ppe_foe_entry_get_stats(struct airoha_ppe *ppe, u32 hash,''')
edit('airoha_ppe.c', '''static bool airoha_ppe_foe_compare_entry(struct airoha_flow_table_entry *e,''',
'''/*
 * Lab observer: reuse the existing SRAM read/latch operation while the
 * update lock is held. Never bind/clear/reset a slot, change NPU memory
 * layout or read a consuming stats counter. DRAM hardware can still
 * change a learned entry; a stable IB1 is only an observation guard, not
 * a guarantee of atomicity against hardware. Run on a quiet lab board.
 */
int airoha_ppe_foe_read_l2b(struct airoha_ppe *ppe, u32 hash,
\t\t\t     struct airoha_foe_entry *snapshot,
\t\t\t     u64 *generation, u8 *owner)
{
\tstruct airoha_foe_entry *hwe;
\tu32 ib1, state;
\tint ret = -ENODEV;

\tspin_lock_bh(&ppe_lock);
\tif (!READ_ONCE(ppe->hw_initialized) || !ppe->foe || !ppe->slots ||
\t    hash >= airoha_ppe_get_total_num_entries(ppe))
\t\tgoto out;
\thwe = airoha_ppe_foe_get_entry_locked(ppe, hash);
\tif (!hwe)
\t\tgoto out;

\tib1 = READ_ONCE(hwe->ib1);
\tstate = FIELD_GET(AIROHA_FOE_IB1_BIND_STATE, ib1);
\tret = -ENOENT;
\tif (!state ||
\t    FIELD_GET(AIROHA_FOE_IB1_BIND_PACKET_TYPE, ib1) != PPE_PKT_TYPE_BRIDGE)
\t\tgoto out;

\tdma_rmb();
\tmemcpy(snapshot, hwe, sizeof(*snapshot));
\tdma_rmb();
\tret = -EAGAIN;
\tif (snapshot->ib1 != ib1 || READ_ONCE(hwe->ib1) != ib1)
\t\tgoto out;
\t*generation = ppe->slots[hash].generation;
\t*owner = ppe->slots[hash].owner;
\tret = 0;
out:
\tspin_unlock_bh(&ppe_lock);
\treturn ret;
}

static bool airoha_ppe_foe_compare_entry(struct airoha_flow_table_entry *e,''')
edit('airoha_ppe_debugfs.c', '#include "airoha_regs.h"',
'''#include <linux/of.h>
#include "airoha_regs.h"''')
edit('airoha_ppe_debugfs.c', '''int airoha_ppe_debugfs_init(struct airoha_ppe *ppe)''',
'''static int airoha_ppe_debugfs_l2b_learned_show(struct seq_file *m, void *private)
{
\tstruct airoha_ppe *ppe = m->private;
\tstruct airoha_foe_entry snapshot;
\tu32 num = airoha_ppe_get_total_num_entries(ppe);
\tu32 i, j, failed = 0, unstable = 0, shown = 0;

\tseq_printf(m, "schema: graphite-l2b-learned-v1 soc=%04x words=%zu initialized=%u\\n",
\t\t   ppe->eth->soc->version,
\t\t   sizeof(snapshot) / sizeof(u32),
\t\t   READ_ONCE(ppe->hw_initialized));
\tseq_puts(m, "observational only; layout/key interpretation not hardware matching proof\\n");
\tif (!READ_ONCE(ppe->hw_initialized))
\t\treturn 0;

\tfor (i = 0; i < num; i++) {
\t\tu64 generation;
\t\tu8 owner;
\t\tint err;

\t\terr = airoha_ppe_foe_read_l2b(ppe, i, &snapshot,
\t\t\t\t\t\t &generation, &owner);
\t\tif (err) {
\t\t\tif (err == -EAGAIN)
\t\t\t\tunstable++;
\t\t\telse if (err != -ENOENT)
\t\t\t\tfailed++;
\t\t\tcontinue;
\t\t}
\t\tshown++;
\t\tseq_printf(m, "slot=%05x state=%u type=%u owner=%u generation=%llu",
\t\t\t   i, (u32)FIELD_GET(AIROHA_FOE_IB1_BIND_STATE, snapshot.ib1),
\t\t\t   (u32)FIELD_GET(AIROHA_FOE_IB1_BIND_PACKET_TYPE, snapshot.ib1),
\t\t\t   owner, generation);
\t\tif (airoha_is_7581(ppe->eth)) {
\t\t\t/* Names reflect the existing C layout, not decoded match masks. */
\t\t\tseq_printf(m, " layout=an7581-candidate ingress_vlan_raw=%04x key_raw=%08x"
\t\t\t\t      " smac_raw=%08x%04x dmac_raw=%08x%04x",
\t\t\t\t   snapshot.l2b.ingress_vlan, snapshot.l2b.key,
\t\t\t\t   snapshot.l2b.src_mac_hi, snapshot.l2b.src_mac_lo,
\t\t\t\t   snapshot.l2b.dest_mac_hi, snapshot.l2b.dest_mac_lo);
\t\t} else {
\t\t\tseq_puts(m, " layout=unqualified");
\t\t}
\t\tseq_puts(m, " raw_words=");
\t\tfor (j = 0; j < sizeof(snapshot) / sizeof(u32); j++)
\t\t\tseq_printf(m, "%s%08x", j ? "," : "",
\t\t\t\t   ((const u32 *)snapshot.data)[j]);
\t\tseq_putc(m, '\\n');
\t}
\tseq_printf(m, "observed=%u unstable=%u read_failures=%u\\n",
\t\t   shown, unstable, failed);
\treturn 0;
}
DEFINE_SHOW_ATTRIBUTE(airoha_ppe_debugfs_l2b_learned);

int airoha_ppe_debugfs_init(struct airoha_ppe *ppe)''')
edit('airoha_ppe_debugfs.c', '''\tdebugfs_create_file("bind", 0444, ppe->debugfs_dir, ppe,
\t\t\t    &airoha_ppe_debugfs_foe_bind_fops);''',
'''\tdebugfs_create_file("bind", 0444, ppe->debugfs_dir, ppe,
\t\t\t    &airoha_ppe_debugfs_foe_bind_fops);
\t/* The experimental raw key observer is absent without exact DT opt-in. */
\tif ((airoha_is_7581(ppe->eth) || airoha_is_7583(ppe->eth)) &&
\t    of_property_read_bool(ppe->eth->dev->of_node, "graphite,lab-l2b-observe"))
\t\tdebugfs_create_file("l2b_learned", 0400, ppe->debugfs_dir, ppe,
\t\t\t\t    &airoha_ppe_debugfs_l2b_learned_fops);''')
print('Subject: [PATCH] net: airoha: default-off L2B learned key observation\n\n'
      'No forwarding changes; reuse existing locked SRAM snapshot/read path.\n'
      'Only create raw debugfs file on explicit experimental DT opt-in.\n\n---')
for name,(before,after) in files.items():
    print(''.join(difflib.unified_diff(before.splitlines(keepends=True),
          after.splitlines(keepends=True),'a/'+name,'b/'+name)),end='')
