#!/usr/bin/env python3
"""Generate exact native driver patch against prepared 6.18.67 sources."""
from pathlib import Path
import difflib
import sys
base=Path(sys.argv[1])/'drivers/net/ethernet/airoha'
files={}
def edit(name, old, new):
    orig=files.get(name,(base/name).read_text())
    assert orig.count(old)==1, (name,old)
    files[name]=orig.replace(old,new)
edit('airoha_regs.h','#define REG_LMGR_INIT_CFG', '''/* Experimental QDMA group counter window, from crysister/airoha-758x-packages
 * 703dbb3e5db1424d5c8fa4bf25d6745cc8e9d143; GPL-2.0-only.
 */
#define REG_QDMA_ACNT_CFG             0x0800
#define QDMA_ACNT_EN                 BIT(31)
#define REG_QDMA_ACNT_PARAM           0x0804
#define QDMA_ACNT_DONE               BIT(30)
#define QDMA_ACNT_GRP_MASK           GENMASK(18, 17)
#define QDMA_ACNT_PKT_SEL            BIT(16)
#define QDMA_ACNT_IDX_MASK           GENMASK(15, 0)
#define REG_QDMA_ACNT_DATA_LO         0x0808
#define REG_QDMA_ACNT_DATA_HI         0x080c

#define REG_LMGR_INIT_CFG''')
edit('airoha_eth.h','\tDECLARE_BITMAP(qos_channel_map, AIROHA_NUM_QOS_CHANNELS);','''\tDECLARE_BITMAP(qos_channel_map, AIROHA_NUM_QOS_CHANNELS);
	/* Debug-only indirect window; never accessed from the datapath. */
	struct mutex acnt_lock;
	bool acnt_observe;
	bool acnt_fault;''')
edit('airoha_eth.h','bool airoha_ppe_is_enabled', '''#define AIROHA_QDMA_G2_SLOTS 127
#define AIROHA_QDMA_G2_HOSTS 63
int airoha_qdma_g2_status(struct airoha_qdma *qdma);
int airoha_qdma_g2_read(struct airoha_qdma *qdma, unsigned int idx,
		       u64 *bytes, u64 *packets);

bool airoha_ppe_is_enabled''')
edit('airoha_eth.c','static int airoha_qdma_init(struct platform_device', '''/*
 * Read-only qualification: an explicit lab DT property on standard MD
 * is required. No enabling, clearing, reset, SRAM or forwarding changes.
 * A window already enabled by outside software is not claimed as ours.
 */
static int airoha_qdma_g2_check_locked(struct airoha_qdma *qdma)
{
	if (!qdma->acnt_observe)
		return -EOPNOTSUPP;
	if (qdma->acnt_fault)
		return -EIO;
	if (!(airoha_qdma_rr(qdma, REG_QDMA_ACNT_CFG) & QDMA_ACNT_EN))
		return -ENODATA;
	return 0;
}

int airoha_qdma_g2_status(struct airoha_qdma *qdma)
{
	int err;

	if (!qdma->acnt_observe)
		return -EOPNOTSUPP;
	mutex_lock(&qdma->acnt_lock);
	err = airoha_qdma_g2_check_locked(qdma);
	mutex_unlock(&qdma->acnt_lock);
	return err;
}

static int airoha_qdma_g2_read_locked(struct airoha_qdma *qdma,
				    unsigned int idx, bool pkt, u64 *out)
{
	u32 cmd, val, lo, hi;
	int err;

	lockdep_assert_held(&qdma->acnt_lock);
	cmd = FIELD_PREP(QDMA_ACNT_GRP_MASK, 2) |
	      FIELD_PREP(QDMA_ACNT_IDX_MASK, idx) |
	      (pkt ? QDMA_ACNT_PKT_SEL : 0);
	/* Command only selects/latches a counter; no RWCMD or data writes. */
	airoha_qdma_wr(qdma, REG_QDMA_ACNT_PARAM, cmd);
	err = readl_poll_timeout(qdma->regs + REG_QDMA_ACNT_PARAM, val,
				 val & QDMA_ACNT_DONE, 1, 100);
	if (err) {
		qdma->acnt_fault = true;
		return err;
	}
	lo = airoha_qdma_rr(qdma, REG_QDMA_ACNT_DATA_LO);
	hi = airoha_qdma_rr(qdma, REG_QDMA_ACNT_DATA_HI);
	*out = ((u64)hi << 32) | lo;
	return 0;
}

int airoha_qdma_g2_read(struct airoha_qdma *qdma, unsigned int idx,
		       u64 *bytes, u64 *packets)
{
	u64 b, p;
	int err;

	if (!bytes || !packets || idx >= AIROHA_QDMA_G2_SLOTS)
		return -EINVAL;
	if (!qdma->acnt_observe)
		return -EOPNOTSUPP;
	mutex_lock(&qdma->acnt_lock);
	err = airoha_qdma_g2_check_locked(qdma);
	if (!err)
		err = airoha_qdma_g2_read_locked(qdma, idx, false, &b);
	if (!err)
		err = airoha_qdma_g2_read_locked(qdma, idx, true, &p);
	if (!err) {
		*bytes = b;
		*packets = p;
	}
	mutex_unlock(&qdma->acnt_lock);
	return err;
}

static int airoha_qdma_init(struct platform_device''')
edit('airoha_eth.c','\tqdma->eth = eth;\n\tres = devm_kasprintf', '''\tqdma->eth = eth;
	mutex_init(&qdma->acnt_lock);
	qdma->acnt_observe = airoha_is_7581(eth) &&
		of_machine_is_compatible("nokia,xg-040g-md-ubi") &&
		!of_property_present(of_root, "variant") &&
		of_property_read_bool(eth->dev->of_node,
				      "graphite,lab-qdma-g2-observe");
	res = devm_kasprintf''')
edit('airoha_ppe_debugfs.c','int airoha_ppe_debugfs_init(struct airoha_ppe *ppe)', '''static int airoha_ppe_debugfs_g2_show(struct seq_file *m, void *private)
{
	struct airoha_ppe *ppe = m->private;
	unsigned int engine, idx;

	seq_puts(m, "schema: graphite-qdma-g2-raw-v1\\n");
	seq_puts(m, "ownership: none; raw counters are not terminal totals\\n");
	seq_puts(m, "assignment: disabled; G0/G1 reserved\\n");
	for (engine = 0; engine < ARRAY_SIZE(ppe->eth->qdma); engine++) {
		struct airoha_qdma *qdma = &ppe->eth->qdma[engine];
		int err = airoha_qdma_g2_status(qdma);

		seq_printf(m, "qdma%u status=%d\\n", engine, err);
		if (err)
			continue;
		for (idx = 0; idx < AIROHA_QDMA_G2_SLOTS; idx++) {
			u64 bytes, packets;

			err = airoha_qdma_g2_read(qdma, idx, &bytes, &packets);
			if (err) {
				seq_printf(m, "qdma%u slot=%u error=%d\\n",
					   engine, idx, err);
				break;
			}
			if (bytes || packets)
				seq_printf(m, "qdma%u slot=%u bytes=%llu packets=%llu\\n",
					   engine, idx, bytes, packets);
		}
	}
	return 0;
}
DEFINE_SHOW_ATTRIBUTE(airoha_ppe_debugfs_g2);

int airoha_ppe_debugfs_init(struct airoha_ppe *ppe)''')
edit('airoha_ppe_debugfs.c','\tppe->debugfs_dir = debugfs_create_dir("ppe", NULL);','''\tppe->debugfs_dir = debugfs_create_dir("ppe", NULL);
	debugfs_create_file("qdma_g2_raw", 0400, ppe->debugfs_dir, ppe,
			    &airoha_ppe_debugfs_g2_fops);''')
print("From: PonWrt Graphite\nSubject: [PATCH] net: airoha: optional read-only QDMA G2 qualification\n\nRegister ABI adapted from crysister/airoha-758x-packages 703dbb3e (GPL-2.0-only).\nNo hardware enable, clear, or assignment. Only explicit standard MD lab DT opt-in.\n")
for name,modified in files.items():
    path='drivers/net/ethernet/airoha/'+name
    print(''.join(difflib.unified_diff((base/name).read_text().splitlines(True),modified.splitlines(True),fromfile='a/'+path,tofile='b/'+path)),end='')
