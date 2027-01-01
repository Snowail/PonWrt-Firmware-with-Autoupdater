#!/usr/bin/env python3
"""Execute production compatibility inventory in the actual ARM64 Lua+JSON environment.
Only filesystem reads of immutable fixture metadata are remapped; no scripts or network.
"""
import argparse,json,os,pathlib,subprocess,tempfile
repo=pathlib.Path(__file__).resolve().parents[1];rpc=repo/'overlay/usr/libexec/rpcd/ponwrt.ui'
P=argparse.ArgumentParser();P.add_argument('--qemu',required=True,type=pathlib.Path);P.add_argument('--rootfs',required=True,type=pathlib.Path);a=P.parse_args()
r=a.rootfs.resolve();q=a.qemu.resolve();env={**os.environ,'LUA_CPATH':str(r/'usr/lib/lua/?.so'),'LUA_PATH':str(r/'usr/lib/lua/?.lua')}
SHIM=r'''
local source,root=arg[1],arg[2]
local original=io.open
local fs=require('nixio.fs')
local function allowed(p)
 assert(p=='/lib/apk/db/installed' or p=='/rom/lib/apk/db/installed' or
   p:match('^/usr/share/luci/menu%.d/[a-zA-Z0-9_.-]+%.json$') or
   p:match('^/rom/usr/share/luci/menu%.d/[a-zA-Z0-9_.-]+%.json$'), 'unexpected read '..p)
 return root..p
end
local nfs=fs.lstat
fs.lstat=function(p)
 local st=nfs(allowed(p));if st then st.uid=0 end;return st
end
io.open=function(p,m) assert(m=='rb');return original(allowed(p),m) end
io.popen=function()error('no commands') end;os.execute=io.popen
arg={arg[3],arg[4],arg[5]};assert(loadfile(source))()
'''
acl=json.loads((repo/'overlay/usr/share/rpcd/acl.d/ponwrt-ui-inventory.json').read_text())
assert acl=={'ponwrt-ui-inventory':{'description':'Read installed application compatibility inventory','read':{'ubus':{'ponwrt.ui':['inventory']}}}}
menu=json.loads((repo/'overlay/usr/share/luci/menu.d/luci-app-ponwrt-maintenance.json').read_text())
assert 'ponwrt-ui-inventory' in menu['admin/system/compatibility']['depends']['acl']
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shim=d/'shim.lua';shim.write_text(SHIM)
 for prefix in ['','rom']:
  (d/prefix/'lib/apk/db').mkdir(parents=True)
  (d/prefix/'usr/share/luci/menu.d').mkdir(parents=True)
 def write(prefix,path,s):
  dest=d/prefix/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(s if isinstance(s,str) else json.dumps(s))
 def run(*args,ok=True):
  c=subprocess.run([str(q),'-L',str(r),str(r/'usr/bin/lua5.1'),str(shim),str(rpc),str(d),*args],env=env,input='{"path":"/etc/shadow","command":"sh"}',text=True,capture_output=True,timeout=10)
  assert (c.returncode==0)==ok,c.stderr
  return json.loads(c.stdout) if ok else None
 assert run('list')=={'inventory':{}}
 run('call','unexpected',ok=False);run('call','inventory','/etc/shadow',ok=False)
 assert run('call','inventory')['error']=='inventory-unavailable'
 def row(n,version,files):
  return '\n'.join(['C:test','P:'+n,'V:'+version,*[s for f,rs in files.items() for s in ['F:'+f,*['R:'+x for x in rs]]]])+'\n\n'
 modern=row('luci-app-modern','2.3-r1',{'usr/share/luci/menu.d':['modern.json'],'www/luci-static/resources/view/modern':['overview.js']})
 old=row('luci-app-controller-only','1.0-r1',{'usr/lib/lua/luci/controller/vendor':['old.lua']})
 legacy=row('luci-app-old-template','1.1-r1',{'usr/share/luci/menu.d':['legacy.json'],'usr/lib/lua/luci/model/cbi':['old.lua']})
 broken=row('luci-app-broken','1.1-r1',{'usr/share/luci/menu.d':['broken.json']})
 built=row('ponwrt-ui-system','2.0.0-r1',{'usr/share/luci/menu.d':['own.json'],'www/luci-static/resources/view/ponwrt':['own.js']})
 spoof=row('luci-app-spoof','3-r1',{'usr/share/luci/menu.d':['../../etc/shadow']})
 same=row('ponwrt-ui-network','0.1.0-r1',{'usr/share/luci/menu.d':['net.json']})
 own={'admin/system/own':{'title':'Built in','action':{'type':'view','path':'ponwrt/own'}}}
 net={'admin/network/own':{'title':'Net','action':{'type':'view','path':'ponwrt/network'}}}
 write('','lib/apk/db/installed',modern+old+legacy+broken+built+spoof+same.replace('0.1.0-r1','0.2.0-r1'))
 write('rom','lib/apk/db/installed',built+same)
 write('','usr/share/luci/menu.d/modern.json',{'admin/services/modern':{'title':'Modern','action':{'type':'view','path':'modern/overview'}}})
 write('','usr/share/luci/menu.d/legacy.json',{'admin/services/old':{'title':'Legacy','action':{'type':'cbi','path':'old'}}})
 # Symlinked metadata must never be followed.
 (d/'usr/share/luci/menu.d/broken.json').symlink_to('/etc/shadow')
 write('rom','usr/share/luci/menu.d/own.json',own);write('rom','usr/share/luci/menu.d/net.json',net)
 s=run('call','inventory');apps={x['name']:x for x in s['apps']}
 assert s['ok'] and s['romAvailable'] and s['partial'] and len(apps)==5,s
 assert apps['luci-app-controller-only']['luaController'] and not apps['luci-app-controller-only']['jsFiles'] and apps['luci-app-controller-only']['menuFiles']==0
 assert apps['luci-app-modern']['jsRoutes']==1 and apps['luci-app-modern']['jsFiles']
 assert apps['luci-app-old-template']['nativeCBI'] and apps['luci-app-old-template']['legacyRoutes']==1
 assert apps['luci-app-broken']['invalidMenus']==1 and apps['luci-app-spoof']['menuFiles']==0
 assert s['firstParty']==[{'route':'admin/system/own','kind':'view','path':'ponwrt/own','owner':'ponwrt-ui-system'}],s
 # Actual previous MD installed database and owned file declarations.
 actual=(r/'lib/apk/db/installed').read_text();write('','lib/apk/db/installed',actual);write('rom','lib/apk/db/installed',actual)
 for prefix in ['','rom']:
  for f in (r/'usr/share/luci/menu.d').glob('*.json'):
   p=d/prefix/'usr/share/luci/menu.d'/f.name
   if not p.exists() and not p.is_symlink():p.write_text(f.read_text())
 s=run('call','inventory');apps={x['name']:x for x in s['apps']}
 assert s['ok'] and 'luci-app-ddns' in apps and apps['luci-app-ddns']['jsFiles'] and apps['luci-app-ddns']['jsRoutes']>=1
 assert len(s['firstParty'])>=5 and all(x['owner'] in ['luci-base','luci-mod-status','luci-mod-network'] for x in s['firstParty'])
 real_count=len(apps);route_count=len(s['firstParty'])
 # Oversize DB must never produce fake empty-success result.
 write('','lib/apk/db/installed','X'*(2*1024*1024+1));assert not run('call','inventory')['ok']
 print('PASS ARM64 Lua production fixed inventory, legacy no-route/modern/CBI, symlink/traversal rejection, version-matched ROM routes, actual previous MD database',real_count,'apps and',route_count,'built-in route declarations, bounds and ACL.')
