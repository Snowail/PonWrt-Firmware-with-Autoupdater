#!/usr/bin/env python3
"""Compile touched actual ARM64 r4 sources in temp trees; no base writes."""
from pathlib import Path
import hashlib, os, re, shlex, subprocess, tempfile, sys
here=Path(__file__).resolve().parent
q=Path.home()/'ponwrt'
host=q/'v08-kernel-953-skyhigh/src'
native={
'an7581':host/'build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7581/linux-6.18.67',
'an7583':q/'v092-kernel-matrix/an7583-src/build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7583/linux-6.18.67'}
env=os.environ.copy()
env['PATH']=':'.join([str(host/'staging_dir/host/bin'),str(q/'v6-xgpon/local-deps/bin'),str(next((host/'staging_dir').glob('toolchain-*/bin'))),env['PATH']])
env['STAGING_DIR']=str(host/'staging_dir/target-aarch64_cortex-a53_musl')
observer='--observer' in sys.argv[1:]
patch=here.parent/('pppoe-bridge-l2b-observe.patch' if observer else 'pppoe-bridge-software-lab.patch')
generator=here/('make-observer.py' if observer else 'make-patch.py')
source_files=re.findall(r'^--- a/(.*)$',patch.read_text(),re.M)
new_files=re.findall(r'^\+\+\+ b/(.*)$',patch.read_text(),re.M)
patches=[]
with tempfile.TemporaryDirectory(prefix='pppoe-bridge-') as tmp:
    for soc,k in native.items():
        lab=Path(tmp)/soc
        for path in source_files:
            f=lab/path
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes((k/path).read_bytes())
        for path in new_files:
            (lab/path).parent.mkdir(parents=True,exist_ok=True)
        # Required quoted driver and bridge includes. Copy only tiny headers.
        for subdir in ('drivers/net/ethernet/airoha','drivers/net/ethernet','net/bridge'):
            for p in (k/subdir).glob('*.h'):
                (lab/subdir).mkdir(parents=True,exist_ok=True)
                (lab/subdir/p.name).write_bytes(p.read_bytes())
        (lab/'drivers/net/ethernet/mediatek').symlink_to(k/'drivers/net/ethernet/mediatek',target_is_directory=True)
        p=subprocess.check_output(['python3',str(generator),str(k)])
        patches.append(p)
        local=lab/'candidate.patch';local.write_bytes(p)
        subprocess.run(['patch','-p1','--fuzz=0','-i',str(local)],cwd=lab,check=True)
        for name in source_files:
            rel=Path(name)
            if rel.suffix!='.c':
                continue
            saved=(k/rel.parent/('.'+rel.stem+'.o.cmd')).read_text().splitlines()[0].split(' := ',1)[1]
            args=shlex.split(saved)
            args.insert(2,'-I'+str(lab/'include'))
            for i,a in enumerate(args):
                if a.startswith('-Wp,-MMD,'):
                    args[i]='-Wp,-MMD,'+str(lab/rel.parent/('.'+rel.stem+'.o.d'))
                elif a==str(rel.with_suffix('.o')):
                    args[i]=str(lab/rel.with_suffix('.o'))
                elif a==str(rel):
                    args[i]=str(lab/rel)
            subprocess.run(args,cwd=k,env=env,check=True)
            obj=lab/rel.with_suffix('.o')
            assert obj.stat().st_size>0
            print(soc,rel.stem,'ARM64 object compiled',hashlib.sha256(obj.read_bytes()).hexdigest()[:16])
assert patches[0]==patches[1]==patch.read_bytes(), 'different candidate across targets'
