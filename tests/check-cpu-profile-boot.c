/* Host-only test of actual U-Boot ABI header, no clock/flash access. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "ponwrt-profile.h"
struct evidence { int calls, fail; char durable[64]; };
static int consume(const struct ponwrt_profile *p, void *arg)
{
 struct evidence *e=arg;e->calls++;
 if(e->fail)return 1;
 snprintf(e->durable,sizeof(e->durable),"v1:inflight:%u:%s",p->mhz,p->nonce);
 return 0;
}
int main(void)
{
 const char *q="v1:pending:1250:0123456789abcdef0123456789abcdef";
 struct ponwrt_profile p;
 struct evidence e={0};
 /* No write or trial in default, corrupt, confirmed or inflight states. */
 for(const char **s=(const char*[]){"safe","","v1:pending:9999:0123456789abcdef0123456789abcdef",
 "v1:pending:1250:0123456789abcdef0123456789abcdeF",
 "v1:confirmed:1250:0123456789abcdef0123456789abcdef",
 "v1:inflight:1250:0123456789abcdef0123456789abcdef",NULL};*s;s++)
   assert(!ponwrt_profile_prepare(*s,&p,consume,&e));
 assert(e.calls==0);
 e.fail=1;assert(!ponwrt_profile_prepare(q,&p,consume,&e)&&e.calls==1&&!e.durable[0]);
 /* Before durable consume no request can be returned; pending retry is safe.
  * After durable consume, even failed FDT/boot cannot replay. */
 e.fail=0;assert(ponwrt_profile_prepare(q,&p,consume,&e)&&e.calls==2);
 assert(p.mhz==1250 && strlen(p.nonce)==32);
 assert(!ponwrt_profile_prepare(e.durable,&p,consume,&e)&&e.calls==2);
 puts("PASS actual U-Boot ABI source parser and consume-before-handoff state transitions");
 return 0;
}
