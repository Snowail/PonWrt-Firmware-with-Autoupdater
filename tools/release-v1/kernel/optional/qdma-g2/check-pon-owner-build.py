#!/usr/bin/env python3
"""Compile modified driver objects with saved prepared-kernel flags, no tree writes."""
from pathlib import Path
import os,shlex,subprocess,tempfile
here=Path(__file__).resolve().parent
q=Path.home()/'ponwrt'
host=q/'v08-kernel-953-skyhigh/src'
native={
'an7581':host/'build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7581/linux-6.18.67',
'an7583':q/'v092-kernel-matrix/an7583-src/build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7583/linux-6.18.67'}
rel=Path('drivers/net/ethernet/airoha')
env=os.environ.copy()
env['PATH']=':'.join([str(host/'staging_dir/host/bin'),str(q/'v6-xgpon/local-deps/bin'),str(next((host/'staging_dir').glob('toolchain-*/bin'))),env['PATH']])
env['STAGING_DIR']=str(host/'staging_dir/target-aarch64_cortex-a53_musl')
patches=[]
with tempfile.TemporaryDirectory(prefix='qdma-driver-') as t:
 for soc,k in native.items():
    lab=Path(t)/soc
    (lab/rel).mkdir(parents=True)
    (lab/rel.parent/'mediatek').symlink_to(k/rel.parent/'mediatek',target_is_directory=True)
    for p in (k/rel.parent).glob('*.h'):
        (lab/rel.parent/p.name).write_bytes(p.read_bytes())
    for p in (k/rel).glob('*.[ch]'):
        (lab/rel/p.name).write_bytes(p.read_bytes())
    subprocess.run(['patch','-p1','-i',str(here.parent/'qdma-g2-observe.patch')],cwd=lab,check=True)
    subprocess.run(['patch','-p1','-i',str(here.parent/'qdma-g2-activation-lab.patch')],cwd=lab,check=True)
    gen=subprocess.check_output(['python3',str(here/'make-pon-owner-patch.py'),str(lab)])
    patches.append(gen)
    path=lab/'activation.patch';path.write_bytes(gen)
    subprocess.run(['patch','-p1','-i',str(path)],cwd=lab,check=True)
    for name in ('airoha_eth','airoha_ppe_debugfs','airoha_ppe'):
        saved=(k/rel/('.'+name+'.o.cmd')).read_text().splitlines()[0].split(' := ',1)[1]
        args=shlex.split(saved)
        for i,a in enumerate(args):
            if a.startswith('-Wp,-MMD,'):
                args[i]='-Wp,-MMD,'+str(lab/rel/('.'+name+'.o.d'))
            elif a==str(rel/(name+'.o')):
                args[i]=str(lab/rel/(name+'.o'))
            elif a==str(rel/(name+'.c')):
                args[i]=str(lab/rel/(name+'.c'))
        subprocess.run(args,cwd=k,env=env,check=True)
        assert (lab/rel/(name+'.o')).stat().st_size>0
        print(soc,name,'ARM64 object compiled')
assert patches[0]==patches[1]
(here.parent/'qdma-g2-pon-owner-lab.patch').write_bytes(patches[0])
