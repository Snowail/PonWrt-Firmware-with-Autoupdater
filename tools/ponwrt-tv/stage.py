#!/usr/bin/env python3
"""Independent deterministic noarch V5 TV package; signed by final local feed.
Never generate device credentials, start services, fetch streams or assemble images.
"""
import hashlib,json,os,pathlib,shutil,subprocess as sp,sys
ib,files,feed,work=map(lambda p:pathlib.Path(p).resolve(),sys.argv[1:])
src=pathlib.Path(__file__).resolve().parents[2]/'package/ponwrt-tv';host=ib/'staging_dir/host';apk=host/'bin/apk';fake=host/'bin/fakeroot'
NAME,VERSION='ponwrt-tv','0.1.0-r11'
DEPS=['uhttpd','libustream-openssl','lua','luci-lib-nixio','luci-lib-jsonc','curl','openssl-util','nftables-json','ip-full','flock','bind-dig','libuci-lua','luci-app-ponwrt-iptv>=0.1.0-r6','ponwrt-ui-system>=3.2.0-r1','ponwrt-ui-services>=3.2.0-r1']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p):return json.loads(sp.check_output([str(apk),'adbdump','--format','json',str(p)]))
for row in json.loads((src/'vendor-lock.json').read_text()):
 for f,digest in row['files'].items():assert sha(src/'root/usr/share/ponwrt-tv/www/vendor'/f)==digest
assert work.is_absolute() and not work.exists();work.mkdir(parents=True)
payload=work/'payload';shutil.copytree(src/'root',payload)
(payload/'usr/share/ponwrt-tv/LICENSE').write_bytes((src/'LICENSE').read_bytes())
(payload/'usr/share/ponwrt-tv/vendor-lock.json').write_bytes((src/'vendor-lock.json').read_bytes())
# Native or already staged exact provider for every dependency (virtual SSL
# provider validated from actual metadata). No fake Provides/conflicts.
names={};providers={}
for dep in DEPS:
 n=dep.split('>=')[0];search='libustream-openssl20201210' if n=='libustream-openssl' else n
 paths=sorted([*feed.glob(search+'-*.apk'),*(ib/'packages').glob(search+'-*.apk')])
 actual=[]
 for p in paths:
  d=dump(p);i=d['info']
  if i['name']==search:actual.append((p,i))
 assert actual,('No provider',dep)
 if '>=' in dep:
  ver=dep.split('>=')[1]
  actual=[(p,i) for p,i in actual if sp.check_output([str(apk),'version','-t',i['version'],ver],text=True).strip() in ('=','>')]
 assert actual,(dep,'minimum version')
 # Local signed feed override preferred for derived packages; native else.
 p,i=next(((p,i) for p,i in actual if p.parent==feed),actual[0])
 if n!=search:assert n in [x.split('=')[0] for x in i.get('provides',[])],i
 providers[n]={'name':i['name'],'version':i['version'],'sha256':sha(p),'source':'local' if p.parent==feed else 'native-ib'}
 # Local providers can be unsigned until final ephemeral feed signing; content
 # names and exact source metadata remain checked. Final solver verifies trust.
paths={}
execs={'etc/init.d/ponwrt-tv','etc/hotplug.d/ntp/97-ponwrt-tv','etc/uci-defaults/96-ponwrt-tv','usr/bin/ponwrt-tv-sources','usr/libexec/ponwrt-tv.lua','usr/libexec/ponwrt-tv-service','usr/libexec/rpcd/ponwrt.tv','usr/share/ponwrt-tv/www/cgi-bin/tv-api'}
for p in sorted(payload.rglob('*')):
 assert not p.is_symlink()
 if p.is_file():
  rel=p.relative_to(payload).as_posix();assert not (files/rel).exists(),('Overlay collision',rel)
  mode=0o755 if rel in execs else 0o600 if rel=='etc/config/ponwrt_tv' else 0o644
  p.chmod(mode);paths[rel]={'sha256':sha(p),'mode':format(mode,'04o')}
assert execs<=set(paths)
assert "option enabled '0'" in (payload/'etc/config/ponwrt_tv').read_text() and "option access 'lan'" in (payload/'etc/config/ponwrt_tv').read_text()
assert not any(p.startswith('etc/rc.d/') or p.startswith('etc/ponwrt-tv/') or p.startswith('var/run/') or p.endswith(('.pem','.crt','.key','.m3u')) for p in paths)
# Validate native provider source path intersection only among selected deps
# and all existing staged local packages; final exact image checks total ownership.
for dep,sel in providers.items():
 base=(feed if sel['source']=='local' else ib/'packages')/(sel['name']+'-'+sel['version']+'.apk')
 for row in dump(base).get('paths',[]):
  for x in row.get('files',[]):
   rel=row['name'].strip('/')+'/'+x['name']
   assert rel not in paths,('Native owner collision',sel['name'],rel)
out=feed/f'{NAME}-{VERSION}.apk';assert not out.exists()
args=[fake,'--',apk,'mkpkg','-I',f'name:{NAME}','-I',f'version:{VERSION}','-I','arch:noarch','-I','depends:'+' '.join(DEPS),'-I','license:Apache-2.0','-I','description:PonWrt independent LAN-only IPTV PWA and authorized OTT client','-I',f'origin:{NAME}','-I','url:https://github.com/Snowail/PonWrt-Firmware-with-Autoupdater','-F',payload,'-o',out]
sp.run(list(map(str,args)),check=True,env={**os.environ,'STAGING_DIR_HOST':str(host)})
meta=dump(out);i=meta['info'];assert (i['name'],i['version'],i['arch'])==(NAME,VERSION,'noarch') and set(i['depends'])==set(DEPS) and not i.get('provides') and not meta.get('scripts')
actual={}
for row in meta['paths']:
 for o in [row]+row.get('files',[]):
  a=o['acl'];assert a['user']=='root' and a['group']=='root' and not a['mode']&0o022
 for o in row.get('files',[]):
  rel=row['name'].strip('/')+'/'+o['name'];actual[rel]=format(o['acl']['mode'],'04o')
assert actual=={p:x['mode'] for p,x in paths.items()},(set(actual)^set(paths))
(work/'pin.txt').write_text(f'{NAME}={VERSION}\n')
(work/'owned.txt').write_text(''.join(p+'\n' for p in sorted(paths)))
(work/'attestation.json').write_text(json.dumps({'name':NAME,'version':VERSION,'providers':providers,'owned':paths,'archive_sha256':sha(out),'archive_bytes':out.stat().st_size,'installed_size':i['installed-size']},indent=2)+'\n')
print(f'PASS {NAME} {VERSION}, {len(paths)} files exact root ownership/modes/no default service or key, {out.stat().st_size} APK bytes; all actual native/derived providers')
