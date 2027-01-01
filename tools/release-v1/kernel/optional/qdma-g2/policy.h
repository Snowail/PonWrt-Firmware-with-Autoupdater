/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Pure prospective assignment contract. Not included by native driver yet:
 * producer sentinels and the egress/counter ownership ABI need qualification.
 * Slots are fixed by an immutable boot-time list of validated device owners.
 * No dynamic eviction, reuse, clear or implicit MAC inference.
 */
#ifndef GRAPHITE_QDMA_G2_POLICY_H
#define GRAPHITE_QDMA_G2_POLICY_H
#define GRAPHITE_G2_HOSTS 63U
#define GRAPHITE_G2_DISABLED 127U
#define GRAPHITE_G2_MASK (0x7fU << 9)
#define GRAPHITE_METER_BYPASS 0x1ffU
#define GRAPHITE_PORT_AG_MASK (0x7ffU << 13)
#define GRAPHITE_PSE_QOS (1U << 9)
#define GRAPHITE_PSE_PORT(ib2) (((ib2) >> 5) & 15U)
/* Caller supplies slot from exact owner association, not a hash or LRU. */
static inline unsigned int graphite_g2_index(unsigned int host, int downlink)
{
	if (host >= GRAPHITE_G2_HOSTS)
		return GRAPHITE_G2_DISABLED;
	return host + (downlink ? GRAPHITE_G2_HOSTS : 0);
}

/* Return false without any mutation unless every qualification is established. */
static inline int graphite_g2_assign(unsigned int ib2, unsigned int *meter,
				    unsigned int host, int downlink,
				    int qualified_wired_ipv4, int owner_exact)
{
	unsigned int port = GRAPHITE_PSE_PORT(ib2);
	unsigned int group = graphite_g2_index(host, downlink);

	if (!qualified_wired_ipv4 || !owner_exact ||
	    group == GRAPHITE_G2_DISABLED ||
	    !(ib2 & GRAPHITE_PSE_QOS) ||
	    (port != 1 && port != 2 && port != 4) ||
	    (ib2 & GRAPHITE_PORT_AG_MASK) != GRAPHITE_PORT_AG_MASK ||
	    (*meter & 0xffffU) != 0xffffU)
		return 0;
	/* Keep reserved MTU, meter bypass, QID, DSCP, PSE_QOS, etc. unchanged. */
	*meter = (*meter & ~GRAPHITE_G2_MASK) | (group << 9);
	return 1;
}
#endif
