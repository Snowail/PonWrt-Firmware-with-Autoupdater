#!/usr/bin/env python3
"""V5 isolated SMB kernel-base gate; only exact upstream package closure."""
from pathlib import Path
import hashlib,json,re,sys,subprocess,tempfile,importlib.util
HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/'inputs.json').read_text())
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def config(p):
 out={}
 for line in Path(p).read_text().splitlines():
  m=re.fullmatch(r'CONFIG_([^ =]+)=(.*)',line)
  if m:out[m[1]]=m[2]
  else:
   m=re.fullmatch(r'# CONFIG_([^ =]+) is not set',line)
   if m:out[m[1]]='n'
 return out
def delta(a,b):
 return {k:[a.get(k,'n'),b.get(k,'n')] for k in sorted(set(a)|set(b)) if a.get(k,'n')!=b.get(k,'n')}
def allowed_package(k):
 return k in {'PACKAGE_kmod-'+n for n in LOCK['dependencies']}
def check_openwrt(before,after,src,out):
 for name,digest in LOCK['recipe_sha256'].items():
  assert sha(src/'package/kernel/linux/modules'/name)==digest,('recipe changed',name)
 # Exact disabled→selected change. All board-specific device package strings,
 # kernel config, driver pin and userspace package choices remain invariant.
 a,b=config(before),config(after);d=delta(a,b)
 assert b.get('PACKAGE_kmod-fs-ksmbd')=='y' and a.get('PACKAGE_kmod-fs-ksmbd','n')!='y'
 assert all(allowed_package(k) and v[0] in ('n','m') and v[1]=='y' for k,v in d.items()),d
 out.write_text(json.dumps(d,indent=2,sort_keys=True)+'\n')
 print('PASS exact pre-compile config delta (only ksmbd dependency closure)',json.dumps(d,sort_keys=True),flush=True)
def check_kernel(path):
 old=HERE/'baseline-an7581.config';assert sha(old)==LOCK['baseline_config_sha256']
 a,b=config(old),config(path);d=delta(a,b)
 assert b['SMB_SERVER']=='m' and b.get('CIFS','n')=='n'
 for n in ('SMB_SERVER_SMBDIRECT','SMB_SERVER_KERBEROS5','SMB_SERVER_CHECK_CAP_NET_ADMIN'):assert b.get(n,'n')=='n',n
 # Kconfig can introduce dependent implementation symbols. Reject unrelated
 # drivers, BPF, networking, PON/NPU config drift and any prior enabled loss.
 allowed=('SMB','CIFS_','CRYPTO_','NLS_','NETFS','FSCACHE','ASN1','OID_REGISTRY','UCS2','UNICODE','CRC32','XXHASH','KEYS','FS_POSIX_ACL','EXPORTFS')
 for k,v in d.items():
  assert any(k.startswith(p) for p in allowed),(k,v)
  assert not(v[0] in ('y','m') and v[1]=='n'),(k,v)
 for k in ('DEBUG_INFO_BTF','DEBUG_INFO_BTF_MODULES','BPF','CGROUP_BPF','BPF_SYSCALL','NETKIT','XDP_SOCKETS'):assert b.get(k)=='y',k
 return d
def pkginfo(apk,p):return json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(p)]))
def verify_base(base,apk,config_delta):
 base,apk=Path(base),Path(apk)
 proof=json.loads((base/'dae-kernel-proof.json').read_text())
 assert proof['soc']=='an7581' and proof['pin']==LOCK['ponwrt_pin']
 assert proof['kernel_release']=='6.18.67' and proof['vermagic']!=LOCK['baseline_abi'].split('~')[1].split('-')[0]
 assert proof['config_sha256']==sha(base/'linux.config')
 kernel_delta=check_kernel(base/'linux.config')
 b=json.loads((base/'base.json').read_text());p=json.loads((base/'base-profiles.json').read_text())
 assert b['commit']==LOCK['ponwrt_pin'] and b['devices']==LOCK['profile_devices'] and b['soc']=='an7581'
 assert p['default_packages']==LOCK['default_packages'], 'default profile package declarations changed'
 assert {n:p['profiles'][n]['device_packages'] for n in b['devices']}==LOCK['device_packages'],'per-device choices changed'
 archive=base/'imagebuilder.tar.zst'
 with tempfile.TemporaryDirectory(prefix='ksmbd-ib-package-check-') as td:
  td=Path(td)
  subprocess.run(['tar','--zstd','-xf',str(archive),'-C',str(td),'--strip-components=2','--wildcards','*/packages/*.apk'],check=True)
  found={}
  for f in td.glob('*.apk'):
   if not f.name.startswith(('kernel-','kmod-','vmlinux-btf-builtin-')):continue
   data=pkginfo(apk,f);i=data['info'];n=i['name'];assert n not in found,n;found[n]=(i,data)
  abi=found['kernel'][0]['version']
  assert abi.startswith(proof['kernel_release']+'~'+proof['vermagic']+'-')
  assert abi!=LOCK['baseline_abi']
  for n,(i,data) in found.items():
   if n.startswith('kmod-'):assert 'kernel='+abi in i['depends'],(n,i['depends'])
  for n in LOCK['dependencies']:assert 'kmod-'+n in found,('missing SMB dependency',n)
  _,data=found['kmod-fs-ksmbd']
  paths=['/'.join(x for x in (row.get('name',''),f['name']) if x) for row in data['paths'] for f in row.get('files',[])]
  assert any(x.endswith('/ksmbd.ko') or x.endswith('/ksmbd.ko.zst') for x in paths),paths
  assert 'vmlinux-btf-builtin' in found
  allkmods=sorted(n for n in found if n.startswith('kmod-'))
 d={'schema':1,'pin':LOCK['ponwrt_pin'],'driver_pin':LOCK['pon_driver_pin'],'kernel_abi':abi,'baseline_abi':LOCK['baseline_abi'],'source_config_delta':json.loads(config_delta.read_text()),'linux_config_delta':kernel_delta,'imagebuilder_sha256':sha(archive),'config_sha256':sha(base/'linux.config'),'btf_sha256':proof['btf_sha256'],'profile_choices_identical':True,'all_kmods_same_new_abi':True,'kmods':allkmods,'ksmbd_module_path':next(x for x in paths if '/ksmbd.ko' in x)}
 (base/'ksmbd-kernel-proof.json').write_text(json.dumps(d,indent=2,sort_keys=True)+'\n')
 print('PASS new ksmbd ABI, module path, exact original profile/Wi-Fi selections and BTF proof',json.dumps(d,sort_keys=True),flush=True)
if __name__=='__main__':
 if sys.argv[1]=='--openwrt-config':check_openwrt(*map(Path,sys.argv[2:]))
 elif sys.argv[1]=='--base':verify_base(*map(Path,sys.argv[2:]))
 else:raise SystemExit('expected --openwrt-config or --base')
