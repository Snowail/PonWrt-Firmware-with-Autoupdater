#!/usr/bin/env python3
"""Actual signed ARM64 UCI/Lua/nixio upgrade and redial reconciliation fixture.
Synthetic domains/addresses represent only the real-router configuration shape.
"""
from pathlib import Path
import os,sys,json,subprocess,tempfile,shutil
r=Path(sys.argv[1]).resolve();q=Path(sys.argv[2]).resolve();repo=Path(__file__).resolve().parents[1]
env={**os.environ,'LUA_PATH':f'{repo}/overlay/usr/lib/lua/?.lua;{r}/usr/lib/lua/?.lua;;','LUA_CPATH':f'{r}/usr/lib/lua/?.so;;'}
with tempfile.TemporaryDirectory() as td:
 t=Path(td);custom=t/'custom';custom.mkdir();(custom/'custom.conf').write_text('# empty fixture\n');cfg=t/'config';cfg.mkdir();delta=t/'delta';delta.mkdir();out=t/'runtime'
 for n in ('dhcp','smartdns','dae'):shutil.copyfile(r/'etc/config'/n,cfg/n)
 (cfg/'network').write_text("config interface 'lan'\n option ipaddr '192.168.8.1'\n")
 def uci(*a):return subprocess.check_output([q,'-L',r,r/'sbin/uci','-c',cfg,'-P',delta,*a],text=True).strip()
 def mutate(pkg,code,*args):
  script=t/'mut.lua';script.write_text("local c=require('uci').cursor(arg[1],arg[2]);local p=arg[3];"+code+";assert(c:save(p));assert(c:commit(p))")
  x=run(script,cfg,delta,pkg,*args);assert x.returncode==0,x.stderr
  f=delta/pkg
  if f.exists():f.unlink()
 def run(src,*args):return subprocess.run([q,'-L',r,r/'usr/bin/lua5.1',src,*map(str,args)],env=env,text=True,capture_output=True)
 # The script uses fixture-only path substitutions and synthetic ubus;
 # native libuci/nixio/SmartDNS model are unchanged.
 source=(repo/'overlay/usr/libexec/ponwrt-dns-adopt').read_text().replace("require('uci').cursor()","require('uci').cursor(arg[1],arg[2])").replace("arg[1]=='--reconcile'","arg[3]=='--reconcile'").replace("if arg[1] and not reconcile","if arg[3] and arg[3]~='' and not reconcile").replace("'/etc/config/'..pkg","arg[1]..'/'..pkg").replace("'/etc/smartdns/'..n",repr(str(custom)+'/')+"..n").replace("local conn=U.connect()","local conn=nil").replace("if not reconcile then must(os.execute(","if not reconcile then must(os.execute(")
 a=source.index("os.execute('/usr/bin/flock");b=source.index("==0)",a)
 source=source[:a]+"os.execute(arg[4] or 'true')"+source[b:]
 adopter=t/'adopt.lua';adopter.write_text(source)
 # Real shape: two native UDP resolvers, three exact fixed-address/local-only
 # pairs, and one compatible scoped forward to native resolver.
 mutate('smartdns',"local d; c:foreach(p,'smartdns',function(s)d=s['.name']end);assert(c:set(p,d,'enabled','1'));for _,addr in ipairs({'192.0.2.53','192.0.2.54'}) do local id=c:add(p,'server');for k,v in pairs({ip=addr,type='udp',port='53',enabled='1'}) do assert(c:set(p,id,k,v)) end end")
 mutate('dhcp',"local d;c:foreach(p,'dnsmasq',function(s)d=s['.name']end);assert(c:set(p,d,'server',{'/desk.example/','/nas.example/','/cam.example/','/corp.example/192.0.2.53#5353'}));assert(c:set(p,d,'address',{'/desk.example/192.168.8.21','/nas.example/192.168.8.22','/cam.example/192.168.8.23'}))")
 assert '/desk.example/' in uci('get','dhcp.@dnsmasq[0].server')
 old=[(cfg/n).read_bytes() for n in ('smartdns','dhcp')]
 res=run(adopter,cfg,delta,'','false');assert res.returncode==1,(res.returncode,res.stderr)
 assert old==[(cfg/n).read_bytes() for n in ('smartdns','dhcp')],res.stderr
 res=run(adopter,cfg,delta);assert res.returncode==10,(res.returncode,res.stderr)
 assert uci('get','dhcp.@dnsmasq[0].noresolv')=='1'
 assert uci('get','dhcp.@dnsmasq[0].server')=='/desk.example/ /nas.example/ /cam.example/ 127.0.0.1#6053',uci('get','dhcp.@dnsmasq[0].server')
 assert uci('get','dhcp.@dnsmasq[0].address')=='/desk.example/192.168.8.21 /nas.example/192.168.8.22 /cam.example/192.168.8.23'
 text=uci('show','smartdns');assert text.count("'address'")==3 and text.count('.local_scope=')==3 and 'corp.example' in text and 'taobao.com' in text,text
 now=[(cfg/n).read_bytes() for n in ('smartdns','dhcp')]
 assert run(adopter,cfg,delta).returncode==0 and now==[(cfg/n).read_bytes() for n in ('smartdns','dhcp')]
 # Professional added a conditional forward; automatic reconciliation imports
 # it, preserves all local pairs and removes only that raw dnsmasq entry.
 mutate('dhcp',"local d;c:foreach(p,'dnsmasq',function(s)d=s['.name']end);local v=c:get(p,d,'server');v[#v+1]='/new.example/192.0.2.56';assert(c:set(p,d,'server',v))")
 res=run(adopter,cfg,delta,'--reconcile');assert res.returncode==10,(res.returncode,res.stderr)
 assert '/new.example/' not in uci('get','dhcp.@dnsmasq[0].server')
 assert 'new.example' in uci('show','smartdns')
 now=[(cfg/n).read_bytes() for n in ('smartdns','dhcp')]
 assert run(adopter,cfg,delta,'--reconcile').returncode==0 and now==[(cfg/n).read_bytes() for n in ('smartdns','dhcp')]
 # Native address removed explicitly: metadata becomes disabled and never
 # reappears on repeated reconcile/redial.
 mutate('dhcp',"local d;c:foreach(p,'dnsmasq',function(s)d=s['.name']end);for _,k in ipairs({'server','address'}) do local v=c:get(p,d,k);local out={};for _,x in ipairs(v) do if not x:find('/desk.example/',1,true) then out[#out+1]=x end end;assert(c:set(p,d,k,out)) end")
 res=run(adopter,cfg,delta,'--reconcile');assert res.returncode==10,(res.returncode,res.stderr)
 now=[(cfg/n).read_bytes() for n in ('smartdns','dhcp')]
 assert run(adopter,cfg,delta,'--reconcile').returncode==0 and now==[(cfg/n).read_bytes() for n in ('smartdns','dhcp')]
 assert 'desk.example' not in uci('get','dhcp.@dnsmasq[0].address')
 assert 'desk.example' not in uci('get','dhcp.@dnsmasq[0].server')
 # Two distinct WAN redials, no UCI commits, no stale resolver or presets.
 sync=(repo/'overlay/usr/libexec/ponwrt-dns-sync').read_text().replace('/usr/libexec/ponwrt-dns-adopt --reconcile','/bin/true').replace('local path=M.path','local path=arg[1]').replace("~=path..'/managed.conf'","~='/tmp/ponwrt-dns/managed.conf'").replace("require('uci').cursor()","require('uci').cursor(arg[2],arg[3])")
 sync=sync.replace("local conn=U.connect();local dump=conn and conn:call('network.interface','dump',{}) or {}", """local conn=nil;local dump={interface={{interface='wan',up=true,l3_device='pppoe-wan',['dns-server']={arg[4]}},{interface='wan_6',up=true,dynamic=true,l3_device='pppoe-wan',['dns-server']={arg[5]}}}}""")
 syncfile=t/'sync.lua';syncfile.write_text(sync)
 for v4,v6 in (('192.0.2.81','2001:db8::81'),('192.0.2.82','2001:db8::82')):
  res=run(syncfile,out,cfg,delta,v4,v6);assert res.returncode==10,(res.returncode,res.stderr)
  generated=(out/'managed.conf').read_text();assert v4 in generated and v6 in generated and 'nameserver /taobao.com/' in generated
  assert now==[(cfg/n).read_bytes() for n in ('smartdns','dhcp')]
 assert '192.0.2.81' not in generated and '2001:db8::81' not in generated
 assert 'nameserver /corp.example/' in generated and 'nameserver /new.example/' in generated
 # Native generation with encrypted dedicated groups; no endpoint contacted.
 lua=t/'encrypted.lua';lua.write_text("""local m,ip=require('luci.ponwrt_dns'),require('luci.ip')
local rows={{['.type']='ponwrt-upstream',ip='192.0.2.53'},{['.type']='ponwrt-rule',kind='forward',domain='secure.example',target='tls://dns.example:853',enabled='1'},{['.type']='ponwrt-rule',kind='forward',domain='web.example',target='https://dns.example/dns-query',enabled='1'}}
local c,s=m.build({},rows,{},ip)
assert(c:find('server-tls tls://dns.example:853',1,true),c);assert(c:find('server-https https://dns.example:443/dns-query',1,true),c);assert(c:find('-bootstrap-dns',1,true),c);print(c)
""")
 res=run(lua);assert res.returncode==0,res.stderr
 print('PASS native encrypted URI generation, dedicated groups and explicit numeric bootstrap')
 print('PASS native ARM64 retained-upgrade adoption/rollback, exact local pairs, conditional migration, idempotent Professional reconcile, native deletion and two WAN+WAN_6 redials')
