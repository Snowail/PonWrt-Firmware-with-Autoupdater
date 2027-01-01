#!/usr/bin/env python3
"""Authenticate standard upstream Doona and exact stunnel binary, stage only
static dashboard + guarded first-party runtime in the isolated assembly feed."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys
HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/'inputs.json').read_text())
def need(v,m):
 if not v:raise ValueError(m)
def sha(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def run(*a,**kw):return subprocess.check_output(list(map(str,a)),**kw)
def get(work,n,url,digest):
 p=work/n
 cache=os.getenv('PONWRT_DOONA_CACHE')
 if cache and (Path(cache)/n).is_file():shutil.copy2(Path(cache)/n,p)
 else:subprocess.run(['curl','--fail','--silent','--show-error','--location','--retry','3','--proto','=https','--proto-redir','=https','-o',p,url],check=True)
 need(sha(p)==digest,'upstream SHA256 mismatch '+n);return p
def dump(apk,p):return json.loads(run(apk,'adbdump','--format','json',p))
def main(ib,files,feed,work):
 work.mkdir(parents=True,exist_ok=False);feed.mkdir(parents=True,exist_ok=True)
 apk=ib/'staging_dir/host/bin/apk';fakeroot=ib/'staging_dir/host/bin/fakeroot'
 inputs={n:get(work,n,x['url'],x['sha256']) for n,x in LOCK['files'].items()}
 d=inputs['doona-0.1.0_rc10-r1.apk'];i=inputs['doona-openwrt.adb'];k=inputs['doona-openwrt.pem']
 keys=work/'keys';keys.mkdir();shutil.copy2(k,keys/k.name)
 run(apk,'--keys-dir',keys,'verify',i)
 sums=dict(line.split()[::-1] for line in inputs['SHA256SUMS'].read_text().splitlines() if len(line.split())==2)
 need(all(sums.get(n)==sha(inputs[n]) for n in (d.name,i.name,k.name)),'official SHA256SUMS')
 local=work/'local.adb';run(apk,'--allow-untrusted','mkndx','-o',local,d)
 rows=dump(apk,i)['packages'];row=next(x for x in rows if x['name']=='doona')
 need(dump(apk,local)['packages']==[row] and row['arch']=='noarch' and row['version']=='0.1.0_rc10-r1' and row['depends']==['libc'],'signed Doona ADB row mismatch')
 # Preserve upstream package metadata/static assets/AGPL notices; unsigned
 # upstream APK is authenticated by the signed index, then the standard
 # image assembly feed signs it with the ephemeral local assembly key.
 shutil.copy2(d,feed/d.name)
 web=work/'web';web.mkdir();run(apk,'--allow-untrusted','extract','--destination',web,d)
 browser=web/'usr/share/doona'
 need((browser/'index.html').is_file() and (browser/'manifest.webmanifest').is_file() and (web/'usr/share/doc/doona/LICENSE').is_file(),'missing dashboard files/license')
 manifest=json.loads((browser/'manifest.webmanifest').read_text())
 need(manifest['display']=='standalone' and manifest['scope']=='./' and manifest['start_url']=='./','PWA manifest scope')
 need(all((browser/x['src']).is_file() for x in manifest['icons']),'PWA icon asset')
 need(not (browser/'fonts').is_dir() and not any(p.suffix in ('.gz','.br') for p in browser.rglob('*') if p.is_file()),'optional duplicated resources unexpectedly included')
 st=inputs['stunnel-5.75-r2.apk'];run(apk,'--keys-dir',ib/'keys','verify',st)
 index=inputs['immortal-packages.adb'];run(apk,'--keys-dir',ib/'keys','verify',index)
 local_st=work/'local-stunnel.adb';run(apk,'--keys-dir',ib/'keys','mkndx','-o',local_st,st)
 signed_st=next(x for x in dump(apk,index)['packages'] if x['name']=='stunnel')
 need(dump(apk,local_st)['packages']==[signed_st],'signed stunnel ADB row mismatch')
 stmeta=dump(apk,st);si=stmeta['info']
 need(si['name']=='stunnel' and si['version']=='5.75-r2' and si['arch']=='aarch64_cortex-a53' and set(si['depends'])=={'libc','libopenssl3','libpthread','zlib'},'stunnel exact ABI/closure')
 extracted=work/'stunnel';extracted.mkdir();run(apk,'--keys-dir',ib/'keys','extract','--destination',extracted,st)
 payload=work/'payload';payload.mkdir()
 paths=['etc/uci-defaults/97-ponwrt-dae-stock','usr/libexec/ponwrt-doona.lua','usr/libexec/ponwrt-doona-supervisor','usr/libexec/rpcd/ponwrt.doona','etc/init.d/ponwrt-doona','usr/share/rpcd/acl.d/luci-app-ponwrt-doona.json']
 for rel in paths:
  src=files/rel;need(src.is_file() and not src.is_symlink(),'missing '+rel)
  dst=payload/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
 template=payload/'usr/share/ponwrt/dae-default.dae';template.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(HERE.parent/'dae-preinstall/config.dae',template);template.chmod(0o644)
 binary=payload/'usr/libexec/ponwrt-doona-stunnel';shutil.copy2(extracted/'usr/bin/stunnel',binary);binary.chmod(0o755)
 need(sha(binary)==LOCK['stunnel_binary_sha256'],'stunnel payload bytes')
 licenses=payload/'usr/share/doc/ponwrt-doona';licenses.mkdir(parents=True)
 for n in ('README.md','STUNNEL-COPYING.md','STUNNEL-COPYRIGHT.md'):shutil.copy2(HERE/n,licenses/n)
 name='ponwrt-doona-runtime';version='0.1.0-r1'
 out=feed/(name+'-'+version+'.apk')
 deps='doona=0.1.0_rc10-r1 dae libc libopenssl3 libpthread zlib libgcc lua libuci-lua luci-lib-jsonc luci-lib-nixio libubus-lua curl firewall4 flock coreutils-timeout'
 subprocess.run([fakeroot,'--',apk,'mkpkg','-I','name:'+name,'-I','version:'+version,'-I','arch:aarch64_cortex-a53','-I','depends:'+deps,'-I','description:Opt-in PonWrt Doona LAN TLS panel','-I','license:MIT GPL-2.0-or-later','-I','origin:'+name,'-F',payload,'-o',out],check=True,env={**os.environ,'STAGING_DIR_HOST':str(ib/'staging_dir/host')})
 (work/'owned-overlay.txt').write_text(''.join(x+'\n' for x in paths))
 expected={}
 for base in (web,payload):
  for p in base.rglob('*'):
   if p.is_file() and not p.is_symlink():
    rel=str(p.relative_to(base))
    if rel.startswith(('usr/share/doona/','usr/share/doc/doona/')) or base==payload:expected[rel]={'sha256':sha(p),'mode':oct(p.stat().st_mode&0o777)}
 def owned(data):
  return sorted(row.get('name','').rstrip('/')+'/'+f['name'] if row.get('name') else f['name'] for row in data['paths'] for f in row.get('files',[]))
 (work/'owners.json').write_text(json.dumps({'doona':owned(dump(apk,d)),name:owned(dump(apk,out))},indent=2)+'\n')
 (work/'attestation.json').write_text(json.dumps(expected,indent=2)+'\n')
 (work/'pin.txt').write_text('doona=0.1.0_rc10-r1\n'+name+'='+version+'\n')
 print('PASS upstream Doona signed index + exact standard APK, signed stunnel binary, no stock dummy service/font/precompressed')
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
