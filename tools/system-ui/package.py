#!/usr/bin/env python3
"""V4 only owns independent basic system pages and shared helper resources.

Native luci-mod-system, status, package-manager, translations and update APKs
remain authentic solver-selected owners of their native paths. Reviewed native
safety overrides are staged separately, not repackaged as a competing owner.
"""
import hashlib,json,os,pathlib,subprocess,shutil,sys
from stage import VERSION as NATIVE_VERSION,NATIVE_RETAIN,BASIC,VIEW,APK_SHA
from status import ASSETS as STATUS_ASSETS, OVERRIDES as STATUS_OVERRIDES
ib,files,work,feed=map(lambda p:pathlib.Path(p).resolve(),sys.argv[1:])
name='ponwrt-ui-system';version='3.2.0-r11'
host=ib/'staging_dir/host';apk=host/'bin/apk';fake=host/'bin/fakeroot'
def chk(x,m):
 if not x:raise RuntimeError(m)
def dump(p):return json.loads(subprocess.check_output([apk,'adbdump','--format','json',str(p)]))
work.mkdir();dest=work/'root';dest.mkdir()
native_versions={n:(NATIVE_VERSION if n!='luci-app-ponwrt-update' else '1.2.0-r1') for n in NATIVE_RETAIN}
native_sha={**APK_SHA,'luci-i18n-package-manager-zh-cn':'1fc9bc95d0ae6671b90d43dab2613eee1ef3a6e595e0585092f51a8c04fe6895',
 'luci-app-ponwrt-update':'418368064bb9c0c38259ccc8a9c2bf399d81ca1f6124b6a4a703222ffa1ed998'}
# Exact paths supplied by new module. No stock system/status/ACL/helper
# payload, no fake Provides, no negative conflicts with normal LuCI.
paths={'usr/share/luci/menu.d/ponwrt-basic-system.json',
 'www/luci-static/resources/ponwrt/maintenance.js',
 'www/luci-static/resources/ponwrt/maintenance.css',
 'www/luci-static/resources/ponwrt/ntp.js',
 'www/luci-static/resources/ponwrt/storage.js',
 'www/luci-static/resources/ponwrt/storage.css',
 'www/luci-static/resources/ponwrt/disks.js',
 'usr/lib/lua/luci/ponwrt_disks.lua','usr/libexec/ponwrt-disks-worker.lua',
 'usr/libexec/rpcd/ponwrt.disks','usr/share/rpcd/acl.d/luci-app-ponwrt-disks.json',
 'usr/libexec/rpcd/ponwrt.storage',
 'usr/lib/lua/luci/ponwrt_account.lua','usr/libexec/rpcd/ponwrt.account','usr/share/rpcd/acl.d/luci-app-ponwrt-account.json',
 *(BASIC+n+'.js' for n in ('general','password','sshkeys','storage','backup','reboot'))}
native_overrides={
 VIEW+'system/system.js':'luci-mod-system',
 VIEW+'system/flash.js':'luci-mod-system',
 VIEW+'system/repokeys.js':'luci-mod-system',
 VIEW+'package-manager.js':'luci-app-package-manager',
 'usr/share/luci/menu.d/luci-mod-system.json':'luci-mod-system',
 'usr/share/rpcd/acl.d/luci-mod-system.json':'luci-mod-system',
 'usr/libexec/package-manager-call':'luci-app-package-manager',
 'usr/share/rpcd/acl.d/luci-app-package-manager.json':'luci-app-package-manager',
}
paths.update(STATUS_ASSETS)
native_overrides.update(STATUS_OVERRIDES)
# The provider stage must precede this package stage if the V5 NAS payload
# is present. Import its separately verified provider pins and same-owner
# overrides into *this module's* native override manifest once.
nas_rel='usr/share/ponwrt/fileshare-provider.json'
nas=files/nas_rel
provider_specs={}
provider_sources={}
payload_modes={'usr/libexec/rpcd/ponwrt.account':0o755,'usr/libexec/rpcd/ponwrt.storage':0o755,'usr/libexec/rpcd/ponwrt.disks':0o755,'usr/libexec/ponwrt-disks-worker.lua':0o755}
runtime_dependencies={'luci-lua-runtime','libuci-lua','libubus-lua','coreutils-timeout'}
if nas.is_file():
 runtime_dependencies.update({'block-mount','luci-lua-runtime','libuci-lua','flock','coreutils-timeout','nftables-json'})
 att=json.loads(nas.read_text());chk(att['schema']==1 and 'vsftpd' in att['providers'],'bad NAS attestation')
 helper=att['grant_helper'];chk((helper['name'],helper['version'])==('ponwrt-fileshare-grant','1.0.0-r1'),'bad fileshare helper provenance')
 hp=feed/(helper['name']+'-'+helper['version']+'.apk')
 chk(hp.is_file() and hashlib.sha256(hp.read_bytes()).hexdigest()==helper['archive_sha256'],'fileshare helper archive changed')
 chk(dump(hp)['info']['arch']=='aarch64_cortex-a53','fileshare helper architecture mismatch')
 runtime_dependencies.add(helper['name']+'='+helper['version'])
 for n,row in att['providers'].items():
  chk(n in {'vsftpd','ksmbd-server','libnl-core200','libnl-genl200'},'unexpected NAS provider '+n)
  native_versions[n]=row['version'];native_sha[n]=row['archive_sha256'];provider_sources[n]=row['source']
 for n,v in att['native_pins'].items():
  chk(n in {'kmod-fs-ksmbd','libopenssl-legacy','libopenssl3','openssl-util'},'unexpected NAS native pin '+n)
  native_versions[n]=v;native_sha[n]=att['native_sha'][n];provider_sources[n]=att.get('native_sources',{}).get(n,'native-ib')
 provider_specs=att['native_overrides']
 chk(not set(provider_specs)&set(native_overrides),'NAS native override overlap')
 native_overrides.update({rel:spec['owner'] for rel,spec in provider_specs.items()})
 nas_payload={nas_rel,'usr/lib/lua/luci/ponwrt_fileshare.lua','usr/libexec/ponwrt-fileshare-run','usr/libexec/ponwrt-fileshare-engine','usr/libexec/rpcd/ponwrt.fileshare',
  'usr/share/rpcd/acl.d/luci-app-ponwrt-fileshare.json','usr/share/luci/menu.d/ponwrt-fileshare.json',
  'etc/config/ponwrt_fileshare','etc/uci-defaults/98-ponwrt-fileshare-user','lib/upgrade/keep.d/ponwrt-fileshare',BASIC+'shares.js',
  'www/luci-static/resources/ponwrt/fileshare.css'}
 paths.update(nas_payload)
 payload_modes.update({'usr/libexec/ponwrt-fileshare-run':0o755,'usr/libexec/ponwrt-fileshare-engine':0o755,'usr/libexec/rpcd/ponwrt.fileshare':0o755,
  'etc/uci-defaults/98-ponwrt-fileshare-user':0o755,'etc/config/ponwrt_fileshare':0o600})
else:chk(not (files/'usr/libexec/rpcd/ponwrt.fileshare').exists(),'V5 NAS provider stage is required first')
# Device-local TLS has one exact native uhttpd init override; all new
# controller/UI/defaults stay in the first-party system APK, not uhttpd.
tls=work.parent/'management-tls'/'attestation.json'
if tls.is_file():
 runtime_dependencies.update({'luci-lua-runtime','libuci-lua','flock','coreutils-timeout','nftables-json'})
 att=json.loads(tls.read_text());chk(att['schema']==1,'bad TLS attestation')
 chk(set(att['native_packages'])=={'uhttpd','libustream-openssl20201210'},'unexpected TLS native providers')
 # Explicitly retain the actual verified OpenSSL executable even if a future
 # profile carries TLS without SMB. This reuses the existing signed IPTV
 # provider and exact bytes, not a replacement archive.
 iptv_lock=pathlib.Path(__file__).resolve().parents[1]/'iptv'/'inputs.json'
 openssl=next(x for x in json.loads(iptv_lock.read_text())['packages'] if x['name']=='openssl-util')
 n='openssl-util';v=openssl['version'];arc=n+'-'+v+'.apk';ip=ib/'packages'/arc;fp=feed/arc
 pp=ip if ip.is_file() else fp;chk(pp.is_file() and hashlib.sha256(pp.read_bytes()).hexdigest()==openssl['sha256'],'TLS OpenSSL provider changed')
 chk(n not in native_versions or (native_versions[n]==v and native_sha[n]==openssl['sha256']),'TLS OpenSSL provider collision')
 native_versions[n]=v;native_sha[n]=openssl['sha256'];provider_sources[n]='native-ib' if pp==ip else 'signed-index'

 for n,row in att['native_packages'].items():
  chk(row['source']=='native-ib' and (n not in native_versions or (native_versions[n]==row['version'] and native_sha[n]==row['archive_sha256'])),'TLS native provider conflict '+n)
  native_versions[n]=row['version'];native_sha[n]=row['archive_sha256'];provider_sources[n]='native-ib'
 overrides_tls=att['native_overrides'];chk(set(overrides_tls)=={'etc/init.d/uhttpd'} and overrides_tls['etc/init.d/uhttpd']['owner']=='uhttpd','unexpected TLS native override')
 chk(not set(overrides_tls)&set(native_overrides),'duplicate TLS native override')
 provider_specs.update(overrides_tls);native_overrides.update({rel:spec['owner'] for rel,spec in overrides_tls.items()})
 tls_payload={'etc/hotplug.d/iface/95-ponwrt-tls','etc/hotplug.d/ntp/95-ponwrt-tls','etc/init.d/ponwrt-tls','etc/uci-defaults/93-ponwrt-tls','lib/upgrade/ponwrt-tls.sh',
              'usr/lib/lua/luci/ponwrt_tls.lua','usr/lib/lua/luci/ponwrt_tls_lan.lua','usr/libexec/ponwrt-tls-control','usr/libexec/ponwrt-tls.lua','usr/libexec/rpcd/ponwrt.tls',
              'usr/share/luci/menu.d/ponwrt-management-tls.json','usr/share/rpcd/acl.d/luci-app-ponwrt-tls.json',BASIC+'tls.js'}
 chk(not paths&tls_payload,'duplicate TLS UI path');paths.update(tls_payload)
 payload_modes.update({rel:0o755 for rel in ('etc/init.d/ponwrt-tls','etc/uci-defaults/93-ponwrt-tls','usr/libexec/ponwrt-tls-control','usr/libexec/ponwrt-tls.lua','usr/libexec/rpcd/ponwrt.tls')})
else:chk(not (files/'usr/libexec/rpcd/ponwrt.tls').exists(),'V5 TLS native stage must run first')
# Reconcile the real owner list of each modified native file and retain the
# exact pinned native owner packages. Updater retains its own actual backend;
# no removing native locale/init/defaults/hooks or security ACL names.
for native,ver in native_versions.items():
 p=(feed if provider_sources.get(native)=='signed-index' else ib/'packages')/(native+'-'+ver+'.apk')
 chk(p.is_file() and not p.is_symlink(),'missing pinned native APK '+native)
 chk(hashlib.sha256(p.read_bytes()).hexdigest()==native_sha[native],'native archive hash mismatch '+native)
 meta=dump(p);i=meta['info'];chk((i['name'],i['version'])==(native,ver),'native package identity mismatch '+native)
 native_files=set()
 for row in meta['paths']:
  for ent in row.get('files',[]):
   native_files.add('/'.join(x for x in (row.get('name',''),ent['name']) if x))
 chk(not(paths&native_files),'basic UI ownership overlaps '+native)
 for rel,owner in native_overrides.items():
  if owner==native:chk(rel in native_files,'native override wrong owner '+rel)
manifest={}
for rel in sorted(paths):
 src=files/rel;chk(src.is_file() and not src.is_symlink(),'missing basic payload '+rel)
 dst=dest/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
 mode=src.stat().st_mode & 0o777;chk(mode==payload_modes.get(rel,0o644),'incorrect payload mode '+rel)
 if rel.endswith('.js'):subprocess.run(['node','-e',"new Function(require('fs').readFileSync(process.argv[1],'utf8'))",str(src)],check=True)
 if rel.endswith('.json'):json.loads(src.read_text())
 manifest[rel]={'sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'mode':f'{mode:04o}'}
overrides={}
for rel,owner in native_overrides.items():
 src=files/rel;chk(src.is_file() and not src.is_symlink(),'missing native hardened override '+rel)
 mode=src.stat().st_mode & 0o777
 spec=provider_specs.get(rel)
 if spec:
  chk(mode==int(spec['mode'],8) and hashlib.sha256(src.read_bytes()).hexdigest()==spec['sha256'],'native provider override drift '+rel)
  overrides[rel]=spec
 else:
  chk(mode==(0o755 if rel=='usr/libexec/package-manager-call' else 0o644),'incorrect native hardened override mode '+rel)
  overrides[rel]={'owner':owner,'sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'mode':f'{mode:04o}'}
lst=dest/'lib/apk/packages'/f'{name}.list';lst.parent.mkdir(parents=True,exist_ok=True);lst.write_text(''.join('/'+p+'\n' for p in sorted(paths)))
paths.add(str(lst.relative_to(dest)))
(work/'owned.txt').write_text(''.join(p+'\n' for p in sorted(paths)))
(work/'pin.txt').write_text(f'{name}={version}\n')
(work/'removed.txt').write_text('')
(work/'retained.txt').write_text(''.join(f'{n}={v}\n' for n,v in sorted(native_versions.items())))
(work/'native-overrides.json').write_text(json.dumps(overrides,indent=2,sort_keys=True)+'\n')
(work/'manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
# All native runtime, native ACL/key/locale/flash package dependencies are
# pulled by exact immutable APK pins; stock UI remains discoverable in Pro.
depends=['ponwrt-ui',*(n+'='+v for n,v in native_versions.items()),*sorted(runtime_dependencies-set(native_versions))]
args=[str(apk),'mkpkg','-I','name:'+name,'-I','version:'+version,'-I','arch:noarch','-I','depends:'+' '.join(depends),'-I','description:PonWrt independent basic system setup and native maintenance entry points','-I','license:Apache-2.0 AND MIT','-I','origin:'+name]
out=feed/(name+'-'+version+'.apk');chk(not out.exists(),'existing output package')
subprocess.run([fake,'--',*args,'-F',str(dest),'-o',str(out)],check=True,env=dict(os.environ,STAGING_DIR_HOST=str(host)))
d=dump(out);i=d['info'];chk((i['name'],i['version'],i['arch'])==(name,version,'noarch'),'new metadata mismatch')
chk(set(i['depends'])==set(depends) and not i.get('provides'),'dependency mismatch')
actual=set()
for row in d['paths']:
 for ent in [row]+row.get('files',[]):
  a=ent['acl'];chk(a['user']==a['group']=='root' and not (a['mode']&0o022),'incorrect packaged ownership')
 for ent in row.get('files',[]):actual.add('/'.join(x for x in (row.get('name',''),ent['name']) if x))
chk(actual==paths,'new ownership mismatch')
print('PASS',name,version,len(paths),'basic files; native package owners retained, exact override manifests')
