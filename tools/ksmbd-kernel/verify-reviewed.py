#!/usr/bin/env python3
"""Read-only exact reviewed SMB kernel proof and final-image dependency gate.

reviewed-base.json is intentionally absent until the independently built
artifact is byte-verified. Old bases and guessed kernel ABI values fail.
"""
import argparse,hashlib,importlib.util,json,re,subprocess
from pathlib import Path
here=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('gate',here/'verify.py');gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
def sha(p): return gate.sha(p)
def read(p): return json.loads(p.read_text())
parser=argparse.ArgumentParser();parser.add_argument('base',type=Path);parser.add_argument('reviewed',type=Path);parser.add_argument('--image',nargs=3,type=Path,metavar=('IB','ROOTFS','MANIFEST'));a=parser.parse_args()
r=read(a.reviewed);p=read(a.base/'ksmbd-kernel-proof.json');d=read(a.base/'dae-kernel-proof.json');b=read(a.base/'base.json')
assert r['schema']==p['schema']==d['schema']==1 and b['soc']==d['soc']==r['soc']=='an7581'
assert r['name']=='v5-ksmbd-imagebuilder-an7581' and min(r[x] for x in ('run_id','job_id','artifact_id','size_in_bytes'))>0
assert re.fullmatch('[a-f0-9]{40}',r['head_sha']) and re.fullmatch('[a-f0-9]{64}',r['archive_sha256'])
assert p['pin']==d['pin']==b['commit']==gate.LOCK['ponwrt_pin'] and p['driver_pin']==gate.LOCK['pon_driver_pin']
assert p['kernel_abi']==r['kernel_abi'] and p['kernel_abi'].startswith(d['kernel_release']+'~'+d['vermagic']+'-') and p['kernel_abi']!=gate.LOCK['baseline_abi']==p['baseline_abi']
for f,key in (('ksmbd-kernel-proof.json','proof_sha256'),('linux.config','config_sha256'),('vmlinux.btf','btf_sha256'),('imagebuilder.tar.zst','imagebuilder_sha256')):
 assert sha(a.base/f)==r[key],(f,'reviewed byte digest')
 if key in p:assert p[key]==r[key]
assert d['config_sha256']==p['config_sha256'] and d['btf_sha256']==p['btf_sha256']
assert p['linux_config_delta']==gate.check_kernel(a.base/'linux.config')
assert p['profile_choices_identical'] is True and p['all_kmods_same_new_abi'] is True
assert b['devices']==gate.LOCK['profile_devices'] and 'nokia_xg-040g-md-ubi' in b['devices']
assert all(gate.allowed_package(k) and v[0] in ('n','m') and v[1]=='y' for k,v in p['source_config_delta'].items()) and p['source_config_delta']['PACKAGE_kmod-fs-ksmbd'][1]=='y'
assert 'kmod-fs-ksmbd' in p['kmods']
print('PASS exact reviewed new SMB base proof; original PON pin, BTF/config, all 15 profiles, '+p['kernel_abi'])
if a.image:
 ib,root,manifest=a.image;apk=ib/'staging_dir/host/bin/apk';rows=dict(l.split(' - ',1) for l in manifest.read_text().splitlines())
 assert rows['kernel']==p['kernel_abi'];seen=set()
 def walk(name):
  if name in seen:return
  seen.add(name);assert name in rows and name in p['kmods'],name
  files=list((ib/'packages').glob(name+'-'+rows[name]+'.apk'));assert len(files)==1,(name,files)
  m=gate.pkginfo(apk,files[0]);i=m['info'];assert i['name']==name and 'kernel='+rows['kernel'] in i['depends'],name
  if name=='kmod-fs-ksmbd':
   path=p['ksmbd_module_path'];fids=[f for directory in m['paths'] for f in directory.get('files',[]) if (directory.get('name','')+'/'+f['name']).lstrip('/')==path]
   assert len(fids)==1 and sha(root/path)==fids[0]['hash'],path
  for dep in i['depends']:
   k=re.split('[<>=~]',dep)[0]
   if k.startswith('kmod-'):walk(k)
 walk('kmod-fs-ksmbd')
 for n in ('ksmbd-server','vsftpd'):assert n in rows,n
 print('PASS final installed ksmbd module bytes and transitive ABI closure:',len(seen),'packages')
