#!/usr/bin/env python3
"""Reproduce native firewall4 r3 from reviewed r2 source+APK, no SDK mutation."""
import argparse,hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
OLD='2026.11.08~3722eadc-r2';NEW='2026.11.08~3722eadc-r3'
ARCH='aarch64_cortex-a53';NAME='firewall4'
BASE_APKS={'78edd713ac6255afda00b249cec1de2edb56f43d7ec2ae03573809b00f53f0c3','d2223fc5d060403ef95da63af483c8df6307e154a934d04353fbd2e16c020856'}
SOURCE='a95c6cfe419c7d4e22bda5608aa6e46c67dadc9c7096879702d614cc498759d0'
RECIPE='4ada761909a4c723036f6d04ce5eb668a328d55f28ef85eeeb8fed1a88ec0ecd'
PATCHES={'001-add-bridge-flowtable-support.patch':'e7ebb18f6ec51aa9230f2502620a62b43e200050e26de75c7143ae26410179a8','001-firewall4-add-support-for-fullcone-nat.patch':'abdbf8cd38e10e0cbbfc7a4656918fb93fa88e4da422ceb06ce08615c9004da4'}
CHANGED={'sbin/fw4','usr/share/firewall4/main.uc','usr/share/firewall4/templates/ruleset.uc'}
APPROVED_PUBS={'c14247b063c951c23d8e26dfcbc746b9658a2de9c35865664b4cbe5aeb09af3f','e38b2072976205932b8a33ecb3645377eb1b1c0c3bc7c410ab4210b3ffec159d'}
BASE_EXTRAS={'lib/apk/packages/firewall4.conffiles','lib/apk/packages/firewall4.conffiles_static','lib/apk/packages/firewall4.list','lib/upgrade/keep.d/firewall4'}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(*args,**kw):return subprocess.run([str(x) for x in args],check=True,**kw)
def dump(apk,p):return json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(p)]))
def stable(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def payload(d):return {'/'.join(filter(None,[p.get('name',''),f['name']])):f for p in d['paths'] for f in p.get('files',[])}
def paths(p):return {q.relative_to(p).as_posix():q for q in p.rglob('*') if q.is_file() or q.is_symlink()}
def samefile(a,b):
 return a.is_symlink() and b.is_symlink() and a.readlink()==b.readlink() if a.is_symlink() or b.is_symlink() else a.read_bytes()==b.read_bytes()
def approved_base(ib):
 apk=ib/'staging_dir/host/bin/apk';p=ib/'packages'/f'{NAME}-{OLD}.apk'
 assert sha(p) in BASE_APKS and sha(ib/'keys/public-key.pem') in APPROVED_PUBS
 run(apk,'--keys-dir',ib/'keys','verify',p)
 d=dump(apk,p);assert (d['info']['name'],d['info']['version'],d['info']['arch'])==(NAME,OLD,ARCH)
 return apk,p,d
def compare(old,new):
 a,b=old['info'],new['info']
 assert b['version']==NEW
 for k in a:
  if k not in ('hashes','installed-size','version','provides'):assert a[k]==b[k],k
 assert set(a)==set(b) and b['provides']==[x.replace(OLD,NEW) for x in a['provides']]
 assert old['scripts']==new['scripts']
 assert [(p.get('name'),p['acl']) for p in old['paths']]==[(p.get('name'),p['acl']) for p in new['paths']]
 x,y=payload(old),payload(new);assert set(x)==set(y)
 for n in x:
  if n in CHANGED:
   assert x[n]['hash']!=y[n]['hash'] and {k:v for k,v in x[n].items() if k not in ('hash','size')}=={k:v for k,v in y[n].items() if k not in ('hash','size')},n
  else:assert x[n]==y[n],n
 return {n:y[n]['hash'] for n in sorted(CHANGED)}
def source_receipt():
 return {'tarball_sha256':SOURCE,'recipe_sha256':RECIPE,'native_patches':PATCHES,'graphite_patch_sha256':sha(HERE/'996-graphite-mwan-guard.patch'),'source_anchor_sha256':sha(HERE/'native-fw4.sha256')}
def build(ib,src,out,key):
 apk,p,old=approved_base(ib);out.mkdir(mode=0o700,parents=True,exist_ok=False)
 tar=src/'dl/firewall4-2026.11.08~3722eadc.tar.zst';recipe=src/'package/network/config/firewall4/Makefile'
 assert sha(tar)==SOURCE and sha(recipe)==RECIPE
 for n,h in PATCHES.items():assert sha(recipe.parent/'patches'/n)==h
 (out/'keys').mkdir();pub=out/'keys/public-key.pem'
 with pub.open('wb') as f:run('openssl','pkey','-in',key,'-pubout',stdout=f)
 assert pub.read_bytes()==(ib/'keys/public-key.pem').read_bytes()
 (out/'packages').mkdir()
 with tempfile.TemporaryDirectory(prefix='firewall4-build-',dir=out) as tmp:
  t=Path(tmp);source=t/'source';source.mkdir();orig=t/'original';orig.mkdir();stage=t/'payload';scripts=t/'scripts';scripts.mkdir()
  run('tar','--zstd','-xf',tar,'-C',source,'--strip-components=1')
  # Exact native patched source is independently compared to signed APK.
  # Existing upstream fullcone patch applies with its original fuzz 2;
  # no new Graphite patch may use fuzz.
  for n in sorted(PATCHES):run('patch','-p1','-i',recipe.parent/'patches'/n,cwd=source)
  run(apk,'--keys-dir',ib/'keys','extract','--no-chown','--destination',orig,p)
  a,b=paths(source/'root'),paths(orig);assert set(b)-set(a)==BASE_EXTRAS and not set(a)-set(b)
  assert all(samefile(a[n],b[n]) for n in a)
  for line in (HERE/'native-fw4.sha256').read_text().splitlines():
   h,n=line.split();assert sha(source/n)==h
  run('patch','--fuzz=0','-p1','-i',HERE/'996-graphite-mwan-guard.patch',cwd=source)
  shutil.copytree(orig,stage,symlinks=True)
  for n in CHANGED:shutil.copyfile(source/'root'/n,stage/n)
  # Native original timestamps are all epoch zero, including symlink.
  for f in stage.rglob('*'):os.utime(f,(0,0),follow_symlinks=False)
  i=old['info'];dst=out/'packages'/f'{NAME}-{NEW}.apk'
  host=ib/'staging_dir/host';args=[host/'bin/fakeroot','--',apk,'mkpkg','--sign-key',key,'-F',stage,'-o',dst]
  for k in ('name','arch','description','license','origin','provider-priority'):args+=['-I',k+':'+str(i[k])]
  args+=['-I','version:'+NEW,'-I','depends:'+' '.join(i['depends']),'-I','provides:'+' '.join(x.replace(OLD,NEW) for x in i['provides']),'-I','tags:'+' '.join(i['tags'])]
  for k,script in old['scripts'].items():
   f=scripts/k;f.write_text(script);f.chmod(0o755);args+=['-s',k+':'+str(f)]
  run(*args,env={**os.environ,'STAGING_DIR_HOST':str(host)})
  run(apk,'--keys-dir',out/'keys','verify',dst)
  new=dump(apk,dst);changes=compare(old,new)
  assert all(sha(stage/n)==h for n,h in changes.items())
  run('bash','-n',stage/'sbin/fw4')
 r={'schema':1,'source':source_receipt(),'original_apk_sha256':sha(p),'original_adb_sha256':hashlib.sha256(stable(old)).hexdigest(),'signing_key_sha256':sha(pub),'package':{'name':NAME,'version':NEW,'arch':ARCH,'sha256':sha(dst),'adb_sha256':hashlib.sha256(stable(new)).hexdigest(),'changed':changes}}
 (out/'firewall4.json').write_text(json.dumps(r,indent=2,sort_keys=True)+'\n')
 print('PASS reconstructed native package',dst,'receipt SHA256',sha(out/'firewall4.json'))
def stage(ib,bundle,receipt,bundle_sha,feed):
 apk,base,old=approved_base(ib)
 rpath=bundle/'firewall4.json';assert sha(rpath)==bundle_sha
 r=json.loads(rpath.read_text());assert r['schema']==1 and r['source']==source_receipt() and r['original_apk_sha256'] in BASE_APKS
 assert r['original_adb_sha256']==hashlib.sha256(stable(old)).hexdigest()
 pub=bundle/'keys/public-key.pem';assert sha(pub)==r['signing_key_sha256'] and sha(pub) in APPROVED_PUBS
 f=bundle/'packages'/f'{NAME}-{NEW}.apk';assert r['package']['sha256']==sha(f)
 run(apk,'--keys-dir',bundle/'keys','verify',f)
 new=dump(apk,f);changes=compare(old,new)
 assert r['package']=={'name':NAME,'version':NEW,'arch':ARCH,'sha256':sha(f),'adb_sha256':hashlib.sha256(stable(new)).hexdigest(),'changed':changes}
 dst=feed/f.name;assert not dst.exists() and not (ib/'packages'/f.name).exists()
 shutil.copyfile(f,dst);assert sha(dst)==sha(f)
 receipt.write_text(json.dumps(r,indent=2,sort_keys=True)+'\n')
 receipt.with_suffix('.pins').write_text(f'{NAME}={NEW}\n')
 receipt.with_suffix('.cache.json').write_text(json.dumps({'source':r['source'],'package':{'version':NEW,'adb_sha256':r['package']['adb_sha256']}},sort_keys=True)+'\n')
 print('PASS verified and staged isolated native firewall4 r3',dst)
def verify(root,manifest,receipt):
 r=json.loads(receipt.read_text());assert r['source']==source_receipt()
 assert f'{NAME} - {NEW}' in manifest.read_text().splitlines()
 for n,h in r['package']['changed'].items():assert (root/n).is_file() and not (root/n).is_symlink() and sha(root/n)==h,n
 lock=json.loads((root/'usr/share/ponwrt/firmware-lock.json').read_text())
 assert len([x for x in lock['packages'] if x['name']==NAME and x['version']==NEW])==1
 print('PASS installed native firewall4 r3 source bytes and component lock')
if __name__=='__main__':
 p=argparse.ArgumentParser();s=p.add_subparsers(dest='mode',required=True)
 b=s.add_parser('build')
 for n in ('ib','source','out','key'):b.add_argument(n,type=Path)
 t=s.add_parser('stage')
 for n in ('ib','bundle','receipt'):t.add_argument(n,type=Path)
 t.add_argument('bundle_sha');t.add_argument('feed',type=Path)
 v=s.add_parser('verify')
 for n in ('root','manifest','receipt'):v.add_argument(n,type=Path)
 a=p.parse_args()
 if a.mode=='build':build(a.ib,a.source,a.out,a.key)
 elif a.mode=='stage':stage(a.ib,a.bundle,a.receipt,a.bundle_sha,a.feed)
 else:verify(a.root,a.manifest,a.receipt)
