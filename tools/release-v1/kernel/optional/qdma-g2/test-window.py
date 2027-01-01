#!/usr/bin/env python3
"""Compile the actual optional patch's read-only accessor under mocked MMIO."""
from pathlib import Path
import subprocess, tempfile
patch=(Path(__file__).parent/'../qdma-g2-observe.patch').read_text()
added='\n'.join(l[1:] for l in patch.splitlines() if l.startswith('+') and not l.startswith('+++'))
code=added[added.index('static int airoha_qdma_g2_check_locked'):added.index('mutex_init')]
pre=r'''
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <errno.h>
#include <stdio.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define BIT(n) (1U << (n))
#define GENMASK(h,l) ((UINT32_MAX << (l)) & (UINT32_MAX >> (31-(h))))
#define FIELD_PREP(mask,x) (((u32)(x) << __builtin_ctz(mask)) & mask)
#define REG_QDMA_ACNT_CFG 0x0800
#define QDMA_ACNT_EN BIT(31)
#define REG_QDMA_ACNT_PARAM 0x0804
#define QDMA_ACNT_DONE BIT(30)
#define QDMA_ACNT_GRP_MASK GENMASK(18,17)
#define QDMA_ACNT_PKT_SEL BIT(16)
#define QDMA_ACNT_IDX_MASK GENMASK(15,0)
#define REG_QDMA_ACNT_DATA_LO 0x0808
#define REG_QDMA_ACNT_DATA_HI 0x080c
#define AIROHA_QDMA_G2_SLOTS 127
struct airoha_qdma {bool acnt_observe, acnt_fault; int acnt_lock; char *regs;};
static unsigned int reads,writes,cmds,last_cmd; static bool on,timeout;
static inline void mutex_lock(int *p) {assert(!*p); *p=1;}
static inline void mutex_unlock(int *p) {assert(*p); *p=0;}
#define lockdep_assert_held(p) assert(*(p))
static u32 airoha_qdma_rr(struct airoha_qdma *q,u32 reg) {
 assert(q->acnt_lock); reads++;
 if(reg==REG_QDMA_ACNT_CFG) return on ? QDMA_ACNT_EN : 0;
 if(reg==REG_QDMA_ACNT_DATA_LO) return (last_cmd&QDMA_ACNT_PKT_SEL)?0x11111111:0x33333333;
 assert(reg==REG_QDMA_ACNT_DATA_HI);
 return (last_cmd&QDMA_ACNT_PKT_SEL)?0x22222222:0x44444444;
}
static void airoha_qdma_wr(struct airoha_qdma *q,u32 reg,u32 cmd) {
 assert(q->acnt_lock); writes++; assert(reg==REG_QDMA_ACNT_PARAM);
 assert(!(cmd&BIT(31))); assert((cmd&QDMA_ACNT_GRP_MASK)==(2U<<17));
 assert((cmd&QDMA_ACNT_IDX_MASK)<127); last_cmd=cmd; cmds++;
}
#define readl_poll_timeout(addr,val,cond,us,deadline) \
 ((void)(addr), (void)(us), (void)(deadline), (val)=timeout?0:QDMA_ACNT_DONE, \
 (cond)?0:-ETIMEDOUT)
'''
post=r'''
int main(void) {
 char regs[0x1000]={0};
 struct airoha_qdma q={.regs=regs}; u64 b=9,p=11;
 assert(airoha_qdma_g2_status(&q)==-EOPNOTSUPP);
 assert(airoha_qdma_g2_read(&q,0,&b,&p)==-EOPNOTSUPP);
 assert(!reads&&!writes);
 q.acnt_observe=true;
 assert(airoha_qdma_g2_status(&q)==-ENODATA);
 assert(airoha_qdma_g2_read(&q,0,&b,&p)==-ENODATA);
 assert(!writes&&b==9&&p==11);
 on=true;
 assert(airoha_qdma_g2_read(&q,127,&b,&p)==-EINVAL);
 assert(airoha_qdma_g2_read(&q,0,0,&p)==-EINVAL);
 for(unsigned int i=0;i<127;i++){
  assert(!airoha_qdma_g2_read(&q,i,&b,&p));
  assert((last_cmd&QDMA_ACNT_IDX_MASK)==i);
  assert(b==0x4444444433333333ULL&&p==0x2222222211111111ULL);
 }
 assert(cmds==254);
 b=9;p=11;timeout=true;
 assert(airoha_qdma_g2_read(&q,1,&b,&p)==-ETIMEDOUT);
 assert(q.acnt_fault&&b==9&&p==11);
 assert(airoha_qdma_g2_read(&q,2,&b,&p)==-EIO);
 assert(airoha_qdma_g2_status(&q)==-EIO);
 assert(cmds==255&&!q.acnt_lock);
 puts("Actual accessor: 127 slots, 64bit, off/disabled, invalid, timeout and fault quarantine passed");
}
'''
with tempfile.TemporaryDirectory() as d:
    src=Path(d)/'window.c'; exe=Path(d)/'window'
    src.write_text(pre+code+post)
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
