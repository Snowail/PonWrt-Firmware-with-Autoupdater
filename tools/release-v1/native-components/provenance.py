#!/usr/bin/env python3
"""Source-built native additions, exact signed receipt, no machine-specific key.
Fresh ImageBuilder receipts are checked against its authenticated artifact.
Explicit reuse bundles require the independently approved receipt SHA256."""
import argparse,hashlib,json,shutil,subprocess,tempfile,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
LOCK={
 'airoha-ponctl':('0.2.0-r2','aarch64_cortex-a53',{'kmod-airoha-xpon','libc'}),
 'airoha-pond':('0.3.0-r4','aarch64_cortex-a53',{'ip-full','kmod-airoha-xpon','libc'}),
 'luci-app-pon':('0.1.0-r4','aarch64_cortex-a53',{'airoha-ponctl','airoha-pond','jshn','jsonfilter','libc','luci-base','mtd','nand-utils','ubi-utils'}),
 'luci-i18n-pon-zh-cn':('26.272.21110~cce9d75-r1','noarch',{'libc','luci-app-pon'}),
 'omcproxy':('2026.10.28~5f4dbd73-r1','aarch64_cortex-a53',{'libc','libubox20261127','libubus20261123'}),
 'ponwrt-vlan-probe':('1.0.0-r1','aarch64_cortex-a53',{'libc','libgcc1'}),
}
PON_MENU={
 'usr/share/luci/menu.d/luci-app-pon.json':'a62381166a8f25e840a45cb49e349eae75ab86b74bbd19a35acff185219a28d2',
 'usr/share/rpcd/acl.d/luci-app-pon.json':'3d7580e1c37116932718566604043c10612ca87262cb97c8db68357d6805e0eb',
 'www/luci-static/resources/view/pon/config.js':'d1dd66e71340d1731937f4164eba0a44eb277a65d74723217cab3a04a59bb71d',
 'www/luci-static/resources/view/pon/hardware.js':'e85d3bbc978cbe4fb99dd469a3fbc96baca331674f30ddfb956335c5f4a02dbe',
 'www/luci-static/resources/view/pon/diagnostics.js':'43b23b451b237c8fec4f094c88822c7929b79217e6a7eaf0d0167c8c328e106b',
 'www/luci-static/resources/view/pon/status.js':'ef64dd9ad00740a93543e98a0a2fe0f5bb53ab40cfef4499322e13e3ad7f4370',
}
OMCPROXY_RECIPE='eab7e8e694e65ae000a0d8ebbb9e912f749dd9e73a3fd9cb976215e1106e9f7c'
OMCPROXY_SOURCE='f5b7d4d33afff3b43067c0793f9a79674b26628b378d89773cde63eaff0f3d6f'
BASE_COMMIT='c2dec6dfb81255ba739eec13f186573318316fb8'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def encoded(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def files(d):return {'/'.join(filter(None,[r.get('name',''),f['name']])):f for r in d['paths'] for f in r.get('files',[])}
def dump(apk,path):
 return json.loads(subprocess.check_output([apk,'adbdump','--format','json',path]))
def verify_apk(apk,path,keys,name):
 assert path.is_file() and not path.is_symlink()
 subprocess.run([apk,'--keys-dir',keys.resolve(),'verify',path.resolve()],check=True)
 d=dump(apk,path);i=d['info'];v,a,deps=LOCK[name]
 assert (i['name'],i['version'],i['arch'])==(name,v,a) and set(i['depends'])==deps,(name,i)
 payload=files(d)
 if name in ('airoha-ponctl','airoha-pond'):
  marker='usr/share/ponwrt/pon-auth-mode-'+('control' if name=='airoha-ponctl' else 'daemon')+'-v1'
  assert payload[marker]['hash']==hashlib.sha256(b'1\n').hexdigest() and payload[marker]['acl']['mode']==0o644
 if name=='luci-app-pon':assert {x:payload[x]['hash'] for x in PON_MENU}==PON_MENU
 if name=='ponwrt-vlan-probe':
  assert set(payload)<={'usr/libexec/ponwrt-vlan-probe','lib/apk/packages/ponwrt-vlan-probe.list'}
  assert 'usr/libexec/ponwrt-vlan-probe' in payload
  assert not any(x.startswith(('etc/init.d/','etc/uci-defaults/')) for x in payload)
 for row in d['paths']:
  for ent in [row,*row.get('files',[])]:
   acl=ent['acl'];assert acl['user']==acl['group']=='root',(name,ent)
   if ent.get('target'):
    assert name=='airoha-pond' and row.get('name')=='usr/bin' and ent['name']=='pondctl' and ent['target']=='00a02f7573722f7362696e2f6169726f68612d706f6e64' and acl['mode']==0o777
   else:assert not acl['mode']&0o022,(name,ent)
 return {'version':v,'arch':a,'sha256':sha(path),'adb_sha256':hashlib.sha256(encoded(d)).hexdigest(),'payload':{x:e['hash'] for x,e in payload.items() if e.get('hash')}}
def source_spec():
 pin=REPO/'tools/release-v1/pon-userspace/inputs.json'
 return {'base':BASE_COMMIT,'pon_delta_sha256':sha(pin),'omcproxy_recipe_sha256':OMCPROXY_RECIPE,
         'omcproxy_source_sha256':OMCPROXY_SOURCE,
         'vlan_probe_source_sha256':sha(REPO/'tools/vlan-probe/probe.c'),
         'vlan_probe_recipe_sha256':sha(REPO/'package/ponwrt-vlan-probe/Makefile')}
def git(path):return subprocess.check_output(['git','-C',path,'rev-parse','HEAD'],text=True).strip()
def collect(source,out,soc,bundle=False):
 source,out=source.resolve(),out.resolve()
 assert git(source)==BASE_COMMIT
 feed=source/'feeds/pon_userspace';delta=json.loads((REPO/'tools/release-v1/pon-userspace/inputs.json').read_text())
 assert git(feed)==delta['commit']
 for f,expected in delta['files'].items():
  path=feed/f;assert path.is_file() and not path.is_symlink() and sha(path)==expected['after'],f
 assert sha(source/'package/network/services/omcproxy/Makefile')==OMCPROXY_RECIPE
 assert sha(source/'dl/omcproxy-2026.10.28~5f4dbd73.tar.zst')==OMCPROXY_SOURCE
 for f,w in [('probe.c',REPO/'tools/vlan-probe/probe.c'),('Makefile',REPO/'package/ponwrt-vlan-probe/Makefile')]:
  assert sha(source/'package/ponwrt-vlan-probe'/f)==sha(w)
 apk=source/'staging_dir/host/bin/apk';key=source/'public-key.pem'
 records={}
 with tempfile.TemporaryDirectory() as td:
  keys=Path(td);shutil.copyfile(key,keys/key.name)
  if bundle:
   out.mkdir(parents=True,exist_ok=False)
   (out/'keys').mkdir();shutil.copyfile(key,out/'keys'/key.name)
   (out/'packages').mkdir()
  for n,(v,_,__) in LOCK.items():
   items=[*list((source/'bin/packages').glob('*/**/'+n+'-'+v+'.apk')),*list((source/'bin/targets/airoha'/soc/'packages').glob(n+'-'+v+'.apk'))];items=list(dict.fromkeys(x.resolve() for x in items));assert len(items)==1,(n,items)
   path=items[0];records[n]=verify_apk(apk,path,keys,n)
   if bundle:shutil.copyfile(path,out/'packages'/path.name)
 result={'schema':1,'soc':soc,'source':source_spec(),'signing_key_sha256':sha(key),'packages':records}
 target=out/'native-components.json' if bundle else out
 assert not target.exists();target.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
 print('PASS native component source provenance',target)
def stage(base,ib,feed,receipt,soc,bundle=None,bundle_sha=None,check_only=False):
 base,ib,feed,receipt=map(Path,(base,ib,feed,receipt))
 p=(bundle/'native-components.json') if bundle else base/'native-components.json'
 assert p.is_file() and not p.is_symlink()
 if bundle:assert re.fullmatch('[0-9a-f]{64}',bundle_sha or '') and sha(p)==bundle_sha
 r=json.loads(p.read_text());assert (r['schema'],r['soc'],r['source'])==(1,soc,source_spec())
 assert set(r['packages'])==set(LOCK)
 keys=bundle/'keys' if bundle else ib/'keys'
 assert any(x.is_file() and not x.is_symlink() and sha(x)==r['signing_key_sha256'] for x in keys.iterdir())
 apk=ib/'staging_dir/host/bin/apk';selected={};verified={}
 # Complete all original signature/receipt comparisons before copying any APK.
 for n,(v,_,__) in LOCK.items():
  f=(bundle/'packages' if bundle else ib/'packages')/(n+'-'+v+'.apk')
  assert verify_apk(apk,f,keys,n)==r['packages'][n],n
  if bundle:assert not (feed/f.name).exists() and not (ib/'packages'/f.name).exists()
  verified[n]=f
 if check_only:
  print('PASS verified source and signed native component receipt, no staging writes');return
 for n,f in verified.items():
  v=LOCK[n][0]
  if bundle:
   dst=feed/f.name;shutil.copyfile(f,dst);assert sha(dst)==sha(f);f=dst
  selected[n]={'version':v,'archive':str(f.resolve()),'sha256':sha(f)}
 receipt.write_text(json.dumps({'source_receipt_sha256':sha(p),'source':r['source'],'packages':selected,'payloads':r['packages']},indent=2,sort_keys=True)+'\n')
 receipt.with_suffix('.cache.json').write_text(json.dumps({'source':r['source'],'payloads':{n:{'version':v['version'],'adb_sha256':v['adb_sha256']} for n,v in r['packages'].items()}},sort_keys=True,indent=2)+'\n')
 receipt.with_suffix('.pins').write_text(' '.join(n+'='+v for n,(v,_,__) in LOCK.items())+'\n')
 print('PASS source-proven native package signatures and exact payload receipt',receipt)
if __name__=='__main__':
 p=argparse.ArgumentParser();s=p.add_subparsers(dest='mode',required=True)
 c=s.add_parser('collect');c.add_argument('source',type=Path);c.add_argument('output',type=Path);c.add_argument('soc',choices=['an7581','an7583']);c.add_argument('--bundle',action='store_true')
 t=s.add_parser('stage');t.add_argument('base',type=Path);t.add_argument('ib',type=Path);t.add_argument('feed',type=Path);t.add_argument('receipt',type=Path);t.add_argument('soc',choices=['an7581','an7583']);t.add_argument('--bundle',type=Path);t.add_argument('--bundle-sha');t.add_argument('--check-only',action='store_true')
 a=p.parse_args()
 if a.mode=='collect':collect(a.source,a.output,a.soc,a.bundle)
 else:stage(a.base,a.ib,a.feed,a.receipt,a.soc,a.bundle,a.bundle_sha,a.check_only)
