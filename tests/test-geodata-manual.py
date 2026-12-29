#!/usr/bin/env python3
"""Isolated actual ARM64 Lua/RPC + DAE 2.1.3 routing parser; only HTTPS fixture
responses are mocked. Path/UID fixture substitution never targets live router."""
import argparse,hashlib,json,os,re,shutil,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--rootfs',type=Path,required=True)
p.add_argument('--qemu',required=True)
p.add_argument('--geoip',type=Path,required=True)
p.add_argument('--geosite',type=Path,required=True)
a=p.parse_args();root=a.rootfs.resolve()
source=Path(__file__).resolve().parents[1]/'overlay/usr/libexec/ponwrt-geodata.lua'
assets={k:getattr(a,k).resolve() for k in ('geoip','geosite')}
sha=lambda p:hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
h={k:sha(v) for k,v in assets.items()}
commit='041e1cb664ed8df4f91f9c329d07face2565a1ec';date='2026-12-29T04:19:52Z'
with tempfile.TemporaryDirectory(prefix='pg-geo-',dir='/tmp') as tmp:
 t=Path(tmp);conf=t/'etc/dae/config.dae';data=t/'usr/share/v2ray';md=t/'usr/share/ponwrt/geodata';P=t/'usr/local/share/dae';D=t/'etc/ponwrt-geodata';T=t/'tmp/ponwrt-geodata'
 for d in (conf.parent,data,md,T,P.parent):d.mkdir(parents=True,exist_ok=True)
 T.chmod(0o700);conf.write_text('global {\n log_level: info\n}\nrouting {\n dip(geoip:cn) -> direct\n domain(geosite:cn) -> direct\n fallback: must_direct\n}\n');conf.chmod(0o600)
 for k in assets:
  # Distinguish old bytes from candidate; old installed package remains intact.
  shutil.copyfile(root/'usr/share/v2ray'/f'{k}.dat',data/f'{k}.dat')
 # Distinct trusted old bytes, even if the installed root has today's pair.
 for k in assets:
  with (data/f'{k}.dat').open('ab') as f:f.write(b'\xa0\x06\x00')
 old={k:sha(data/f'{k}.dat') for k in assets}
 for k in assets:
  (md/f'{k}.json').write_text(json.dumps({'source':'MetaCubeX','date':'2026-12-28T04:19:52Z','size':(data/f'{k}.dat').stat().st_size,'sha256':old[k]}))
 (t/'pid').write_text('0');(t/'fail-start').write_text('0');(t/'restarts').write_text('0')
 init=t/'dae-init';init.write_text('''#!/bin/sh
set -eu
D="$(dirname "$0")"
case "$1" in
 stop) echo 0 > "$D/pid";;
 start) if [ "$(cat "$D/fail-start")" = 1 ]; then echo 0 > "$D/fail-start"; exit 1; fi
    n=$(cat "$D/restarts"); n=$((n+1)); echo "$n" > "$D/restarts"; echo $((8000+n)) > "$D/pid";;
 *) exit 1;;
esac
''');init.chmod(0o755)
 mock=t/'curl'
 mock.write_text("""#!/usr/bin/env python3
import sys,shutil,os
from pathlib import Path
a=sys.argv[1:];p=Path(a[a.index('--output')+1]);u=a[-1]
assert '--proto' in a and '=https' in a and '--max-filesize' in a
root=Path(__file__).parent;mode=(root/'mode').read_text()
if u.endswith('/commits/release.atom'):
 p.write_text('<feed><id>tag:github.com,2008:/MetaCubeX/meta-rules-dat/commits/release</id><entry><id>tag:github.com,2008:Grit::Commit/'+os.environ['COMMIT']+'</id><updated>'+os.environ['DATE']+'</updated></entry></feed>')
elif u.startswith('https://github.com/MetaCubeX/meta-rules-dat/releases/download/latest/'):
 k=u.split('/')[-1].split('.')[0];assert k in ('geoip','geosite')
 p.write_text((('0'*64) if mode=='bad-site-hash' and k=='geosite' else os.environ['HASH_'+k])+'  '+k+'.dat\\n')
elif u.startswith('https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/'+os.environ['COMMIT']+'/'):
 k=u.split('/')[-1].split('.')[0];assert k in ('geoip','geosite')
 if mode=='missing-site' and k=='geosite':sys.exit(1)
 shutil.copyfile(os.environ['ASSET_'+k],p)
else:raise RuntimeError(u)
""");mock.chmod(0o755)
 dae=t/'dae';dae.write_text('#!/bin/sh\nexec '+a.qemu+' -L '+str(root)+' '+str(root/'usr/bin/dae')+' "$@"\n');dae.chmod(0o755)
 lua=t/'worker.lua';s=source.read_text()
 # Confine every mutable/asset path, plus native root ownership checks, to
 # this temporary fixture. Actual code logic, filesystem atomic rename and
 # validator are unchanged; installed production scripts are untouched.
 for oldp,newp in [('/etc/ponwrt-geodata',str(D)),('/usr/local/share/dae',str(P)),('/tmp/ponwrt-geodata',str(T)),('/usr/share/v2ray/',str(data)+'/'),('/usr/share/ponwrt/geodata/',str(md)+'/'),('/root/.local/share/dae/',str(t/'root/.local/share/dae')+'/'),('/usr/local/share',str(P.parent)),('/usr/bin/curl',str(mock)),('/usr/bin/dae',str(dae)),('/bin/sync','/bin/true'),('/etc/init.d/dae',str(init)),('/bin/sleep','/bin/true')]:
  # Restrict to quoted literal occurrences, avoiding double prefix substitution.
  s=s.replace("'"+oldp+"'","'"+newp+"'")
 def pattern(x):return re.sub(r'([%^$().[\]*+?\-])',r'%\1',str(x))
 s=s.replace('^/etc/ponwrt%-geodata/gen%-%w+$','^'+pattern(D)+'/gen%-%w+$')
 s=s.replace('^(/etc/ponwrt%-geodata/gen%-%w+)%s*$','^('+pattern(D)+'/gen%-%w+)%s*$')
 s=s.replace("local p=U.cursor():get('dae','config','config_file') or '/etc/dae/config.dae'","local p='"+str(conf)+"'")
 s=s.replace('^/etc/dae/[%w_/%-]+%.dae$','^'+pattern(conf.parent)+'/[%w_/%-]+%.dae$')
 s=s.replace('s.uid==0','(s.uid==0 or s.uid=='+str(os.getuid())+')').replace('s.uid~=0','(s.uid~=0 and s.uid~='+str(os.getuid())+')')
 launcher=t/'lua';launcher.write_text('#!/bin/sh\nexec '+a.qemu+' -L '+str(root)+' '+str(root/'usr/bin/lua5.1')+' "$@"\n');launcher.chmod(0o755)
 s=s.replace("'/usr/bin/lua5.1','/usr/libexec/ponwrt-geodata.lua'","'"+str(launcher)+"','"+str(lua)+"'")
 s=s.replace("'/var/lock/ponwrt-geodata.lock'","'"+str(t/'lock')+"'").replace("'/var/lock/ponwrt-dae-mutate.lock'","'"+str(t/'mut-lock')+"'")
 # Real Lua/parser; only isolate ubus procd service list to a mock PID.
 fixture_lua="""package.preload.ubus=function()return {connect=function()return {call=function()local f=io.open('PIDFILE');local n=tonumber(f:read('*a'));f:close();return {dae={instances={config={pid=n,running=n>0,command={'DAECMD','run','--config','CONF'}}}}} end,close=function()end}end}end
""".replace('PIDFILE',str(t/'pid')).replace('DAECMD',str(dae)).replace('CONF',str(conf))
 lua.write_text(fixture_lua+s.replace('#!/usr/bin/lua5.1\n',''))
 env={**os.environ,'LUA_PATH':str(root/'usr/lib/lua/?.lua')+';;','LUA_CPATH':str(root/'usr/lib/lua/?.so')+';;','COMMIT':commit,'DATE':date,**{'HASH_'+k:v for k,v in h.items()},**{'ASSET_'+k:str(v) for k,v in assets.items()}}
 cmd=[a.qemu,'-L',str(root),str(root/'usr/bin/lua5.1'),str(lua)]
 def run(args,input_=None):
  return subprocess.check_output(cmd+args,input=input_,env=env,text=True)
 def worker(id,mode):
  (t/'mode').write_text(mode);run(['worker',str(id)])
  return json.loads(run(['call','status']))
 assert json.loads(run(['call','update'],json.dumps({'accept':False})))['ok']==False
 st=json.loads(run(['call','status']));assert st['geoip']['updatable'] is True and st['geosite']['updatable'] is True,st
 print('PASS packaged MetaCubeX trusted hash strings normalize to actual updatable=true')
 for i,mode in enumerate(('bad-site-hash','missing-site'),1):
  st=worker(i,mode);assert st.get('job',{}).get('state')=='error',st
  assert not P.exists() and not P.is_symlink()
  assert {k:sha(data/f'{k}.dat') for k in assets}==old
 print('PASS native GeoData checksum or second-download failure changes neither file')
 # Real parser rejects candidate if selected config references absent group.
 original=conf.read_text();conf.write_text(original.replace('geoip:cn','geoip:ponwrt-nonexistent'))
 st=worker(3,'ok');assert st['job']['state']=='error' and st['job']['error']=='validate',st
 assert not P.is_symlink();conf.write_text(original)
 print('PASS native DAE parser rejects current configuration incompatible with candidate')
 # Running DAE: one-shot start failure restores package pointer and old service.
 (t/'pid').write_text('9000');(t/'fail-start').write_text('1')
 st=worker(31,'ok');assert st['job']['state']=='error' and st['job']['error']=='service',st
 assert not P.is_symlink() and int((t/'pid').read_text())>0
 print('PASS running DAE restart failure restores previous pair and recovers service')
 prior_restarts=int((t/'restarts').read_text())
 st=worker(4,'ok');assert st['job']['state']=='done',st
 assert int((t/'restarts').read_text())==prior_restarts+1 and int((t/'pid').read_text())>0
 print('PASS validated atomic pair triggers exactly one controlled DAE restart while running')
 assert P.is_symlink();gen=P.resolve()
 assert {k:sha(P/f'{k}.dat') for k in assets}==h
 assert {k:sha(data/f'{k}.dat') for k in assets}==old
 assert st['geoip']['date']==st['geosite']['date']==date
 print('PASS actual successful joint atomic generation pointer, dates, unmodified native package data')
 st=worker(5,'ok');assert st['job']['state']=='unchanged' and P.resolve()==gen,st
 st=worker(51,'bad-site-hash');assert st['job']['state']=='error' and P.resolve()==gen,st
 assert {k:sha(P/f'{k}.dat') for k in assets}==h
 print('PASS failed future update preserves entire previous managed generation')
 (conf.parent/'geoip.dat').write_bytes(b'custom')
 st=worker(6,'ok');assert st['job']['state']=='error' and st['job']['error']=='custom',st
 assert P.resolve()==gen and (conf.parent/'geoip.dat').read_bytes()==b'custom'
 print('PASS unchanged pair and custom per-config database preserved')

 (conf.parent/'geoip.dat').unlink()
 # The actual fork + detached flock worker RPC launch and status polling.
 (t/'mode').write_text('ok')
 launched=json.loads(run(['call','update'],json.dumps({'accept':True})))
 assert launched['ok'],launched
 import time
 for _ in range(100):
  st=json.loads(run(['call','status']))
  if st.get('job',{}).get('id')==launched['id'] and st['job']['state']!='running':break
  time.sleep(.1)
 assert st['job']['id']==launched['id'] and st['job']['state']=='unchanged',st
 print('PASS administrator RPC launches actual detached flock worker and returns completion status')
 # Default asset lookup, without forcing DAE_LOCATION_ASSET, resolves the
 # activated generation through its XDG data directory.
 valenv={**env,'XDG_DATA_DIRS':str(P.parent),'XDG_DATA_HOME':str(t/'root/.local/share')}
 subprocess.run([a.qemu,'-L',str(root),str(root/'usr/bin/dae'),'validate','-c',str(conf)],env=valenv,check=True)
 print('PASS native DAE normal XDG asset lookup through atomic pointer')
