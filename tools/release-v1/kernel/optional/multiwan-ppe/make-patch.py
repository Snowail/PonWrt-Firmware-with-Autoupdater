#!/usr/bin/env python3
"""Generate isolated Multi-WAN fence against prepared 6.18.67 source; do not modify it."""
from pathlib import Path
import argparse,difflib
p=argparse.ArgumentParser();p.add_argument("kernel",type=Path);a=p.parse_args()
changes={}
def replace(path,needle,new):
    path=Path(path)
    orig,cur=changes.get(path,((a.kernel/path).read_text(),(a.kernel/path).read_text()))
    if cur.count(needle)!=1:raise SystemExit(f"unexpected context {path}: {needle[:60]!r}")
    changes[path]=(orig,cur.replace(needle,new,1))
h="include/net/netfilter/nf_flow_table.h"
replace(h,"void nf_flow_table_free(struct nf_flowtable *flow_table);","void nf_flow_table_free(struct nf_flowtable *flow_table);\nvoid nf_flow_table_graphite_drain(struct nf_flowtable *flow_table);")
replace(h,"\tvoid\t\t\t\t(*free)(struct nf_flowtable *ft);","\tvoid\t\t\t\t(*free)(struct nf_flowtable *ft);\n\tvoid\t\t\t\t(*graphite_drain)(struct nf_flowtable *ft);")
f="net/netfilter/nf_flow_table_inet.c"
replace(f,"\t.action\t\t= nf_flow_rule_route_inet,\n\t.free\t\t= nf_flow_table_free,","\t.action\t\t= nf_flow_rule_route_inet,\n\t.free\t\t= nf_flow_table_free,\n\t.graphite_drain\t= nf_flow_table_graphite_drain,")
f="net/netfilter/nf_flow_table_core.c"
replace(f,"void nf_flow_table_free(struct nf_flowtable *flow_table)\n{","""/* Experimental scoped table: called only after ingress hooks and the
 * admitting rule have been retired and a network grace period elapsed.
 * Driver callbacks remain bound until this drain is complete.
 */
void nf_flow_table_graphite_drain(struct nf_flowtable *flow_table)
{
	cancel_delayed_work_sync(&flow_table->gc_work);
	nf_flow_table_offload_flush(flow_table);
	nf_flow_table_iterate(flow_table, nf_flow_table_do_cleanup, NULL);
	nf_flow_table_gc_run(flow_table);
	nf_flow_table_offload_flush_cleanup(flow_table);
}
EXPORT_SYMBOL_GPL(nf_flow_table_graphite_drain);

void nf_flow_table_free(struct nf_flowtable *flow_table)
{""")
f="net/netfilter/nf_tables_api.c"
replace(f,"static LIST_HEAD(nf_tables_expressions);","""/* Present only with the separately selected Graphite experiment patch. */
static bool graphite_mwan_sync = IS_ENABLED(CONFIG_NF_FLOW_TABLE);
module_param_named(graphite_mwan_sync, graphite_mwan_sync, bool, 0444);

static LIST_HEAD(nf_tables_expressions);""")
replace(f,"static int nft_register_flowtable_ops(struct net *net,","""/* Normal fw4 tables keep the original lifecycle.  The reserved experimental
 * table must stop admissions, drain while the driver callbacks are still
 * installed, and only then unbind those callbacks.
 */
static bool nft_graphite_mwan_scope(struct net *net,
                                     struct nft_table *table,
                                     struct nft_flowtable *flowtable)
{
	return net_eq(net, &init_net) && table->family == NFPROTO_INET &&
	       !strcmp(table->name, "ponwrt_mwan_ppe") &&
	       !strcmp(flowtable->name, "ft");
}

static bool nft_graphite_mwan_unregister(struct net *net,
					struct nft_table *table,
					struct nft_flowtable *flowtable)
{
#if IS_ENABLED(CONFIG_NF_FLOW_TABLE)
	struct nft_hook *hook;
	struct nf_hook_ops *ops;

	if (!nft_graphite_mwan_scope(net, table, flowtable) ||
	    !nf_flowtable_hw_offload(&flowtable->data))
		return false;

	list_for_each_entry(hook, &flowtable->hook_list, list)
		list_for_each_entry(ops, &hook->ops_list, list)
			nf_unregister_net_hook(net, ops);

	/* New rule generation is already visible; old packets may still hold
	 * the retiring flow-add expression.  Wait before stopping work.
	 */
	synchronize_net();
	flowtable->data.type->graphite_drain(&flowtable->data);

	list_for_each_entry(hook, &flowtable->hook_list, list)
		list_for_each_entry(ops, &hook->ops_list, list)
			flowtable->data.type->setup(&flowtable->data, ops->dev,
						    FLOW_BLOCK_UNBIND);
	return true;
#else
	return false;
#endif
}

static int nft_register_flowtable_ops(struct net *net,""")
# Refuse a reserved table without a pinned provider callback before type init.
replace(f,"\twrite_pnet(&flowtable->data.net, net);", """	if (nft_graphite_mwan_scope(net, table, flowtable) &&
	    (!graphite_mwan_sync || !type->graphite_drain)) {
		err = -EOPNOTSUPP;
		goto err3;
	}

	write_pnet(&flowtable->data.net, net);""")
path=Path(f);orig,cur=changes[path]
start=cur.index("static int nf_tables_commit(struct net *net, struct sk_buff *skb)\n{")
end=cur.index("static void nf_tables_module_autoload(struct net *net)",start)
needle="""				nft_unregister_flowtable_net_hooks(net,
						nft_trans_flowtable(trans),
						&nft_trans_flowtable(trans)->hook_list);"""
new="""				if (!nft_graphite_mwan_unregister(net, table,
							 nft_trans_flowtable(trans)))
					nft_unregister_flowtable_net_hooks(net,
						nft_trans_flowtable(trans),
						&nft_trans_flowtable(trans)->hook_list);"""
assert cur[start:end].count(needle)==1
changes[path]=(orig,cur[:start]+cur[start:end].replace(needle,new)+cur[end:])

h="drivers/net/ethernet/airoha/airoha_eth.h"
replace(h,"int airoha_ppe_debugfs_init(struct airoha_ppe *ppe);","int airoha_ppe_graphite_mwan_idle(struct airoha_ppe *ppe);\nint airoha_ppe_debugfs_init(struct airoha_ppe *ppe);")
f="drivers/net/ethernet/airoha/airoha_ppe.c"
replace(f,"static bool airoha_ppe_foe_compare_entry(struct airoha_flow_table_entry *e,","""/* Qualification only. Never treat a skipped SRAM read as proof of an
 * empty table.  The caller has already stopped every competing flowtable;
 * no active slot or pending NF template is allowed for this first fixture.
 * Per-entry lock bounds the interrupt/other-flow impact of the scan.
 */
int airoha_ppe_graphite_mwan_idle(struct airoha_ppe *ppe)
{
	struct airoha_eth *eth = ppe->eth;
	u32 i, n;
	int ret = 0;

	if (!airoha_is_7581(eth) ||
	    !of_machine_is_compatible("nokia,xg-040g-md-ubi") ||
	    rcu_access_pointer(eth->npu))
		return -EOPNOTSUPP;

	if (atomic_read(&eth->flow_table.nelems))
		return -EBUSY;

	if (!READ_ONCE(ppe->hw_initialized))
		return 0;

	n = airoha_ppe_get_total_num_entries(ppe);
	for (i = 0; i < n; i++) {
		struct airoha_foe_entry *entry;
		u32 state;

		spin_lock_bh(&ppe_lock);
		entry = airoha_ppe_foe_get_entry_locked(ppe, i);
		if (!entry) {
			ret = -EIO;
		} else {
			state = FIELD_GET(AIROHA_FOE_IB1_BIND_STATE, entry->ib1);
			if (state == AIROHA_FOE_STATE_BIND ||
			    state == AIROHA_FOE_STATE_FIN)
				ret = -EBUSY;
		}
		spin_unlock_bh(&ppe_lock);
		if (ret)
			return ret;
		cond_resched();
	}
	if (rcu_access_pointer(eth->npu) ||
	    atomic_read(&eth->flow_table.nelems))
		return -EBUSY;
	return 0;
}

static bool airoha_ppe_foe_compare_entry(struct airoha_flow_table_entry *e,""")
f="drivers/net/ethernet/airoha/airoha_ppe_debugfs.c"
replace(f,"static int airoha_ppe_debugfs_config_show(struct seq_file *m, void *private)\n{","""static int airoha_ppe_debugfs_mwan_idle_show(struct seq_file *m, void *private)
{
	int status = airoha_ppe_graphite_mwan_idle(m->private);

	seq_printf(m, "graphite-mwan-idle-v1 %d\\n", status);
	return 0;
}
DEFINE_SHOW_ATTRIBUTE(airoha_ppe_debugfs_mwan_idle);

static int airoha_ppe_debugfs_config_show(struct seq_file *m, void *private)
{""")
replace(f,"ppe->debugfs_dir = debugfs_create_dir(\"ppe\", NULL);","ppe->debugfs_dir = debugfs_create_dir(\"ppe\", NULL);\n\tdebugfs_create_file(\"mwan_idle\", 0400, ppe->debugfs_dir, ppe,\n\t\t\t    &airoha_ppe_debugfs_mwan_idle_fops);")
for path,(a,b) in changes.items():
 print("".join(difflib.unified_diff(a.splitlines(keepends=True),b.splitlines(keepends=True),fromfile="a/"+str(path),tofile="b/"+str(path))),end="")
