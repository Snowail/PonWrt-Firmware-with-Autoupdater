/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdio.h>
#include "policy.h"

int main(void)
{
	unsigned int host, dir, port, flags, prior, checks = 0;
	for (host = 0; host < 65; host++)
	for (dir = 0; dir < 2; dir++)
	for (port = 0; port < 16; port++)
	for (flags = 0; flags < 32; flags++)
	for (prior = 0; prior < 4; prior++) {
		unsigned int ib2 = (port << 5) | ((flags & 1) ? GRAPHITE_PSE_QOS : 0) |
			((flags & 2) ? GRAPHITE_PORT_AG_MASK : 0);
		unsigned int meter = 0xbeef0000U |
			(prior == 0 ? 0xffffU : prior == 1 ? 0 : prior == 2 ? 0xfe00U : 0x1ffU);
		unsigned int orig = meter;
		int ok = graphite_g2_assign(ib2, &meter, host, dir, flags & 4, flags & 8);
		int expected = host < 63 && (flags & 15) == 15 &&
			(port == 1 || port == 2 || port == 4) && prior == 0;
		assert(ok == expected);
		if (ok) {
			assert((meter & ~GRAPHITE_G2_MASK) == (orig & ~GRAPHITE_G2_MASK));
			assert(((meter & GRAPHITE_G2_MASK) >> 9) == host + 63 * dir);
		} else {
			assert(meter == orig);
		}
		checks++;
	}
	printf("G2 policy: %u cases passed\n", checks);
}
