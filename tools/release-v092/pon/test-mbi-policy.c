/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdio.h>
#include "airoha-xpon-mbi-policy.h"

int main(void)
{
	struct airoha_mbi_policy_input ready = {
		.enabled = true, .supported = true, .fresh = true,
		.o5 = true, .line_stable = true, .data_ready = true,
		.key_stable = true, .fec_healthy = true, .aging_expected = true,
		.rx_busy = true, .stall_samples = 6, .overrun_events = 10,
	};
	struct airoha_mbi_policy_input i;
	assert(airoha_mbi_policy(&ready) == AIROHA_MBI_READY);
#define REJECT(field, val, result) do { i = ready; i.field = val; \
	assert(airoha_mbi_policy(&i) == result); } while (0)
	REJECT(enabled, false, AIROHA_MBI_DISABLED);
	REJECT(supported, false, AIROHA_MBI_UNSUPPORTED);
	REJECT(fresh, false, AIROHA_MBI_STALE);
	REJECT(o5, false, AIROHA_MBI_NOT_O5);
	REJECT(line_stable, false, AIROHA_MBI_LINE_UNSTABLE);
	REJECT(pending_event, true, AIROHA_MBI_PENDING_EVENT);
	REJECT(data_ready, false, AIROHA_MBI_NO_DATA_PATH);
	REJECT(key_stable, false, AIROHA_MBI_KEY_EXCHANGE);
	REJECT(fec_healthy, false, AIROHA_MBI_FEC_UNHEALTHY);
	REJECT(stall_samples, 5, AIROHA_MBI_NO_EVIDENCE);
	REJECT(overrun_events, 9, AIROHA_MBI_NO_EVIDENCE);
	REJECT(aging_expected, false, AIROHA_MBI_AGING_UNEXPECTED);
	REJECT(rx_busy, false, AIROHA_MBI_NOT_BUSY);
	REJECT(already_stopped, true, AIROHA_MBI_ALREADY_STOPPED);
	REJECT(cooldown, true, AIROHA_MBI_COOLDOWN);
	puts("MBI policy: 1 positive and 15 negative gates passed");
	return 0;
}
