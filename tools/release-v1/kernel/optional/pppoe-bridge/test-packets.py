#!/usr/bin/env python3
"""Compile actual candidate parser and pre-mutation forwarding logic with skb mocks."""
from pathlib import Path
import re, subprocess, tempfile
here=Path(__file__).resolve().parent
root=Path.home()/'ponwrt/v08-kernel-953-skyhigh/src/build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7581/linux-6.18.67'
with tempfile.TemporaryDirectory(prefix='pppoe-frame-') as tmp:
    lab=Path(tmp)
    files=re.findall(r'^--- a/(.*)$',(here.parent/'pppoe-bridge-software-lab.patch').read_text(),re.M)
    for name in files:
        p=lab/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes((root/name).read_bytes())
    (lab/'include/net/netfilter').mkdir(parents=True,exist_ok=True)
    subprocess.run(['patch','-s','-p1','--fuzz=0','-i',str(here.parent/'pppoe-bridge-software-lab.patch')],cwd=lab,check=True)
    h=(lab/'include/net/netfilter/nf_flow_bridge_pppoe.h').read_text()
    h=re.sub(r'^#include.*\n','',h,flags=re.M)
    (lab/'parser.inc').write_text(h)
    ip=(lab/'net/netfilter/nf_flow_table_ip.c').read_text()
    m=re.search(r'^static unsigned int\nnf_flow_bridge_pppoe_xmit\(.*?^\}',ip,re.M|re.S)
    assert m
    (lab/'xmit.inc').write_text(m.group())
    subprocess.run(['cc','-Wall','-Wextra','-Werror','-I'+tmp,str(here/'test-packets.c'),'-o',str(lab/'test')],check=True)
    subprocess.run([str(lab/'test')],check=True)
