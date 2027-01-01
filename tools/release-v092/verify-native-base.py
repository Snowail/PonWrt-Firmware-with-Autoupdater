#!/usr/bin/env python3
"""Verify pinned local PonWrt 0.9 r2 target-specific native base/installed modules."""
import argparse,hashlib,json,re,subprocess,tempfile,gzip,lzma
from fitutil import fit_data
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('--proof-sha256',required=True);p.add_argument('--ib',type=Path,required=True);p.add_argument('--image',nargs=2,type=Path,metavar=('ROOTFS','MANIFEST'));a=p.parse_args()
b=a.base.resolve();ib=a.ib.resolve()
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def js(p):return json.loads(p.read_text())
def run(*args):return subprocess.check_output([str(x) for x in args],text=True).strip()
def dump(p):return json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(p)]))
def config(p):
 d={}
 for line in p.read_text().splitlines():
  if m:=re.fullmatch(r'CONFIG_(\w+)=(.*)',line):d[m[1]]=m[2]
  elif m:=re.fullmatch(r'# CONFIG_(\w+) is not set',line):d[m[1]]='n'
 return d
proof=b/'local-v6-base-proof.json';assert sha(proof)==a.proof_sha256
v=js(proof);abi=v['kernel_abi'];d=js(b/'dae-kernel-proof.json');soc=v['soc'];assert soc in ('an7581','an7583')
assert v['schema']=='ponwrt-v6-local-base-v1' and v['kind']=='local-wsl-preimage'
# Exact native base digest pins the complete original provenance, including source identity.
assert a.proof_sha256=={'an7581':'bf618b63a3f02939cea7264a25c4cf882b1c8a567d6450ff184a1ca2a033c4ad','an7583':'19d1c66a671b4bdca38b6de1de5529b06ebf30904956cd80607c61a2839fdf06'}[soc]
assert v['pbs_pin']=='c2dec6dfb81255ba739eec13f186573318316fb8' and v['pon_driver_pin']=='2f248394e62648800ef8d03ded623eb6d6059597'
assert v['recovery_nonbypassable_gate']=='disabled-retention-unproven' and v['no_final_device_image'] is True
assert d['soc']==soc and abi==d['kernel_release']+'~'+d['vermagic']+'-r2'
assert re.fullmatch(r'6\.18\.67~[0-9a-f]{32}-r2',abi)
if soc=='an7581':
 assert abi=='6.18.67~a7ba5e8c1427561d4cc57a3e3f936705-r2'
 assert sha(b/'linux.config')=='d34b08db79408520b3ad218be781e6c007a1752f5ab230a8e3ab72f16f3b84d0'
 assert v['kernel_image_sha256']=='b9e146067968c69ed8a6e72e2b25c2c10090579d24935cbc49e5acafd554b609'
else:
 assert abi=='6.18.67~16385a62b0a7ce9e9ac0faa64e1155b0-r2'
 assert v['kernel_image_sha256']=='f9318151cce650a76abaf2df0de9ca80812c13c222a254bde17cb4e366b6ee0d'
 overlay=js(b/'paged-bosa-overlay.json')
 assert sha(b/'paged-bosa-overlay.json')==v['native_paged_bosa_packaging_overlay_sha256'] and overlay==v['native_paged_bosa_packaging_overlay']
 assert sha(b/'paged-bosa-package-overlay.diff')==overlay['diff_sha256'] and overlay['pin']==v['pon_driver_pin']
 diff=(b/'paged-bosa-package-overlay.diff').read_text().splitlines()
 assert [l for l in diff if l.startswith('-') and not l.startswith('---')]==['-  DEPENDS:=@TARGET_airoha_an7581 +kmod-airoha-pon-frontend']
 assert [l for l in diff if l.startswith('+') and not l.startswith('+++')]==['+  DEPENDS:=@(TARGET_airoha_an7581||TARGET_airoha_an7583) +kmod-airoha-pon-frontend']
 assert overlay['unchanged_image_sha256']==v['kernel_image_sha256'] and overlay['unchanged_btf_sha256']==v['btf_sha256'] and overlay['unchanged_module_symvers_sha256']==v['module_symvers_sha256'] and overlay['unchanged_abi']==abi
 assert overlay['compiled_native_module_vermagic']=='6.18.67 SMP mod_unload aarch64'

for fn,k in [('imagebuilder.tar.zst','ib_sha256'),('linux.config','config_sha256'),('all-kmod-abi.json','v6_module_abi_sha256'),('source-digests.txt','v6_source_digests_sha256'),('vmlinux.btf','btf_sha256'),('local-package-inventory.json','inventory_sha256'),('native-make-info.txt','actual_profile_info_sha256')]:assert sha(b/fn)==v[k],fn
assert v['config_sha256']==d['config_sha256'] and v['btf_sha256']==d['btf_sha256'] and v['kernel_image_sha256']==d['normal_image_sha256']
base=js(b/'base.json');profiles=js(b/'base-profiles.json')
assert base['soc']==soc and base['commit']==v['pbs_pin'] and base['kernel_source']==v['kernel_source_sha']
q=v['native_profiles'];assert set(q)==set(base['devices'])==set(profiles['profiles']);assert len(q)==(15 if soc=='an7581' else 4)
raw=(b/'native-make-info.txt').read_text();defaults=re.search(r'(?m)^Default Packages: (.*)$',raw);assert defaults
assert set(defaults[1].split())==set(profiles['default_packages'])
cur=None;actual_profiles={}
for line in raw.splitlines():
 if m:=re.fullmatch(r'([A-Za-z0-9_-]+):',line):cur=m[1]
 elif cur and line.startswith('    Packages:'):actual_profiles[cur]=line.partition(':')[2].split()
assert all(set(actual_profiles[n])==set(profiles['profiles'][n]['device_packages']) for n in q)
assert profiles['linux_kernel']['version']==d['kernel_release']
kdir,=ib.glob(f'build_dir/target-*/linux-airoha_{soc}')
assert sha(kdir/'Image')==v['kernel_image_sha256']
linux,=kdir.glob('linux-6.18.*');assert sha(linux/'.config')==v['config_sha256']
assert (b/'vmlinux.btf').read_bytes() in (kdir/'Image').read_bytes()
after=config(b/'linux.config')
assert after['SMB_SERVER']=='m' and after.get('CIFS','n')=='n' and after['DEBUG_INFO_BTF']=='y'
assert after['NR_CPUS']==('4' if soc=='an7581' else '2')
assert after['NET_AIROHA']=='y' and after['PCS_AIROHA_'+soc.upper()]=='y'
assert after.get('NET_AIROHA_SOC_WED','n')==('y' if soc=='an7581' else 'n')
for n,r in q.items():
 assert r['name']==n
 ki=kdir/r['kernel_intermediate_filename'];di=kdir/r['dtb_filename'];assert ki.parent==kdir and di.parent==kdir
 assert sha(ki)==r['kernel_intermediate_sha256'] and ki.stat().st_size==r['kernel_intermediate_bytes']
 assert sha(di)==r['dtb_sha256'] and di.stat().st_size==r['dtb_bytes']
 assert run('fdtget',di,'/','model')==r['dtb_model'] and run('fdtget',di,'/','compatible').split()==r['dtb_compatible']
 assert any(x in r['dtb_compatible'] for x in (f'airoha,{soc}', 'airoha,en7581' if soc=='an7581' else 'airoha,en7583'))
 if r['compression']=='gzip':
  assert n!='nokia_xg-040g-mf'
  rawsha=hashlib.sha256(gzip.decompress(ki.read_bytes())).hexdigest()
 elif r['compression']=='fit-lzma':
  assert soc=='an7583' and n=='nokia_xg-040g-mf' and ki.stat().st_size<=8192*1024
  names=run('fdtget','-l',ki,'/images').splitlines()
  assert len(names)==2
  assert run('fdtget',ki,'/images/'+names[0],'type')=='kernel' and run('fdtget',ki,'/images/'+names[0],'compression')=='lzma'
  assert run('fdtget',ki,'/images/'+names[1],'type')=='flat_dt'
  compressed=fit_data(ki,'/images/'+names[0]);embedded=fit_data(ki,'/images/'+names[1])
  assert hashlib.sha256(embedded).hexdigest()==sha(di);rawsha=hashlib.sha256(lzma.decompress(compressed)).hexdigest()
 else:raise AssertionError(r['compression'])
 assert rawsha==v['kernel_image_sha256']==r['decompressed_sha256'],n
if soc=='an7583':
 expected={'an7583-bl2.bin','an7583-bl31.lzma','an7583_nokia_xg-040g-mf-u-boot.lzma','an7583_nokia_xg-040g-mf-u-boot.dtb'}
 assert set(v['native_boot_inputs'])==expected
 for n,r in v['native_boot_inputs'].items():
  f=ib/'staging_dir/target-aarch64_cortex-a53_musl/image'/n
  assert sha(f)==r['sha256'] and f.stat().st_size==r['bytes']
print('PASS exact native profile kernels/DTBs/compression',soc,len(q),abi)
apk=ib/'staging_dir/host/bin/apk';rows=js(b/'local-package-inventory.json')
assert len(rows)==v['packages_count'] and sum(n.startswith('kmod-') for n in rows)==v['kmods_count']
if soc=='an7583':assert rows['kmod-airoha-paged-bosa']==overlay['added_native_package'] and 'kernel='+abi in rows['kmod-airoha-paged-bosa']['depends']
if soc=='an7581':assert len(rows)==356 and v['kmods_count']==132
moduleproof=js(b/'all-kmod-abi.json');assert moduleproof['kernel']==abi and moduleproof['count']==v['kmods_count'] and moduleproof['kmods']=={n:r for n,r in rows.items() if n.startswith('kmod-')}
found={}
for f in (ib/'packages').glob('*.apk'):
 info=dump(f)['info'];name=info['name'];assert name not in found,name
 if name in rows:
  r=rows[name];assert r['filename']==f.name and r['sha256']==sha(f) and r['bytes']==f.stat().st_size and r['version']==info['version'] and r['arch']==info['arch'] and r['depends']==info.get('depends',[]) and r['provides']==info.get('provides',[]),name
 found[name]=f
 if name.startswith('kmod-'):assert 'kernel='+abi in info['depends'],name
assert set(rows)<=set(found)
assert rows['kernel']['version']==abi and all('kernel='+abi in r['depends'] for n,r in rows.items() if n.startswith('kmod-'))
assert rows['vmlinux-btf-builtin']['version']=='1-r1' and any(re.match(r'^vmlinux-btf(?:$|[=<>])',x) for x in rows['vmlinux-btf-builtin']['provides'])
if not a.image:
 assert set(found)==set(rows),'Unexpected package inserted before assembly'
 for f in found.values():subprocess.run([str(apk),'--keys-dir',str(ib/'keys'),'verify',str(f)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
seen=set()
def walk(n,manifest=None):
 if n in seen:return
 seen.add(n);assert n in rows and 'kernel='+abi in rows[n]['depends']
 if manifest:assert manifest[n]==rows[n]['version']
 for dep in rows[n]['depends']:
  k=re.split('[<>=~]',dep)[0]
  if k.startswith('kmod-'):walk(k,manifest)
walk('kmod-fs-ksmbd');assert len(seen)>=28
print('PASS target-specific signed APK closure and native package bytes',len(rows),v['kmods_count'],'SMB',len(seen))
if a.image:
 root,manifest=a.image
 actual=dict(l.split(' - ',1) for l in manifest.read_text().splitlines());assert actual['kernel']==abi
 seen.clear();walk('kmod-fs-ksmbd',actual)
 for n in ('ksmbd-server','vsftpd','kmod-airoha-xpon','kmod-airoha-pon-frontend','vmlinux-btf-builtin'):assert n in actual,n
 assert any(n in actual for n in ('kmod-airoha-en7572','kmod-airoha-paged-bosa'))
 count=0
 for n,version in actual.items():
  if not n.startswith('kmod-'):continue
  assert n in rows and version==rows[n]['version'],n
  for directory in dump(found[n])['paths']:
   for f in directory.get('files',[]):
    rel='/'.join(x for x in (directory.get('name',''),f['name']) if x)
    if re.search(r'\.ko(?:\.zst)?$',rel):
     assert sha(root/rel)==f['hash'],(n,rel);count+=1
 assert count>20
 print('PASS installed actual native module bytes and ABI',count,'modules; patched PON/frontends and SMB closure')
