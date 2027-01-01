#!/usr/bin/env python3
"""Verify final selected native package identities and FIT root payload."""
import hashlib,json,subprocess,sys,os,tempfile
from pathlib import Path
from importlib.machinery import SourceFileLoader
from provenance import HERE,REPO,LOCK,sha,encoded,dump,files
ib,receipt,generated,root,out=map(Path,sys.argv[1:])
data=json.loads(receipt.read_text());assert set(data['packages'])==set(LOCK)
manifest,=out.glob('*.manifest');installed=dict(l.split(' - ',1) for l in manifest.read_text().splitlines())
lock={r['name']:r for r in json.loads((root/'usr/share/ponwrt/firmware-lock.json').read_text())['packages']}
apk=ib/'staging_dir/host/bin/apk'
tracked={'usr/libexec/airoha-pon-data','usr/libexec/pon-board-identity'}
staged={'usr/share/luci/menu.d/luci-app-pon.json','usr/share/rpcd/acl.d/luci-app-pon.json',
        'www/luci-static/resources/view/pon/config.js','www/luci-static/resources/view/pon/hardware.js'}
features={}
for n,row in data['packages'].items():
 v=row['version'];assert v==LOCK[n][0]==installed[n]==lock[n]['version'],n
 archive=Path(row['archive'])
 assert archive.is_file() and not archive.is_symlink()
 subprocess.run([apk,'--keys-dir',ib/'keys','verify',archive],check=True)
 d=dump(apk,archive);assert hashlib.sha256(encoded(d)).hexdigest()==data['payloads'][n]['adb_sha256'],n
 for rel,e in files(d).items():
  p=root/rel
  if n=='luci-app-pon' and rel in tracked:
   src=REPO/'overlay'/rel
   assert sha(p)==sha(src) and 'changed native payload: '+rel in lock[n]['reasons'],rel
  elif n=='luci-app-pon' and rel in staged:
   assert sha(p)==sha(generated/rel),rel
  elif e.get('hash'):
   assert sha(p)==e['hash'],rel
  else:
   # Native pondctl alias has no separate binary. Do not follow it.
   assert n=='airoha-pond' and rel=='usr/bin/pondctl' and p.is_symlink() and os.readlink(p)=='/usr/sbin/airoha-pond',rel
   continue
  assert p.is_file() and not p.is_symlink() and p.stat().st_mode&0o7777==e['acl']['mode']&0o7777,rel
  features[rel]=sha(p)
for n in ('omcproxy','ponwrt-omcproxy','rtp2httpd'):
 assert not list((root/'etc/rc.d').glob('S*'+n)),n
# Read selected image from final collector metadata, then extract exactly
# the verified native payload from the actual SquashFS.
meta=json.loads((out/'version.json').read_text());image=out/meta['file'];assert sha(image)==meta['sha256']
parts=SourceFileLoader('parts',str(HERE.parent/'assembly/fit-profile.py')).load_module()
web=SourceFileLoader('web',str(REPO/'tools/apk-proxy/test-web-image.py')).load_module()
with tempfile.TemporaryDirectory(prefix='graphite-native-components-') as td:
 squash,offset=parts.squash_source(image,td,web.filesystem_offset)
 dst=Path(td)/'actual';opts=['unsquashfs','-processors','2','-o',str(offset),'-no-wildcards']
 subprocess.run([*opts,'-no-xattrs','-no-progress','-d',dst,squash,*sorted(features)],check=True,stdout=subprocess.DEVNULL)
 for rel,h in features.items():
  p=dst/rel;assert p.is_file() and not p.is_symlink() and sha(p)==h,rel
  assert p.stat().st_mode&0o7777==(root/rel).stat().st_mode&0o7777,rel
record={'schema':1,'image_sha256':meta['sha256'],'source_receipt_sha256':data['source_receipt_sha256'],'package_versions':{n:installed[n] for n in LOCK},'feature_hashes':features,'package_lock':{n:lock[n] for n in LOCK}}
p=out/'native-component-proof.json';assert not p.exists();p.write_text(json.dumps(record,indent=2,sort_keys=True)+'\n')
with (out/'sha256sums').open('a') as outsum:outsum.write(sha(p)+'  '+p.name+'\n')
print('PASS signed source-built native package versions, lock and final FIT payload',len(features),'files')
