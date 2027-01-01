#!/usr/bin/env python3
"""Generate second-layer patch on native+qdma-g2-observe.patch."""
from pathlib import Path
import difflib,sys
base=Path(sys.argv[1])/'drivers/net/ethernet/airoha'
files={}
def edit(name,old,new):
    orig=files.get(name,(base/name).read_text())
    assert orig.count(old)==1,(name,old)
    files[name]=orig.replace(old,new)
edit('airoha_eth.h','\tbool acnt_fault;','''\tbool acnt_fault;
	/* Lab enable is owned only for an originally zero CFG register. */
	bool acnt_lab_owned;
	bool acnt_lab_requested;''')
edit('airoha_eth.c','static int airoha_qdma_g2_check_locked', '''static void airoha_qdma_g2_lab_stop_locked(struct airoha_qdma *qdma)
{
	lockdep_assert_held(&qdma->acnt_lock);
	if (!qdma->acnt_lab_owned)
		return;
	airoha_qdma_clear(qdma, REG_QDMA_ACNT_CFG, QDMA_ACNT_EN);
	if (airoha_qdma_rr(qdma, REG_QDMA_ACNT_CFG) & QDMA_ACNT_EN) {
		qdma->acnt_fault = true;
		return; /* retry on teardown */
	}
	qdma->acnt_lab_owned = false;
}

static int airoha_qdma_g2_check_locked''')
edit('airoha_eth.c','\tif (qdma->acnt_fault)\n\t\treturn -EIO;', '''\tif (qdma->acnt_fault)
		return -EIO;
	if (qdma->acnt_lab_requested && !qdma->acnt_lab_owned)
		return -EBUSY;''')
edit('airoha_eth.c','\t\tqdma->acnt_fault = true;\n\t\treturn err;', '''\t\tqdma->acnt_fault = true;
		airoha_qdma_g2_lab_stop_locked(qdma);
		return err;''')
edit('airoha_eth.c','static int airoha_qdma_init(struct platform_device', '''/*
 * Activation-only qualification, independent of FOE sentinel changes.
 * Both engines must be unclaimed and exactly disabled. Do not touch
 * data registers, CPU_RX or DROP policy, or any forwarding field.
 */
static bool airoha_qdma_g2_lab_enable(struct airoha_qdma *qdma)
{
	bool ok = false;

	if (!qdma->acnt_observe)
		return false;
	mutex_lock(&qdma->acnt_lock);
	if (airoha_qdma_rr(qdma, REG_QDMA_ACNT_CFG))
		goto out;
	qdma->acnt_lab_owned = true;
	airoha_qdma_wr(qdma, REG_QDMA_ACNT_CFG, QDMA_ACNT_EN);
	if (airoha_qdma_rr(qdma, REG_QDMA_ACNT_CFG) == QDMA_ACNT_EN) {
		ok = true;
	} else {
		/* We owned only EN, never erase other observed bits. */
		airoha_qdma_g2_lab_stop_locked(qdma);
		qdma->acnt_fault = true;
	}
out:
	mutex_unlock(&qdma->acnt_lock);
	return ok;
}

static void airoha_qdma_g2_lab_disable(struct airoha_qdma *qdma)
{
	if (!qdma->acnt_lab_owned)
		return;
	mutex_lock(&qdma->acnt_lock);
	/* Preserve any other bits if an unexpected owner has appeared. */
	airoha_qdma_g2_lab_stop_locked(qdma);
	mutex_unlock(&qdma->acnt_lock);
}

static void airoha_qdma_g2_lab_start(struct airoha_eth *eth)
{
	unsigned int i;

	if (!of_property_read_bool(eth->dev->of_node,
				   "graphite,lab-qdma-g2-activate"))
		return;
	/* Only the observe patch's exact standard-MD gate authorizes MMIO. */
	for (i = 0; i < ARRAY_SIZE(eth->qdma); i++)
		eth->qdma[i].acnt_lab_requested = true;
	if (IS_ENABLED(CONFIG_NET_AIROHA_FLOW_STATS))
		return;
	for (i = 0; i < ARRAY_SIZE(eth->qdma); i++) {
		struct airoha_qdma *qdma = &eth->qdma[i];

		if (!qdma->acnt_observe ||
		    airoha_qdma_rr(qdma, REG_QDMA_ACNT_CFG))
			return;
	}

	for (i = 0; i < ARRAY_SIZE(eth->qdma); i++)
		if (!airoha_qdma_g2_lab_enable(&eth->qdma[i]))
			goto rollback;
	dev_info(eth->dev, "QDMA G2 lab enabled (raw counters, no assignment)\\n");
	return;

rollback:
	for (i = 0; i < ARRAY_SIZE(eth->qdma); i++)
		airoha_qdma_g2_lab_disable(&eth->qdma[i]);
	dev_warn(eth->dev, "QDMA G2 lab declined/rolled back\\n");
}

static int airoha_qdma_init(struct platform_device''')
edit('airoha_eth.c','\tint i;\n\n\tif (test_bit(DEV_STATE_INITIALIZED, &eth->state)) {','''\tint i;

	airoha_qdma_g2_lab_disable(qdma);
	if (test_bit(DEV_STATE_INITIALIZED, &eth->state)) {''')
edit('airoha_eth.c','\terr = airoha_ppe_init(eth);','''\tairoha_qdma_g2_lab_start(eth);
	err = airoha_ppe_init(eth);''')
edit('airoha_ppe_debugfs.c','\t\tseq_printf(m, "qdma%u status=%d\\n", engine, err);','''\t\tseq_printf(m, "qdma%u status=%d lab_owned=%u\\n",
			   engine, err, READ_ONCE(qdma->acnt_lab_owned));''')
print('From: PonWrt Graphite\nSubject: [PATCH] net: airoha: lab-only ACNT activation qualification (no assignment)\n\nRequires qdma-g2-observe.patch. No production DT change.\n')
for name, modified in files.items():
    path='drivers/net/ethernet/airoha/'+name
    print(''.join(difflib.unified_diff((base/name).read_text().splitlines(True),modified.splitlines(True),fromfile='a/'+path,tofile='b/'+path)),end='')
