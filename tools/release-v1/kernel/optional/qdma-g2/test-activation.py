#!/usr/bin/env python3
"""Compile actual added activation functions; mock MMIO, no hardware."""
from pathlib import Path
import subprocess,tempfile
here=Path(__file__).resolve().parent
base=Path.home()/'ponwrt/v08-kernel-953-skyhigh/src/build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7581/linux-6.18.67'
with tempfile.TemporaryDirectory() as t:
    lab=Path(t)
    rel=Path('drivers/net/ethernet/airoha')
    (lab/rel).mkdir(parents=True)
    for source in (base/rel).glob('*.[ch]'):
        (lab/rel/source.name).write_bytes(source.read_bytes())
    for name in ('qdma-g2-observe.patch','qdma-g2-activation-lab.patch'):
        subprocess.run(['patch','-p1','-i',str(here.parent/name)],cwd=lab,check=True,stdout=subprocess.DEVNULL)
    full=(lab/rel/'airoha_eth.c').read_text()
    code=full[full.index('static void airoha_qdma_g2_lab_stop_locked'):full.index('static int airoha_qdma_init(struct platform_device')]
pre=r'''
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
#include <errno.h>
#define QDMA_ACNT_EN (1U<<31)
#define REG_QDMA_ACNT_CFG 0x800
#define REG_QDMA_ACNT_PARAM 0x804
#define REG_QDMA_ACNT_DATA_LO 0x808
#define REG_QDMA_ACNT_DATA_HI 0x80c
#define QDMA_ACNT_DONE (1U<<30)
#define QDMA_ACNT_GRP_MASK (3U<<17)
#define QDMA_ACNT_IDX_MASK 0xffffU
#define QDMA_ACNT_PKT_SEL (1U<<16)
#define AIROHA_QDMA_G2_SLOTS 127
#define FIELD_PREP(mask,x) (((u32)(x)<<__builtin_ctz(mask))&(mask))
typedef uint64_t u64;
typedef uint32_t u32;
struct airoha_qdma {
 bool acnt_observe,acnt_lab_owned,acnt_lab_requested,acnt_fault,fail_set,fail_clear,unexpected;
 int acnt_lock; u32 cfg; unsigned int writes,reads,cmds,last_cmd; char *regs;
};
struct dev { void *of_node; };
struct airoha_eth { struct dev *dev; struct airoha_qdma qdma[2]; };
static bool want,stats,timeout;
#define CONFIG_NET_AIROHA_FLOW_STATS 0
#define IS_ENABLED(x) (stats)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define dev_info(d,...) ((void)(d))
#define dev_warn(d,...) ((void)(d))
static bool of_property_read_bool(void *p,const char *n) {(void)p;(void)n;return want;}
static void mutex_lock(int *p) {assert(!*p);*p=1;}
static void mutex_unlock(int *p){assert(*p);*p=0;}
#define lockdep_assert_held(p) assert(*(p))
static u32 airoha_qdma_rr(struct airoha_qdma *q,u32 reg) {
 q->reads++; if(reg==REG_QDMA_ACNT_CFG)return q->cfg;
 assert(q->acnt_lock);
 if(reg==REG_QDMA_ACNT_DATA_LO)return 0x12345678U;
 assert(reg==REG_QDMA_ACNT_DATA_HI); return 0xabcdef01U;
}
static void airoha_qdma_wr(struct airoha_qdma *q,u32 reg,u32 val){
 assert(q->acnt_lock);
 if(reg==REG_QDMA_ACNT_PARAM){
   assert(!(val&QDMA_ACNT_EN)&&(val&QDMA_ACNT_GRP_MASK)==(2U<<17));
   assert((val&QDMA_ACNT_IDX_MASK)<127); q->cmds++;q->last_cmd=val;return;
 }
 assert(reg==REG_QDMA_ACNT_CFG&&val==QDMA_ACNT_EN&&q->cfg==0);
 q->writes++; if(!q->fail_set)q->cfg=val; if(q->unexpected)q->cfg|=2;
}
static void airoha_qdma_clear(struct airoha_qdma *q,u32 reg,u32 mask){
 assert(q->acnt_lock&&reg==REG_QDMA_ACNT_CFG&&mask==QDMA_ACNT_EN);
 q->writes++; if(!q->fail_clear)q->cfg&=~mask;
}
#define readl_poll_timeout(addr,val,cond,us,deadline) ((void)(addr),(void)(us),(void)(deadline),(val)=timeout?0:QDMA_ACNT_DONE,(cond)?0:-ETIMEDOUT)
'''
post=r'''
int main(void){
 struct dev d={}; struct airoha_eth eth={.dev=&d}; struct airoha_qdma *a=&eth.qdma[0],*b=&eth.qdma[1];
 a->acnt_observe=b->acnt_observe=true;
 airoha_qdma_g2_lab_start(&eth); assert(!a->reads&&!b->reads&&!a->writes&&!b->writes);
 want=true;stats=true;
 airoha_qdma_g2_lab_start(&eth); assert(!a->reads&&!b->reads);
 stats=false;b->acnt_observe=false;
 airoha_qdma_g2_lab_start(&eth); assert(!a->writes&&!b->writes&&!b->reads);
 b->acnt_observe=true;b->cfg=8;
 airoha_qdma_g2_lab_start(&eth); assert(!a->writes&&!b->writes&&b->cfg==8);
 b->cfg=QDMA_ACNT_EN;
 airoha_qdma_g2_lab_start(&eth); assert(!a->writes&&!b->writes&&b->cfg==QDMA_ACNT_EN);
 b->cfg=0;b->fail_set=true;
 airoha_qdma_g2_lab_start(&eth); assert(!a->cfg&&!b->cfg&&!a->acnt_lab_owned&&!b->acnt_lab_owned&&b->acnt_fault);
 b->fail_set=false;b->acnt_fault=false;b->unexpected=true;
 airoha_qdma_g2_lab_start(&eth); assert(!a->cfg&&b->cfg==2&&b->acnt_fault&&!a->acnt_lab_owned&&!b->acnt_lab_owned);
 b->unexpected=false;b->cfg=0;b->acnt_fault=false;
 airoha_qdma_g2_lab_start(&eth); assert(a->cfg==QDMA_ACNT_EN&&b->cfg==QDMA_ACNT_EN&&a->acnt_lab_owned&&b->acnt_lab_owned);
 /* Actual accessor: no write-bit command, 64-bit values, then timeout. */
 char regs[0x1000]={};a->regs=regs;u64 bytes=9,packets=11;
 assert(!airoha_qdma_g2_read(a,3,&bytes,&packets));
 assert(bytes==0xabcdef0112345678ULL&&packets==bytes&&a->cmds==2);
 assert(!airoha_qdma_g2_read(a,3,&bytes,&packets)&&a->cmds==4);
 assert(a->cfg==QDMA_ACNT_EN&&a->acnt_lab_owned);
 bytes=9;packets=11;a->cfg|=4;timeout=true;
 assert(airoha_qdma_g2_read(a,3,&bytes,&packets)==-ETIMEDOUT);
 assert(bytes==9&&packets==11&&a->cmds==5);
 assert(airoha_qdma_g2_read(a,3,&bytes,&packets)==-EIO);

 assert(a->cfg==4&&!a->acnt_lab_owned&&a->acnt_fault);
 b->fail_clear=true;airoha_qdma_g2_lab_disable(b);
 assert(b->acnt_lab_owned&&b->acnt_fault&&b->cfg==QDMA_ACNT_EN);
 b->fail_clear=false;airoha_qdma_g2_lab_disable(b);
 assert(!b->cfg&&!b->acnt_lab_owned);
 puts("activation mock: opt-in, stats gate, both-engine preflight, existing owner/config, readback failure, rollback, timeout stop and stuck-EN retry passed");
}
'''
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'test.c'; e=Path(d)/'test'
 p.write_text(pre+code+post)
 subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',str(p),'-o',str(e)],check=True)
 subprocess.run([str(e)],check=True)
