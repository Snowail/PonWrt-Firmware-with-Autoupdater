#!/usr/bin/env python3
"""Compile five real changed objects for prepared 7581/7583, no tree writes."""
from pathlib import Path
import os,shlex,subprocess,tempfile,re
here=Path(__file__).resolve().parent
q=Path.home()/'ponwrt'
host=q/'v08-kernel-953-skyhigh/src'
native={'an7581':host/'build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7581/linux-6.18.67',
'an7583':q/'v092-kernel-matrix/an7583-src/build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7583/linux-6.18.67'}
objs=[Path('net/netfilter/nf_flow_table_core.o'),Path('net/netfilter/nf_flow_table_inet.o'),Path('net/netfilter/nf_tables_api.o'),Path('drivers/net/ethernet/airoha/airoha_ppe.o'),Path('drivers/net/ethernet/airoha/airoha_ppe_debugfs.o')]
paths=[o.with_suffix('.c') for o in objs]+[Path('include/net/netfilter/nf_flow_table.h'),Path('drivers/net/ethernet/airoha/airoha_eth.h')]
rel=Path('drivers/net/ethernet/airoha');env=os.environ.copy()
env['PATH']=':'.join([str(host/'staging_dir/host/bin'),str(q/'v6-xgpon/local-deps/bin'),str(next((host/'staging_dir').glob('toolchain-*/bin'))),env['PATH']])
env['STAGING_DIR']=str(host/'staging_dir/target-aarch64_cortex-a53_musl')
with tempfile.TemporaryDirectory(prefix='mwan-fence-') as t:
 for soc,k in native.items():
  if (k/'net/netfilter/nf_flow_table_core.c').read_text().count('nf_flow_table_graphite_drain'):
   print(soc,'prepared tree already patched; skip, use pristine tree')
   continue
  lab=Path(t)/soc
  for f in paths:
   (lab/f).parent.mkdir(parents=True,exist_ok=True)
   (lab/f).write_bytes((k/f).read_bytes())
  for p in (k/rel).glob('*.h'):
   if not (lab/rel/p.name).exists(): (lab/rel/p.name).write_bytes(p.read_bytes())
  for p in (k/rel.parent).glob('*.h'):
   (lab/rel.parent/p.name).write_bytes(p.read_bytes())
  (lab/rel.parent/'mediatek').symlink_to(k/rel.parent/'mediatek',target_is_directory=True)
  subprocess.run(['patch','--fuzz=0','-p1','-i',str(here.parent/'multiwan-ppe-fence.patch')],cwd=lab,check=True)
  for o in objs:
   src=o.with_suffix('.c')
   saved=(k/o.parent/('.'+o.name+'.cmd')).read_text().splitlines()[0].split(' := ',1)[1]
   args=shlex.split(saved.split(';',1)[0])
   if args[0]=='ccache':args.pop(0)
   args.insert(1,'-I'+str(lab/'include'))
   for i,x in enumerate(args):
    if x.startswith('-Wp,-MMD,'):args[i]='-Wp,-MMD,'+str(lab/o.parent/('.'+o.name+'.d'))
    elif x==str(o):args[i]=str(lab/o)
    elif x==str(src):args[i]=str(lab/src)
   subprocess.run(args,cwd=k,env=env,check=True)
   assert re.search(r'Machine:\s+AArch64',subprocess.check_output(['readelf','-h',str(lab/o)],text=True))
   if o.name=='nf_tables_api.o':
    symbols=subprocess.check_output(['readelf','-Ws',str(lab/o)],text=True)
    assert 'nf_flow_table_graphite_drain' not in symbols, 'nft-core hard flowtable module reference'
   print(soc,o,'ARM64 object compiled')
