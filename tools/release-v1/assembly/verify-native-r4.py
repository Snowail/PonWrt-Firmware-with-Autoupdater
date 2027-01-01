#!/usr/bin/env python3
"""Independent approved r4 native base + package inventory verification.
Never run imagebuilder make image and never make a claim about a device."""
import argparse,hashlib,json,gzip,lzma,re,subprocess
from pathlib import Path
from fitutil import fit_data
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(Path(p).read_text())
def call(*a):return subprocess.check_output(list(map(str,a)),text=True).strip()
p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('--soc',required=True,choices=['an7581','an7583']);p.add_argument('--ib',type=Path);p.add_argument('--device')
a=p.parse_args();b=a.base.resolve();i=(a.ib or b/'ib-check').resolve()
lock=read(Path(__file__).with_name('approved-r4.json'))[a.soc]; proof=b/'local-v6-base-proof.json'; assert sha(proof)==lock['proof'];v=read(proof)
assert v['schema']=='ponwrt-graphite-v1-native-r4' and v['kind']=='local-wsl-preimage' and v['soc']==a.soc and v['no_final_device_image'] is True
assert v['kernel_source_sha']=='a3b2f066d88df1c36e398c60d4e8ea3d380c5c73'
assert v['pbs_pin']=='c2dec6dfb81255ba739eec13f186573318316fb8' and v['pon_driver_pin']=='2f248394e62648800ef8d03ded623eb6d6059597'
assert v['kernel_abi']==lock['abi'] and v['kernel_image_sha256']==lock['kernel'] and v['btf_sha256']==lock['btf']
for fn,key in [('imagebuilder.tar.zst','ib_sha256'),('linux.config','config_sha256'),('all-kmod-abi.json','v6_module_abi_sha256'),('local-package-inventory.json','inventory_sha256'),('vmlinux.btf','btf_sha256'),('native-make-info.txt','actual_profile_info_sha256'),('source-digests.txt','source_digests_sha256')]:assert sha(b/fn)==v[key],fn
assert sha(b/'imagebuilder.tar.zst')==lock['ib']
subprocess.run(['sha256sum','--quiet','-c','sha256sums'],cwd=b,check=True)
m=read(b/'base.json');p=read(b/'base-profiles.json');q=v['native_profiles'];assert m['soc']==a.soc and m['commit']==v['pbs_pin'] and m['kernel_source']==v['kernel_source_sha'];assert set(q)==set(m['devices'])==set(p['profiles']) and len(q)==lock['profiles']
if a.device:assert a.device in q
raw=(b/'native-make-info.txt').read_text(); default=re.search(r'(?m)^Default Packages: (.*)$',raw);assert default and set(default[1].split())==set(p['default_packages'])
cur=None;actual={}
for l in raw.splitlines():
 if m:=re.fullmatch(r'([A-Za-z0-9_-]+):',l):cur=m[1]
 elif cur and l.startswith('    Packages:'):actual[cur]=l.partition(':')[2].split()
assert all(set(actual[n])==set(p['profiles'][n]['device_packages']) for n in q)
kdir,=i.glob(f'build_dir/target-*/linux-airoha_{a.soc}')
assert sha(kdir/'Image')==lock['kernel'] and (b/'vmlinux.btf').read_bytes() in (kdir/'Image').read_bytes()
linux,=kdir.glob('linux-6.18.*');assert sha(linux/'.config')==v['config_sha256']
cfg=(linux/'.config').read_text();assert 'CONFIG_DEBUG_INFO_BTF=y\n' in cfg
for c in ('USB_RTL8152','USB_NET_AX88179_178A','USB_NET_AX8817X','SMB_SERVER'):assert f'CONFIG_{c}=m\n' in cfg,c
assert f'CONFIG_NR_CPUS={4 if a.soc=="an7581" else 2}\n' in cfg
assert 'CONFIG_TARGET_airoha_'+a.soc+'=y' in (i/'.config').read_text()
for n,r in q.items():
 ki=kdir/r['kernel_intermediate_filename'];di=kdir/r['dtb_filename'];assert ki.parent==di.parent==kdir
 assert sha(ki)==r['kernel_intermediate_sha256'] and ki.stat().st_size==r['kernel_intermediate_bytes']
 assert sha(di)==r['dtb_sha256'] and di.stat().st_size==r['dtb_bytes']
 assert call('fdtget',di,'/','model')==r['dtb_model'] and call('fdtget',di,'/','compatible').split()==r['dtb_compatible']
 if r['compression']=='gzip':data=gzip.decompress(ki.read_bytes())
 else:
  assert n=='nokia_xg-040g-mf' and a.soc=='an7583' and ki.stat().st_size<=8192*1024
  names=call('fdtget','-l',ki,'/images').splitlines();assert len(names)==2
  assert call('fdtget',ki,'/images/'+names[0],'type')=='kernel' and call('fdtget',ki,'/images/'+names[0],'compression')=='lzma'
  assert call('fdtget',ki,'/images/'+names[1],'type')=='flat_dt' and hashlib.sha256(fit_data(ki,'/images/'+names[1])).hexdigest()==sha(di)
  data=lzma.decompress(fit_data(ki,'/images/'+names[0]))
 assert hashlib.sha256(data).hexdigest()==r['decompressed_sha256']==lock['kernel'],n
if a.soc=='an7583':
 for n,r in v['native_boot_inputs'].items():
  x=i/'staging_dir/target-aarch64_cortex-a53_musl/image'/n;assert sha(x)==r['sha256'] and x.stat().st_size==r['bytes']
rows=read(b/'local-package-inventory.json');assert len(rows)==lock['packages'] and sum(n.startswith('kmod-') for n in rows)==lock['kmods']
assert {x['filename'] for x in rows.values()}=={x.name for x in (i/'packages').glob('*.apk')}
assert rows['kernel']['version']==lock['abi'];assert 'tc-tiny' in rows and 'r8152-firmware' in rows
usb=['kmod-usb-net-rtl8152','kmod-usb-net-asix-ax88179','kmod-usb-net-asix','kmod-net-selftests','kmod-mdio-devres','kmod-phy-ax88796b','kmod-phylink']
assert all(x in rows for x in usb);assert {n for n in rows if n.startswith('kmod-')}==set(read(b/'all-kmod-abi.json')['kmods'])
keys=i/'keys';assert {x.name:sha(x) for x in keys.glob('*.pem')}=={x.name:sha(x) for x in (b/'ib-check/keys').glob('*.pem')}
for x in keys.glob('*.pem'):subprocess.run(['openssl','pkey','-pubin','-in',str(x),'-noout'],check=True)
ap=i/'staging_dir/host/bin/apk'
for n,r in rows.items():
 x=i/'packages'/r['filename'];assert x.is_file() and not x.is_symlink() and sha(x)==r['sha256'] and x.stat().st_size==r['bytes'],n
 d=read_json=json.loads(subprocess.check_output([str(ap),'adbdump','--format','json',str(x)]))['info']
 assert all(d.get(k,[])==r[k] for k in ('version','arch','depends','provides')) and d['name']==n,n
 if n.startswith('kmod-'):assert 'kernel='+lock['abi'] in d['depends'],n
 assert not any(x.startswith('kernel=') and x!='kernel='+lock['abi'] for x in d.get('depends',[])),n
 subprocess.run([str(ap),'--keys-dir',str(keys),'verify',str(x)],check=True,stdout=subprocess.DEVNULL)
assert set((b/'packages.txt').read_text().split())==set(re.findall(r'(?m)^CONFIG_PACKAGE_(.+)=y$',(i/'.config').read_text()))
assert not any(x.is_file() for x in (i/'bin').rglob('*sysupgrade*'))
print('PASS pinned native',a.soc,len(q),'profiles',len(rows),'signed packages',lock['kmods'],'kmods',lock['abi'])
