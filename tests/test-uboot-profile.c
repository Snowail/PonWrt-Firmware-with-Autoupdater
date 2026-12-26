// SPDX-License-Identifier: GPL-2.0+
/* Host-only unit test of actual U-Boot profile decision header. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "ponwrt-profile.h"
struct state { char durable[64]; int saves, fail; };
static int consume(const struct ponwrt_profile *p, void *ctx)
{
	struct state *s = ctx;
	s->saves++;
	if (s->fail)
		return 1;
	snprintf(s->durable, sizeof(s->durable), "v1:inflight:%u:%s", p->mhz, p->nonce);
	return 0;
}
int main(void)
{
	const char *pending = "v1:pending:1250:0123456789abcdef0123456789abcdef";
	struct state s = {0};
	struct ponwrt_profile p;
	assert(!ponwrt_profile_prepare(NULL, &p, consume, &s));
	assert(!ponwrt_profile_prepare("safe", &p, consume, &s));
	assert(!ponwrt_profile_prepare("v1:confirmed:1250:0123456789abcdef0123456789abcdef", &p, consume, &s));
	assert(!ponwrt_profile_prepare("v1:pending:1650:0123456789abcdef0123456789abcdef", &p, consume, &s));
	assert(!ponwrt_profile_prepare("v1:pending:1251:0123456789abcdef0123456789abcdef", &p, consume, &s));
	assert(!ponwrt_profile_prepare("v1:pending:1250:0123456789abcdef0123456789abcdefx", &p, consume, &s));
	assert(!ponwrt_profile_prepare("v1:pending:1250:0123", &p, consume, &s));
	assert(s.saves == 0);
	strcpy(s.durable, pending);s.fail=1;
	assert(!ponwrt_profile_prepare(s.durable,&p,consume,&s));
	assert(!strcmp(s.durable,pending)); /* failed save, no handoff */
	s.fail=0;assert(ponwrt_profile_prepare(s.durable,&p,consume,&s));
	assert(p.mhz==1250 && !strcmp(p.nonce,"0123456789abcdef0123456789abcdef"));
	assert(!strncmp(s.durable,"v1:inflight:",12));
	/* Power loss/reset after consume but before Linux success is stock-only. */
	assert(!ponwrt_profile_prepare(s.durable,&p,consume,&s));
	assert(s.saves==2);
	puts("PASS default, malformed, failed persistence, successful consume, reset/inflight no replay, confirmed no replay");
	return 0;
}
