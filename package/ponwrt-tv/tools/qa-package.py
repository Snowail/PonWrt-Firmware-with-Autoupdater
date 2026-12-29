#!/usr/bin/env python3
"""Make a local unsigned noarch QA APK, never install, publish or assemble firmware.
The deployment path must use normal OpenWrt package signing/approved feed.
"""
import argparse, hashlib, json, os, pathlib, shutil, subprocess as sp, tempfile
p=argparse.ArgumentParser();p.add_argument('--ib',type=pathlib.Path,required=True);p.add_argument('--rootfs',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
src=pathlib.Path(__file__).resolve().parents[1];host=a.ib.resolve()/'staging_dir/host';apk=host/'bin/apk';fake=host/'bin/fakeroot'
if 'PKG_RELEASE:=2' not in (src/'Makefile').read_text():raise SystemExit('Integrated package: use tools/ponwrt-tv/stage.py; independent unsigned r2 QA only on experimental branch.')
name='ponwrt-tv';version='0.1.0-r2';deps=['uhttpd','libustream-openssl','lua','luci-lib-nixio','luci-lib-jsonc','curl','openssl-util','nftables-json','ip-full','flock','bind-dig','luci-app-ponwrt-iptv>=0.1.0-r4']
for row in json.loads((src/'vendor-lock.json').read_text()):
 for f,sha in row['files'].items():
  assert hashlib.sha256((src/'root/usr/share/ponwrt-tv/www/vendor'/f).read_bytes()).hexdigest()==sha
# Parse actual rootfs installed APK database. Ensure dependency providers exist
# and no new module path shadows an existing native component.
db=(a.rootfs/'lib/apk/db/installed').read_text()
provides=set();names={};owners={}
for block in db.split('\n\n'):
 pkg=next((l[2:] for l in block.splitlines() if l.startswith('P:')),None)
 if not pkg:continue
 ver=next(l[2:] for l in block.splitlines() if l.startswith('V:'));names[pkg]=ver;provides.add(pkg)
 cur=''
 for line in block.splitlines():
  if line.startswith('p:'):provides.update(x.split('=')[0] for x in line[2:].split())
  if line.startswith('F:'):cur=line[2:]
  if line.startswith('R:'):owners['/'+cur+'/'+line[2:]]=pkg
assert all(d.split('>=')[0] in provides for d in deps),set(deps)-provides
assert sp.run([apk,'version','-t',names['luci-app-ponwrt-iptv'],'0.1.0-r4'],stdout=sp.PIPE,text=True,check=True).stdout.strip() in {'=','>'}
out=a.output.resolve();assert not out.exists() and out.name==name+'-'+version+'.apk';out.parent.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(prefix='ponwrt-tv-pkg-') as tmp:
 payload=pathlib.Path(tmp)/'payload';shutil.copytree(src/'root',payload)
 assert all(not x.is_symlink() for x in payload.rglob('*'))
 installed=sorted('/'+str(x.relative_to(payload)) for x in payload.rglob('*') if x.is_file())
 assert not set(installed)&owners.keys(),set(installed)&owners.keys()
 # Native scripts retain UID0 from authenticated IB fakeroot. Source is disabled,
 # no init-start/enable hook in QA APK; actual SDK build has default postinst.
 (payload/'usr/share/ponwrt-tv/LICENSE').write_bytes((src/'LICENSE').read_bytes())
 (payload/'usr/share/ponwrt-tv/vendor-lock.json').write_bytes((src/'vendor-lock.json').read_bytes())
 args=[fake,'--',apk,'mkpkg','-I','name:'+name,'-I','version:'+version,'-I','arch:noarch','-I','license:Apache-2.0','-I','depends:'+' '.join(deps),'-I','description:Independent experimental LAN-only IPTV PWA','-I','origin:'+name,'-I','url:https://github.com/Snowail/PonWrt-Firmware-with-Autoupdater','-F',payload,'-o',out]
 sp.run(list(map(str,args)),check=True,env={**os.environ,'STAGING_DIR_HOST':str(host)})
 meta=json.loads(sp.check_output([apk,'adbdump','--format','json',out]))
 i=meta['info'];assert i['name']==name and i['arch']=='noarch' and i['version']==version and set(i['depends'])==set(deps)
 actual=set()
 for row in meta['paths']:
  for obj in [row]+row.get('files',[]):
   acl=obj['acl'];assert acl['user']=='root' and acl['group']=='root' and not acl['mode']&0o022
  for x in row.get('files',[]):actual.add('/'+row['name'].strip('/')+'/'+x['name'])
 assert '/usr/share/ponwrt-tv/www/cgi-bin/tv-api' in actual
 assert not any(x.startswith('/www/') or '/rpcd/' in x or '/luci/' in x for x in actual)
 assert not meta.get('scripts')
 print('PASS local unsigned APK, exact providers in V4 rootfs, root-owned, no native file collision, no install hooks; payload files',len(actual),'installed-size',i['installed-size'],'apk compressed bytes',out.stat().st_size,'sha256',hashlib.sha256(out.read_bytes()).hexdigest())
