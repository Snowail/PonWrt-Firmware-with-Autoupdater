#!/usr/bin/env python3
"""Authenticated ImmortalWrt SmartDNS APKs and one neutral same-owner config."""
import argparse,hashlib,json,os,shutil,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/'inputs.json').read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(v,m):
 if not v:raise RuntimeError(m)
def run(*args):subprocess.run([str(x) for x in args],check=True)
def dump(apk,p):return json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(p)]))
def stage(apk,base,files,out,work,offline=None):
 apk,base,files,out,work=map(Path.resolve,(apk,base,files,out,work));offline=offline.resolve() if offline else None
 need(os.environ.get('PONWRT_PIN',LOCK['pin'])==LOCK['pin'],'SmartDNS ABI pin mismatch')
 work.mkdir(parents=True,exist_ok=False);out.mkdir(parents=True,exist_ok=True)
 kd=work/'keys';kd.mkdir();key=HERE.parent/'light-services/immortalwrt-snapshots.pem'
 need(sha(key)==LOCK['public_key_sha256'],'vendor key drift');shutil.copy2(key,kd/key.name)
 def get(url,dest,expected,local):
  if offline:shutil.copy2(offline/local,dest)
  else:run('curl','-fLsS','--retry','3','--retry-all-errors','--connect-timeout','15','--max-time','180',url,'-o',dest)
  need(sha(dest)==expected,'download hash mismatch '+str(dest))
 indexes={}
 for group,s in LOCK['repositories'].items():
  p=work/(group+'.adb');get(s['url']+'/packages.adb',p,s['index_sha256'],group+'.adb')
  run(apk,'--keys-dir',kd,'verify',p);indexes[group]={x['name']:x for x in dump(apk,p)['packages']}
 old={}
 for p in base.glob('*.apk'):
  i=dump(apk,p)['info'];old[i['name']]=i
 for n in ('libc','libopenssl3','luci-base'):need(n in old,'matching base dependency missing '+n)
 payload=work/'payload';payload.mkdir();pins={}
 for s in LOCK['packages']:
  n=s['name'];i=indexes[s['repository']].get(n,{})
  need((i.get('version'),i.get('arch'),i.get('hashes'),i.get('file-size'))==(s['version'],s['arch'],s['index_hash'],s['size']),'index row drift '+n)
  p=work/s['file'];get(LOCK['repositories'][s['repository']]['url']+'/'+s['file'],p,s['sha256'],s['file'])
  need(p.stat().st_size==s['size'],'package size drift '+n)
  meta=dump(apk,p)['info'];need((meta['name'],meta['version'],meta['arch'],meta.get('depends',[]))==(n,s['version'],s['arch'],s['depends']),'manifest drift '+n)
  idx=work/(n+'.adb');run(apk,'mkndx','--allow-untrusted','--output',idx,p);v=dump(apk,idx)['packages']
  need(len(v)==1 and v[0]['hashes']==s['index_hash'],'authenticated APK digest mismatch '+n)
  need(n not in old and not (out/p.name).exists(),'SmartDNS package owner collision '+n)
  shutil.copy2(p,out/p.name);run(apk,'--allow-untrusted','extract','--no-chown','--destination',payload,p);pins[n]=s['version']
 for rel,h in LOCK['native_payload'].items():
  p=payload/rel;need(p.is_file() and not p.is_symlink() and sha(p)==h,'native payload drift '+rel)
 src=HERE/'smartdns.default';need(sha(src)==LOCK['neutral_config_sha256'],'neutral config drift')
 target=files/'etc/config/smartdns';need(not target.exists(),'unexpected preexisting SmartDNS overlay');target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,target);target.chmod(0o600)
 (work/'pins.txt').write_text(''.join(n+'='+v+'\n' for n,v in sorted(pins.items())))
 (work/'native-overrides.json').write_text(json.dumps({'etc/config/smartdns':{'owner':'smartdns','source_sha256':LOCK['native_payload']['etc/config/smartdns'],'sha256':sha(target),'mode':format(target.stat().st_mode&0o777,'04o')}},indent=2)+'\n')
 print('PASS signed SmartDNS package indexes and three exact APKs; native owners untouched, fresh config neutral')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('apk',type=Path);p.add_argument('base',type=Path);p.add_argument('files',type=Path);p.add_argument('out',type=Path);p.add_argument('work',type=Path);p.add_argument('--offline',type=Path);a=p.parse_args();stage(a.apk,a.base,a.files,a.out,a.work,a.offline)
