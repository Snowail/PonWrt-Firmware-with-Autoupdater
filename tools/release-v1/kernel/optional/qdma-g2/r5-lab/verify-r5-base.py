#!/usr/bin/env python3
"""Verify a *new* MD experimental native r5 preimage against an independently
reviewed proof SHA. This never approves, builds, installs, or flashes."""
import argparse,gzip,hashlib,json,pathlib,re,subprocess
P=pathlib.Path
SOC='an7581'
DEVICE='nokia_xg-040g-md-ubi'
OLD=P.home()/'ponwrt/v1-native-kernel-prep/native-a3b2f066d88df1c36e398c60d4e8ea3d380c5c73-an7581'
def sha(p):
 with P(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def j(p):return json.loads(P(p).read_text())
def call(*a):return subprocess.check_output(list(map(str,a)),text=True).strip()
def main():
 p=argparse.ArgumentParser();p.add_argument('base',type=P);p.add_argument('source');p.add_argument('proof');p.add_argument('--ib',type=P);a=p.parse_args()
 assert re.fullmatch('[0-9a-f]{40}',a.source) and re.fullmatch('[0-9a-f]{64}',a.proof)
 b=a.base.resolve();i=(a.ib or b/'ib-check').resolve()
 old=j(OLD/'local-v6-base-proof.json');assert sha(OLD/'local-v6-base-proof.json')=='49e5e5599638718e7eb7e2433e99b8260f3702cbcfb4df6074c540d3e53dac76'
 f=b/'local-v6-base-proof.json';assert sha(f)==a.proof
 v=j(f)
 assert v['schema']=='ponwrt-graphite-md-lab-r5' and v['kind']=='local-wsl-preimage' and v['soc']==SOC
 assert v['no_final_device_image'] is True and v['lab_only'] is True and v['allowed_device']==DEVICE
 assert v['kernel_source_sha']==a.source and v['previous_base_proof_sha256']==sha(OLD/'local-v6-base-proof.json')
 assert v['pbs_pin']==old['pbs_pin'] and v['pon_driver_pin']==old['pon_driver_pin'] and v['feed_pins']==old['feed_pins']
 abi=v['kernel_abi'];assert re.fullmatch(r'6\.18\.67~[0-9a-f]{32}-r5',abi)
 assert abi!=old['kernel_abi']
 for fn,key in [('imagebuilder.tar.zst','ib_sha256'),('linux.config','config_sha256'),('all-kmod-abi.json','v6_module_abi_sha256'),('local-package-inventory.json','inventory_sha256'),('vmlinux.btf','btf_sha256'),('native-make-info.txt','actual_profile_info_sha256'),('source-digests.txt','source_digests_sha256')]:assert sha(b/fn)==v[key],fn
 subprocess.run(['sha256sum','--quiet','-c','sha256sums'],cwd=b,check=True)
 assert sha(b/'linux.config')==old['config_sha256']  # no Kconfig changes anticipated
 meta=j(b/'base.json');profiles=j(b/'base-profiles.json');q=v['native_profiles']
 assert meta['soc']==SOC and meta['commit']==v['pbs_pin'] and meta['kernel_source']==a.source
 assert set(q)==set(meta['devices'])==set(profiles['profiles'])==set(old['native_profiles'])
 k,=i.glob('build_dir/target-*/linux-airoha_'+SOC)
 assert sha(k/'Image')==v['kernel_image_sha256']!=old['kernel_image_sha256']
 assert (b/'vmlinux.btf').read_bytes() in (k/'Image').read_bytes()
 assert sha(k/'linux-6.18.67/.config')==v['config_sha256']
 assert 'CONFIG_DEBUG_INFO_BTF=y\n' in (b/'linux.config').read_text()
 assert 'CONFIG_TARGET_airoha_an7581=y\n' in (i/'.config').read_text()
 for n,r in q.items():
  ki=k/r['kernel_intermediate_filename'];dt=k/r['dtb_filename'];assert ki.parent==dt.parent==k
  assert sha(ki)==r['kernel_intermediate_sha256'] and ki.stat().st_size==r['kernel_intermediate_bytes']
  assert sha(dt)==r['dtb_sha256'] and dt.stat().st_size==r['dtb_bytes']
  assert call('fdtget',dt,'/','model')==r['dtb_model']
  assert call('fdtget',dt,'/','compatible').split()==r['dtb_compatible']
  assert r['compression']=='gzip' and hashlib.sha256(gzip.decompress(ki.read_bytes())).hexdigest()==v['kernel_image_sha256']==r['decompressed_sha256']
  olddt=old['native_profiles'][n]['dtb_sha256']
  if n!=DEVICE:assert sha(dt)==olddt,(n,'non-lab board DT changed')
  else:
   assert sha(dt)!=olddt and r['dtb_compatible'][0]=='nokia,xg-040g-md-ubi'
   node='/soc/ethernet@1fb50000'
   pp=call('fdtget','-p',dt,node).splitlines()
   assert {s for s in pp if s.startswith('graphite,lab-qdma')}=={'graphite,lab-qdma-g2-observe','graphite,lab-qdma-g2-pon-arm'}
   for s in ('graphite,lab-qdma-g2-observe','graphite,lab-qdma-g2-pon-arm'):
    assert call('fdtget','-t','bx',dt,node,s)=='',s
 rows=j(b/'local-package-inventory.json');prev=j(OLD/'local-package-inventory.json')
 assert set(rows)==set(prev) and len(rows)==v['packages_count']==365
 assert sum(n.startswith('kmod-') for n in rows)==v['kmods_count']==139
 assert {x['filename'] for x in rows.values()}=={x.name for x in (i/'packages').glob('*.apk')}
 assert rows['kernel']['version']==abi
 assert {n for n in rows if n.startswith('kmod-')}==set(j(b/'all-kmod-abi.json')['kmods'])
 assert j(b/'all-kmod-abi.json')['kernel']==abi
 keys=i/'keys';assert {x.name:sha(x) for x in keys.glob('*.pem')}=={x.name:sha(x) for x in (OLD/'ib-check/keys').glob('*.pem')}
 for x in keys.glob('*.pem'):subprocess.run(['openssl','pkey','-pubin','-in',str(x),'-noout'],check=True)
 apk=i/'staging_dir/host/bin/apk'
 for n,r in rows.items():
  x=i/'packages'/r['filename']
  assert x.is_file() and not x.is_symlink() and sha(x)==r['sha256'] and x.stat().st_size==r['bytes'],n
  d=json.loads(call(apk,'adbdump','--format','json',x))['info']
  assert all(d.get(z,[])==r[z] for z in ('version','arch','depends','provides')) and d['name']==n
  if n.startswith('kmod-'):
   assert 'kernel='+abi in d['depends'] and r['sha256']!=prev[n]['sha256'],n
  assert not any(z.startswith('kernel=') and z!='kernel='+abi for z in d.get('depends',[])),n
  subprocess.run([str(apk),'--keys-dir',str(keys),'verify',str(x)],check=True,stdout=subprocess.DEVNULL)
 assert set((b/'packages.txt').read_text().split())==set(re.findall(r'(?m)^CONFIG_PACKAGE_(.+)=y$',(i/'.config').read_text()))
 assert not any(x.is_file() for x in (i/'bin').rglob('*sysupgrade*'))
 print('PASS fresh MD-lab r5 native proof, exact signed complete kmod closure and only board DT opt-in; do not publish')
if __name__=='__main__':main()
