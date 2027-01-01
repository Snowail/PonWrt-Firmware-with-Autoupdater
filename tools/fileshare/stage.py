#!/usr/bin/env python3
"""Verify exact official pure userspace shares providers; never fetch a kmod.
SMB requires the authenticated matching new PonWrt ImageBuilder kmod/ABI."""
import argparse,hashlib,json,os,pathlib,shutil,subprocess
HERE=pathlib.Path(__file__).resolve().parent
LOCK=json.loads((HERE/'inputs.json').read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(ok,msg):
 if not ok:raise RuntimeError(msg)
def run(*x):subprocess.run([str(y) for y in x],check=True)
def dump(apk,p):return json.loads(subprocess.check_output([apk,'adbdump','--format','json',str(p)]))
def stage(ib,files,feed,work,smb=False,offline=None):
 ib,files,feed,work=map(pathlib.Path.resolve,(ib,files,feed,work));offline=offline.resolve() if offline else None
 check(os.environ.get('PONWRT_PIN',LOCK['ponwrt_pin'])==LOCK['ponwrt_pin'],'unsupported PonWrt pin')
 apk=ib/'staging_dir/host/bin/apk';work.mkdir(parents=True,exist_ok=False);feed.mkdir(parents=True,exist_ok=True)
 kd=work/'keys';kd.mkdir()
 key=HERE.parent/'light-services/immortalwrt-snapshots.pem';check(sha(key)==LOCK['key_sha256'],'official key mismatch')
 shutil.copy2(key,kd/key.name)
 # Build metadata table from already verified IB; no download kmods.
 local={}
 for p in (ib/'packages').glob('*.apk'):
  i=dump(apk,p)['info'];local[i['name']]=(i,p)
 for n in ('kernel','libc','libuci20250120','libpthread','luci-base','libopenssl3'):
  check(n in local,'missing native dependency '+n)
 abi=local['kernel'][0]['version']
 native_pins={};native_sha={};native_sources={}
 if smb:
  check('kmod-fs-ksmbd' in local,'SMB requires new exact native kmod-fs-ksmbd; refusing mixed ABI')
  i,k=local['kmod-fs-ksmbd'];check('kernel='+abi in i.get('depends',[]),'SMB kmod ABI mismatch')
  paths=dump(apk,k)['paths'];module=[(p.get('name',''),f['name']) for p in paths for f in p.get('files',[]) if f['name'] in ('ksmbd.ko','ksmbd.ko.zst')]
  check(len(module)==1 and module[0][0].startswith('lib/modules/'),'matching kmod lacks actual ksmbd module')
  native_pins['kmod-fs-ksmbd']=i['version'];native_sha['kmod-fs-ksmbd']=sha(k)
  # All kmod dependencies and crypto/NLS modules must come from new IB.
  seen=set()
  def walk(name):
   if name in seen:return
   seen.add(name);check(name in local,'missing native SMB kmod '+name)
   ii,_=local[name];check('kernel='+abi in ii.get('depends',[]),'transitive SMB kmod ABI mismatch '+name)
   for dep in ii.get('depends',[]):
    if dep.startswith('kmod-'):walk(dep.split('=')[0])
  walk('kmod-fs-ksmbd')
  for n in ('libopenssl-legacy','libopenssl3'):
   check(n in local,'missing native SMB password hashing provider '+n)
   native_pins[n]=local[n][0]['version'];native_sha[n]=sha(local[n][1])
  # openssl-util is already staged from the exact authenticated IPTV lock,
  # not present in the old IB. Reuse that same provider; never duplicate it.
  iv=next(x for x in json.loads((HERE.parent/'iptv/inputs.json').read_text())['packages'] if x['name']=='openssl-util')
  op=feed/('openssl-util-'+iv['version']+'.apk')
  if 'openssl-util' in local: op=local['openssl-util'][1]
  check(op.is_file() and sha(op)==iv['sha256'],'existing authenticated openssl-util provider absent or changed')
  oi=dump(apk,op)['info'];check((oi['name'],oi['version'],oi['arch'],oi.get('depends'))==('openssl-util',iv['version'],iv['arch'],iv['depends']),'openssl-util metadata mismatch')
  native_pins['openssl-util']=oi['version'];native_sha['openssl-util']=sha(op)
  native_sources['openssl-util']='native-ib' if 'openssl-util' in local else 'signed-index'
  check(native_pins['libopenssl-legacy']==native_pins['libopenssl3']==native_pins['openssl-util'],'OpenSSL version mismatch')
 def obtain(url,dst,h,offline_names):
  if offline:
   q=next((offline/n for n in offline_names if (offline/n).is_file()),None);check(q,'offline source absent '+dst.name);shutil.copy2(q,dst)
  else:run('curl','-fLsS','--retry','3','--connect-timeout','15','--max-time','180',url,'-o',dst)
  check(sha(dst)==h,'locked provider bytes changed '+dst.name)
 indexes={}
 for group,r in LOCK['repositories'].items():
  if not smb and group=='base':continue
  p=work/(group+'.adb');obtain(r['url']+'/packages.adb',p,r['sha256'],(group+'.adb','imm-'+group+'.adb'))
  run(apk,'--keys-dir',kd,'verify',p)
  indexes[group]={x['name']:x for x in dump(apk,p)['packages']}
 providers={}
 for row in LOCK['packages']:
  if row['smb'] and not smb:continue
  n,v=row['name'],row['version'];arch=LOCK['arch']
  index=indexes[row['repository']].get(n,{})
  check((index.get('version'),index.get('arch'),index.get('hashes'),index.get('file-size'),index.get('depends'))==(v,arch,row['hashes'],row['size'],row['depends']),'vendor index row mismatch '+n)
  name=n+'-'+v+'.apk';url=LOCK['repositories'][row['repository']]['url']+'/'+name
  p=work/name;obtain(url,p,row['sha256'],(name,n+'.apk'));check(p.stat().st_size==row['size'],'provider size mismatch '+n)
  a=dump(apk,p)['info'];check((a['name'],a['version'],a['arch'],a.get('depends'))==(n,v,arch,row['depends']),'provider package identity mismatch '+n)
  probe=work/(n+'.adb');run(apk,'mkndx','--allow-untrusted','--output',probe,p)
  check(dump(apk,probe)['packages'][0]['hashes']==row['hashes'],'provider ADB digest mismatch '+n)
  if n in local:
   b,bp=local[n];check((b['version'],b['arch'],b.get('depends'))==(v,arch,row['depends']),'refusing native library/provider replacement '+n)
   # Native daemon exact bytes are required for source-reviewed overrides.
   if n in ('vsftpd','ksmbd-server'):check(sha(bp)==row['sha256'],'native daemon payload differs '+n)
   providers[n]={'version':v,'archive_sha256':sha(bp),'source':'native-ib'}
  else:
   check(not (feed/name).exists(),'duplicate local feed provider '+n);shutil.copy2(p,feed/name)
   providers[n]={'version':v,'archive_sha256':row['sha256'],'source':'signed-index'}
 overrides={};daemon_sha={}
 for p,n in [('vsftpd','vsftpd')]+([('ksmbd','ksmbd-server')] if smb else []):
  # Verify the exact source bytes and original native owner before overlay.
  pp=local[n][1] if n in local else feed/(n+'-'+providers[n]['version']+'.apk')
  payload=work/(n+'-payload');payload.mkdir();run(apk,'--allow-untrusted','extract','--no-chown','--destination',payload,pp)
  native={'/'.join(x for x in (m.get('name',''),f['name']) if x) for m in dump(apk,pp)['paths'] for f in m.get('files',[])}
  binary='usr/sbin/vsftpd' if p=='vsftpd' else 'usr/libexec/ksmbd.tools'
  bf=payload/binary;check(binary in native and bf.is_file() and not bf.is_symlink() and sha(bf)==LOCK['daemon_sha256'][binary],'native daemon binary drift '+n);daemon_sha[binary]=sha(bf)
  for rel,kind,mode in [('etc/init.d/'+p,'init',0o755),('etc/config/'+p,'config',0o600)]:
   original=payload/rel;check(rel in native and original.is_file() and not original.is_symlink() and sha(original)==LOCK['native_payload_sha256'][rel],'native provider source drift '+rel)
   src=HERE/(p+'.'+kind);dst=files/rel;check(not dst.exists(),'unexpected existing provider overlay '+rel)
   dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst);dst.chmod(mode)
   overrides[rel]={'owner':n,'source_sha256':sha(original),'sha256':sha(dst),'mode':f'{mode:04o}'}
 # First-party static ARM64 helper, signed by the same local feed as UI APKs.
 # Explicit native compiler pin is required; never silently replace with a
 # host executable or use an unchecked binary from a previous build.
 cc=pathlib.Path(os.environ['PONWRT_FILESHARE_CC']).resolve()
 check(cc.is_file() and cc.name=='aarch64-openwrt-linux-musl-gcc','missing native fileshare compiler')
 source=HERE/'grant-directory.c'
 helper_name,helper_version='ponwrt-fileshare-grant','1.0.0-r1'
 helper_rel='usr/libexec/'+helper_name
 payload=work/'helper-payload';binary=payload/helper_rel;binary.parent.mkdir(parents=True)
 compiler_env=dict(os.environ,STAGING_DIR=os.environ['PONWRT_FILESHARE_STAGING'])
 subprocess.run([str(cc),'-std=c11','-static','-Os','-s','-Wall','-Wextra','-Werror','-o',str(binary),str(source)],check=True,env=compiler_env)
 elf=subprocess.check_output([str(cc.with_name('aarch64-openwrt-linux-musl-readelf')),'-h','-l','-d',str(binary)],text=True)
 check('AArch64' in elf and 'INTERP' not in elf and '(NEEDED)' not in elf,'invalid static ARM64 fileshare helper')
 binary.chmod(0o755)
 helper_apk=feed/(helper_name+'-'+helper_version+'.apk')
 check(helper_name not in local and not helper_apk.exists(),'existing helper package')
 host=ib/'staging_dir/host';fake=host/'bin/fakeroot'
 subprocess.run([str(x) for x in [fake,'--',apk,'mkpkg','-I','name:'+helper_name,'-I','version:'+helper_version,'-I','arch:aarch64_cortex-a53','-I','license:MIT','-I','description:Graphite bounded directory permission helper','-F',payload,'-o',helper_apk]],check=True,env=dict(os.environ,STAGING_DIR_HOST=str(host)))
 d=dump(apk,helper_apk);info=d['info']
 check((info['name'],info['version'],info['arch'])==(helper_name,helper_version,'aarch64_cortex-a53') and not info.get('depends') and not d.get('scripts'),'invalid helper package')
 owned=[]
 for row in d['paths']:
  for entry in [row]+row.get('files',[]):
   a=entry['acl'];check(a['user']==a['group']=='root' and not a['mode']&0o6022,'unsafe helper permissions')
  for entry in row.get('files',[]):owned.append(('/'.join((row.get('name',''),entry['name']))).lstrip('/'))
 check(owned==[helper_rel],'unexpected helper package payload')
 helper={'name':helper_name,'version':helper_version,'source_sha256':sha(source),'binary_sha256':sha(binary),'archive_sha256':sha(helper_apk)}
 # Git records executability only; enforce the new private UCI payload
 # mode explicitly during staging (a checkout otherwise produces 0644).
 conf=files/'etc/config/ponwrt_fileshare'
 check(conf.is_file() and not conf.is_symlink() and conf.read_bytes()==(HERE.parent.parent/'overlay/etc/config/ponwrt_fileshare').read_bytes(),'missing or changed first-party share config')
 conf.chmod(0o600)
 att={'schema':1,'smb':smb,'kernel_abi':abi,'providers':providers,'native_pins':native_pins,'native_sha':native_sha,'native_sources':native_sources,'daemon_sha256':daemon_sha,'native_overrides':overrides,'grant_helper':helper}
 p=files/'usr/share/ponwrt/fileshare-provider.json';p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(att,indent=2,sort_keys=True)+'\n');p.chmod(0o644)
 pins={**native_pins,**{n:r['version'] for n,r in providers.items()},helper_name:helper_version}
 (work/'pins.txt').write_text(''.join(n+'='+v+'\n' for n,v in sorted(pins.items())))
 (work/'native-overrides.json').write_text(json.dumps(overrides,indent=2,sort_keys=True)+'\n')
 print('PASS official signed native file-sharing providers; SMB',smb,'matching ABI',abi,'exact pins',pins)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('ib',type=pathlib.Path);p.add_argument('files',type=pathlib.Path);p.add_argument('feed',type=pathlib.Path);p.add_argument('work',type=pathlib.Path);p.add_argument('--smb',action='store_true');p.add_argument('--offline',type=pathlib.Path);a=p.parse_args();stage(a.ib,a.files,a.feed,a.work,a.smb,a.offline)
