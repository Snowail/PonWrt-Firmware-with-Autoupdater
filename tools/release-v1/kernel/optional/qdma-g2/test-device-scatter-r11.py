from pathlib import Path
import argparse,re,subprocess,tempfile
cli=argparse.ArgumentParser(description='Verify exact r11 scatter parser in an isolated temporary copy of a prepared Linux 6.18.67 source tree.')
cli.add_argument('--kernel-source',type=Path,required=True);cli.add_argument('--already-patched',action='store_true',help='Verify the r11 delta is already present; never reverse it.')
args=cli.parse_args();r=args.kernel_source.resolve()
rel=Path('drivers/net/ethernet/airoha')
patch=Path(__file__).resolve().parent.parent/'qdma-g2-device-accounting-scatter-r11.patch'
prior=(Path(__file__).resolve().parent/'test-pon-rx-scatter.py').read_text()
# Reuse prior independently bounded fragmented skb mock; test exact functions from patched source.
pre=prior.split("pre=r'''",1)[1].split("'''",1)[0]
pre=pre.replace('bool mac,gso;', 'bool mac,gso,frag_list;')
pre=pre.replace('u8 macbuf[14],head[128],frag[128];','unsigned frag_cut;u8 macbuf[14],head[128],frag[128],frag2[128];')
pre=pre.replace('else {out[i]=s->frag[off-s->headlen];frag_copies++;}','else {unsigned f=off-s->headlen;out[i]=f<s->frag_cut?s->frag[f]:s->frag2[f-s->frag_cut];frag_copies++;}')
pre=pre.replace('static bool skb_is_nonlinear','static bool skb_has_frag_list(struct sk_buff*s){return s->frag_list;}\nstatic bool skb_is_nonlinear')
post=prior.split("post=r'''",1)[1].split("'''",1)[0].split('int main(void)')[0]
post=post.replace('memcpy(s->frag,raw+s->headlen,s->len-s->headlen);','s->frag_cut=(s->len-s->headlen)/2;memcpy(s->frag,raw+s->headlen,s->frag_cut);memcpy(s->frag2,raw+s->headlen+s->frag_cut,s->len-s->headlen-s->frag_cut);')
post+=r'''
int main(void){
 struct airoha_acnt_pon_fixture f={.target={.host_mac={2,1,2,3,4,5},.host_ip=10,.remote_ip=20,.local_port=300,.nat_port=300,.remote_port=80,.proto=IPPROTO_TCP},
 .path={.wan_ip=30,.pon_ifindex=4,.vlan=81,.sid=1234,.gem=1024,.peer_mac={2,3,4,5,6,7},.local_mac={2,6,7,8,9,10}}};
 struct airoha_foe_ipv4_tuple up={10,20,300,80},down={20,30,80,300};
 struct net_device lan={.ifindex=1,.net=&init_net},pon={.ifindex=4,.net=&init_net};
 struct sk_buff s={.dev=&pon};
 for(unsigned proto=0;proto<2;proto++){
  f.target.proto=proto?IPPROTO_UDP:IPPROTO_TCP;
  for(unsigned h=0;h<=60;h++){
   make(&s,&f,&down,true,h);copies=frag_copies=0;
   assert(airoha_acnt_pon_rx_shape(&s,true,true)==AIROHA_PON_DIAG_MAX);
   assert(airoha_acnt_pon_rx_tuple(&s,&f.target,&f.path,&down,true,true,1024,true));
   assert(copies==5);
   if(h<36)assert(frag_copies>0);
   if(skb_is_nonlinear(&s)){
    assert(airoha_acnt_pon_rx_shape(&s,true,false)==AIROHA_PON_DIAG_BIND_RX_NONLINEAR_REJECT);
    assert(!airoha_acnt_pon_rx_tuple(&s,&f.target,&f.path,&down,true,true,1024,false));
    s.frag_list=true;assert(!airoha_acnt_pon_rx_tuple(&s,&f.target,&f.path,&down,true,true,1024,true));s.frag_list=false;
   }
   assert(!airoha_acnt_pon_rx_tuple(&s,&f.target,&f.path,&down,true,true,1025,true));
   assert(!airoha_acnt_pon_rx_tuple(&s,&f.target,&f.path,&down,true,false,1024,true));
   s.gso=true;assert(!airoha_acnt_pon_rx_tuple(&s,&f.target,&f.path,&down,true,true,1024,true));
   make(&s,&f,&down,true,h);s.macbuf[6]^=1;
   assert(!airoha_acnt_pon_rx_tuple(&s,&f.target,&f.path,&down,true,true,1024,true));
   make(&s,&f,&down,true,h);s.len--;
   assert(!airoha_acnt_pon_rx_tuple(&s,&f.target,&f.path,&down,true,true,1024,true));
   make(&s,&f,&down,true,h);s.headroom=13;copies=0;
   assert(!airoha_acnt_pon_rx_tuple(&s,&f.target,&f.path,&down,true,true,1024,true)&&copies==0);
   s.dev=&lan;make(&s,&f,&up,false,h);
   assert(airoha_acnt_pon_rx_tuple(&s,&f.target,&f.path,&up,false,false,0,false));s.dev=&pon;
  }
 }
 puts("PASS 122 TCP/UDP exact three-buffer PON header splits, five bounded copies; trusted-scatter only, wrong GEM/ingress/MAC/length/headroom, GSO/frag_list rejected; upstream unchanged");
}
'''
with tempfile.TemporaryDirectory() as d:
 lab=Path(d);(lab/rel).mkdir(parents=True)
 for p in (r/rel).glob('*.[ch]'):(lab/rel/p.name).write_bytes(p.read_bytes())
 if args.already_patched:
  subprocess.run(['patch','--batch','--reverse','--dry-run','--fuzz=0','-p1','-i',str(patch)],cwd=lab,check=True)
 else:
  subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(patch)],cwd=lab,check=True)
 full=(lab/rel/'airoha_ppe.c').read_text()
 hdr=(lab/rel/'airoha_eth.h').read_text()
 eth=(lab/rel/'airoha_eth.c').read_text()
 def function(name):
  start=full.index(name);start=full.rfind('\n',0,start)+1
  if name=='airoha_acnt_pon_rx_shape(':start=full.rfind('\n',0,start-1)+1
  end=full.index('\n}',start)+2
  return full[start:end]
 enum=re.search(r'enum airoha_pon_diag_stage \{.*?\n\};',hdr,re.S).group()
 source=pre+enum+'\n'+function('airoha_acnt_pon_rx_shape(')+'\n'+function('airoha_acnt_pon_rx_tuple(')+post
 src=lab/'parser.c';exe=lab/'parser'
 src.write_text(source)
 subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-sign-compare',str(src),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
 # Audit exact trust boundaries: old hash path remains final, no payload copies,
 # state cannot cross a new frame, drop, or interleaved control message.
 rx=eth[eth.index('static int airoha_qdma_rx_process'):eth.index('static int airoha_qdma_rx_napi_poll')]
 assert rx.count('q->acnt_sg_valid = false')>=4
 assert 'q->skb->dev != netdev' in rx and '(msg0 & AIROHA_ACNT_SG_MSG0) != q->acnt_sg_msg0' in rx
 assert 'hash = FIELD_GET(AIROHA_RXD4_FOE_ENTRY, msg1)' in rx and 'verified_scatter ? q->acnt_sg_msg0 : msg0' in rx
 assert 'skb_linearize' not in rx and 'skb_copy_bits' not in rx
 print('PASS exact source lifecycle and final FOE hash unchanged; no payload copy in RX')