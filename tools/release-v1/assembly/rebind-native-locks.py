#!/usr/bin/env python3
"""Rebind old reviewed native archive digests only after full ADB equality.
Dry run is read-only. --apply is permitted only in a fresh derived tree."""
import argparse,hashlib,json,re,subprocess
from pathlib import Path
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def dump(p):return json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(p)]))
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('base',type=Path);p.add_argument('reviewed_native',type=Path);p.add_argument('--apply',action='store_true');p.add_argument('--report',type=Path)
a=p.parse_args();src=a.source.resolve();b=a.base.resolve();old=a.reviewed_native.resolve();ib=b/'ib-check';apk=ib/'staging_dir/host/bin/apk'
if a.apply:assert src.name=='derived' and not (src/'.git').exists() and a.report
proof=json.loads((b/'local-v6-base-proof.json').read_text());inv=b/'local-package-inventory.json';assert sha(inv)==proof['inventory_sha256'];rows=json.loads(inv.read_text())
oldhash={sha(f):f for f in sorted(old.glob('*.apk'))};assert len(oldhash)>200
files={'tools/network-ui/inputs.json':6,'tools/storage-format/inputs.json':13,'tools/system-ui/stage.py':3,'tools/system-ui/package.py':2,'tools/management-tls/stage.py':2,'tools/iptv-ui/package.py':2}
out={};report=[]
for rel,count in files.items():
 f=src/rel;text=f.read_text();hs=sorted(set(re.findall(r'(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])',text))&set(oldhash));assert len(hs)==count,(rel,len(hs),count)
 for h in hs:
  x=oldhash[h];da=dump(x);info=da['info'];n=info['name'];assert not n.startswith('kmod-') and n not in ('kernel','vmlinux-btf-builtin')
  r=rows[n];y=ib/'packages'/r['filename'];assert sha(y)==r['sha256'] and y.stat().st_size==r['bytes'] and y.name==x.name and (r['version'],r['arch'])==(info['version'],info['arch'])
  dy=dump(y)
  assert da==dy,(rel,n,'native ADB payload/metadata/script drift; rebuilding or source review required')
  subprocess.run([str(apk),'--keys-dir',str(ib/'keys'),'verify',str(y)],check=True,stdout=subprocess.DEVNULL)
  text=text.replace(h,r['sha256'])
  report.append({'lock':rel,'name':n,'old_sha256':h,'new_sha256':r['sha256'],'exact_full_adb_json_sha256':hashlib.sha256(json.dumps(da,sort_keys=True,separators=(',',':')).encode()).hexdigest()})
 out[f]=text
if a.apply:
 for f,t in out.items():f.write_text(t)
 a.report.write_text(json.dumps(report,indent=2)+'\n')
print('PASS',len(report),'native lock references with complete ADB metadata/payload hash and script equality; changed archives',sum(x['old_sha256']!=x['new_sha256'] for x in report))
