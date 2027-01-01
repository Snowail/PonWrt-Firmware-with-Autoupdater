#!/usr/bin/env python3
"""Object-only exact r8+device-accounting compilation; source paths are never mutated."""
from pathlib import Path
import os, shlex, subprocess, tempfile, hashlib
here=Path(__file__).resolve().parent
q=Path.home()/'ponwrt'
host=q/'v08-kernel-953-skyhigh/src'
native={'an7581':host/'build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7581/linux-6.18.67',
'an7583':q/'v092-kernel-matrix/an7583-src/build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7583/linux-6.18.67'}
rel=Path('drivers/net/ethernet/airoha')
env=os.environ.copy()
env['PATH']=':'.join([str(host/'staging_dir/host/bin'),str(q/'v6-xgpon/local-deps/bin'),str(next((host/'staging_dir').glob('toolchain-*/bin'))),env['PATH']])
env['STAGING_DIR']=str(host/'staging_dir/target-aarch64_cortex-a53_musl')
r5=host/'target/linux/airoha/patches-6.18'
def apply(lab,p):
    subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(p)],cwd=lab,check=True)
def subset(p):
    # The non-driver fence hunks are already compiled in r5 and diagnostics
    # do not add or use its netfilter type API.
    return '--- a/drivers/net/ethernet/airoha/'+p.read_text().split('--- a/drivers/net/ethernet/airoha/',1)[1]
with tempfile.TemporaryDirectory(prefix='qdma-diag-objects-') as t:
    root=Path(t); pristine=None
    for soc,k in native.items():
        lab=root/soc
        (lab/rel).mkdir(parents=True)
        (lab/rel.parent/'mediatek').symlink_to(k/rel.parent/'mediatek',target_is_directory=True)
        for p in (k/rel.parent).glob('*.h'):
            (lab/rel.parent/p.name).write_bytes(p.read_bytes())
        for p in (k/rel).glob('*.[ch]'):
            (lab/rel/p.name).write_bytes(p.read_bytes())
        if soc=='an7583':
            for tag in ('z20','z21','z22'):
                apply(lab,next(r5.glob('999-'+tag+'-*.patch')))
            fence=lab/'fence-driver.patch'; fence.write_text(subset(next(r5.glob('999-z23-*.patch'))))
            apply(lab,fence)
            apply(lab,next(r5.glob('999-z24-*.patch')))
            apply(lab,next(r5.glob('999-z25-*.patch')))
            apply(lab,next(r5.glob('999-z26-*.patch')))
        source={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (lab/rel).glob('*.[ch]')}
        if pristine is None: pristine=source
        else: assert source==pristine, (soc,[name for name,digest in source.items() if digest!=pristine.get(name)])
        # Regenerator must produce exact committed patch from both baselines.
        gen=lab/'generated.patch'
        subprocess.run(['python3',str(here/'make-pon-device-accounting.py'),str(lab),str(gen)],check=True)
        patch=here.parent/'qdma-g2-device-accounting-candidate.patch'
        assert gen.read_bytes()==patch.read_bytes()
        apply(lab,patch)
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
            print(soc,name,'ARM64 object compiled',flush=True)
print('same r8 driver baseline and exact device-accounting regeneration on both targets')
