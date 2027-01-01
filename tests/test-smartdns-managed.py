#!/usr/bin/env python3
"""Exact ARM64 libuci, Lua, SmartDNS/dnsmasq parser and fresh/keepconfig fixtures."""
import argparse,os,subprocess,tempfile,shutil,re,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('rootfs',type=Path);p.add_argument('qemu',type=Path);a=p.parse_args();root=a.rootfs.resolve();q=a.qemu.resolve();repo=Path(__file__).resolve().parents[1]
env={**os.environ,'LUA_PATH':f'{root}/usr/lib/lua/?.lua;{repo}/overlay/usr/lib/lua/?.lua;;','LUA_CPATH':f'{root}/usr/lib/lua/?.so;;'}
def arm(exe,*args,**kw):return subprocess.run([q,'-L',root,root/exe,*map(str,args)],check=True,text=True,env=env,**kw)
with tempfile.TemporaryDirectory() as td:
 t=Path(td);cfg=t/'config';cfg.mkdir();(t/'state').mkdir()
 wrapper=t/'uci';wrapper.write_text('#!/bin/sh\nexec "'+str(q)+'" -L "'+str(root)+'" "'+str(root/'sbin/uci')+'" -c "'+str(cfg)+'" -P "'+str(t/'state')+'" "$@"\n');wrapper.chmod(0o755)
 init=t/'init';init.write_text('#!/bin/sh\n[ "$1" = enable ] && exit 0\n[ "${FAIL_START:-0}" = 0 ]\n');init.chmod(0o755)
 migration=(repo/'overlay/etc/uci-defaults/96-ponwrt-smartdns').read_text().replace('/usr/libexec/ponwrt-dns-adopt','/bin/true').replace('/etc/config/smartdns',str(cfg/'smartdns')).replace('/etc/init.d/ponwrt-dns',str(init)).replace('/etc/smartdns/',str(root/'etc/smartdns')+'/')
 script=t/'migration';script.write_text(migration);e={**env,'PATH':str(t)+':'+os.environ['PATH']}
 def reset():
  for f in (t/'state').iterdir():f.unlink()
  for n in ('smartdns','dhcp','dae'):shutil.copyfile(root/'etc/config'/n,cfg/n)
 def run(fail=False):
  return subprocess.run(['sh',script],env={**e,'FAIL_START':'1' if fail else '0'},capture_output=True,text=True)
 def uci(*args):return subprocess.check_output([wrapper,*args],text=True).strip()
 reset();r=run();assert not r.returncode,r.stderr;assert uci('get','smartdns.@smartdns[0].enabled')=='1'
 assert uci('get','dhcp.@dnsmasq[0].server')=='127.0.0.1#6053'
 assert uci('get','dhcp.@dnsmasq[0].noresolv')=='1'
 assert uci('get','dhcp.@dnsmasq[0].resolvfile')=='/etc/ponwrt-smartdns-empty.resolv'
 assert uci('get','dhcp.@dnsmasq[0].rebind_protection')=='1'
 assert uci('get','smartdns.ponwrt_default_dnspod.ip')=='119.29.29.29'
 assert uci('get','smartdns.ponwrt_default_114.ip')=='114.114.114.114'
 assert uci('get','smartdns.ponwrt_default_taobao.domain')=='taobao.com'
 assert uci('get','smartdns.ponwrt_default_taobao.target')=='223.5.5.5'
 assert uci('get','smartdns.ponwrt_policy.presets_initialized')=='1'
 assert uci('get','smartdns.@smartdns[0].conf_files')=='/etc/ponwrt-smartdns-failclosed.conf /tmp/ponwrt-dns/managed.conf'
 after=[(cfg/n).read_bytes() for n in ('smartdns','dhcp','dae')]
 assert not run().returncode and after==[(cfg/n).read_bytes() for n in ('smartdns','dhcp','dae')]
 # Simulate a later boot/keep-config upgrade after intentional deletion.
 for sid in ('ponwrt_default_dnspod','ponwrt_default_114','ponwrt_default_taobao'):uci('delete','smartdns.'+sid)
 uci('commit','smartdns');edited=(cfg/'smartdns').read_bytes();assert not run().returncode and edited==(cfg/'smartdns').read_bytes()
 assert 'ponwrt_default_' not in uci('show','smartdns')
 for command in [('add_list','dhcp.@dnsmasq[0].address=/taobao.com/192.168.1.2'),('add_list','dhcp.@dnsmasq[0].server=/taobao.com/192.0.2.53'),('set','smartdns.@smartdns[0].enabled=1'),('add_list','dhcp.@dnsmasq[0].server=/corp.example/127.0.0.1#5353'),('set','dae.config.enabled=1'),('set','smartdns.@smartdns[0].conf_files=/etc/custom.conf')]:
  reset();uci(*command);uci('commit');before=[(cfg/n).read_bytes() for n in ('smartdns','dhcp','dae')];r=run();assert not r.returncode,r.stderr;assert before==[(cfg/n).read_bytes() for n in ('smartdns','dhcp','dae')],command
 reset(); rr=run(fail=True); assert rr.returncode==1,rr.stderr;assert uci('get','smartdns.@smartdns[0].enabled')=='0',(rr.stderr,uci('show','smartdns'),uci('show','dhcp'));assert uci('get','dhcp.@dnsmasq[0].resolvfile')=='/tmp/resolv.conf.d/resolv.conf.auto'
 print('PASS exact ARM64 UCI fresh/default adoption, scoped preserved custom/DAE, idempotent retained config, failure rollback')
 lua=t/'fixture.lua';lua.write_text("""
local m,ip=require('luci.ponwrt_dns'),require('luci.ip')
local rows={
 {['.type']='ponwrt-upstream',ip='203.0.113.53'},
 {['.type']='ponwrt-upstream',ip='192.0.2.53'},
 {['.type']='ponwrt-upstream',ip='127.0.0.1'},
 {['.type']='ponwrt-rule',kind='forward',domain='corp.example',target='2001:db8::53#5353',enabled='1'},
 {['.type']='ponwrt-rule',kind='forward',domain='disabled.example',target='192.0.2.4',enabled='0'},
 {['.type']='ponwrt-rule',kind='forward',domain='bad /config',target='192.0.2.4',enabled='1'},
 {['.type']='ponwrt-rule',kind='forward',domain='loop.example',target='127.0.0.1#6053',enabled='1'}}
local dump={interface={
 {interface='lan',up=true,['ipv4-address']={{address='192.0.2.1'}},['dns-server']={'192.0.2.99'}},
 {interface='wan',up=true,proto='pppoe',device='pon0.81',l3_device='pppoe-wan',['ipv4-address']={{address='198.51.100.2'}},route={{target='0.0.0.0',nexthop='198.51.100.1'}},['dns-server']={'192.0.2.53','192.0.2.45','127.0.0.1','198.51.100.1','192.0.2.1','169.254.0.1','224.1.1.1'}},
 {interface='wan_6',up=true,dynamic=true,l3_device='pppoe-wan',['ipv6-address']={{address='2001:db8::4'}},route={{target='::',nexthop='2001:db8::1'}},['dns-server']={'2001:db8::53','2001:0db8:0:0:0:0:0:53','2001:db8::1','2001:db8::4','::1','fe80::1','ff02::1','::ffff:192.0.2.2'}},
 {interface='wan6',up=false,['dns-server']={'198.51.100.22'}}}}
local c,s=m.build({exclude={'192.0.2.45'}},rows,dump,ip,{'10.0.0.1'})
assert(#s.servers==3,c);assert(#s.learned==3,c);assert(c:find('nameserver /corp.example/ponwrt_1',1,true),c);assert(c:find('server [2001:db8::53]:5353 -group ponwrt_1 -exclude-default-group',1,true),c)
for _,v in ipairs({'192.0.2.45','192.0.2.99','127.0.0.1','198.51.100.1','192.0.2.1','169.254','224.1','2001:db8::1','2001:db8::4','fe80','disabled.example','bad /config','loop.example'}) do assert(not c:find(v,1,true),v..' '..c) end
local f,st=m.build({}, {}, {}, ip);assert(#st.servers==0 and st.no_upstream and not f:find('server ',1,true))
local presets={{['.type']='ponwrt-upstream',ip='119.29.29.29'},{['.type']='ponwrt-upstream',ip='114.114.114.114'},{['.type']='ponwrt-rule',kind='forward',domain='taobao.com',target='223.5.5.5',enabled='1'}}
local pc,ps=m.build({},presets,{interface={{interface='wan',up=true,['dns-server']={'192.0.2.53','223.5.5.5','119.29.29.29'}}}},ip)
assert(#ps.servers==3 and pc:find('server 119.29.29.29\\n',1,true) and pc:find('server 114.114.114.114\\n',1,true))
assert(pc:find('server 223.5.5.5 -group ponwrt_1 -exclude-default-group',1,true) and pc:find('nameserver /taobao.com/ponwrt_1',1,true))
assert(not pc:find('server 223.5.5.5\\n',1,true),pc)
-- Exact official quick-add endpoints must produce native usable servers,
-- including compressed IPv6. No unverified 114 IPv6 is invented.
local vendors={'223.5.5.5','223.6.6.6','2400:3200::1','2400:3200:baba::1','119.29.29.29','2402:4e00::','2402:4e00:1::','114.114.114.114','114.114.115.115','1.1.1.1','1.0.0.1','2606:4700:4700::1111','2606:4700:4700::1001'}
local vr={};for _,server in ipairs(vendors) do vr[#vr+1]={['.type']='ponwrt-upstream',ip=server,proto='udp',port='53'} end
local vc,vs=m.build({},vr,{},ip);assert(#vs.servers==#vendors,vc)
for _,server in ipairs(vendors) do assert(vc:find('server '..server..'\\n',1,true),server..' '..vc) end
-- Removing the presets does not reinsert them; no directed-only implicit default.
local nc,ns=m.build({}, {presets[3]}, {},ip);assert(ns.no_upstream and not nc:find('223.5.5.5',1,true))

dump.interface[2]['dns-server']={'192.0.2.88'};local new,st=m.build({},rows,dump,ip);assert(new~=c and new:find('192.0.2.88',1,true),new)
print(c);print("PONWRT_TEST_VENDOR_SPLIT");print(vc)
""")
 result=arm('usr/bin/lua5.1',lua,capture_output=True);conf,vendor_conf=result.stdout.split("PONWRT_TEST_VENDOR_SPLIT\n")
 print('PASS exact ARM64 Lua IP and domain validation, learned PPPoE WAN/wan_6 aliases IPv4/IPv6, canonical dedupe, router/gateway/multicast/local exclusions, disabled rules, factory presets, no hidden defaults and update')
 # Actual sync file generation with real ARM64 Lua/nixio/libuci. Only ubus
 # network dump is synthetic; mount/config paths stay inside temporary fixtures.
 reset();assert not run().returncode
 sync=(repo/'overlay/usr/libexec/ponwrt-dns-sync').read_text().replace("/usr/libexec/ponwrt-dns-adopt --reconcile","/bin/true").replace('local path=M.path','local path=arg[1]').replace("~=path..'/managed.conf'","~='/tmp/ponwrt-dns/managed.conf'").replace("require('uci').cursor()","require('uci').cursor(arg[2],arg[3])")
 sync=sync.replace("local conn=U.connect();local dump=conn and conn:call('network.interface','dump',{}) or {}", """local conn=nil;local dump={interface={{interface='wan',up=true,l3_device='pppoe-wan',['dns-server']={arg[4]}},{interface='wan_6',up=true,dynamic=true,l3_device='pppoe-wan',['dns-server']={'2001:db8::53'}}}}""")
 syncfile=t/'sync.lua';syncfile.write_text(sync);outpath=t/'managed'
 # The real helper enforces uid=0. The GitHub-hosted fixture is already
 # root inside a disposable isolated netns, while ordinary local tests use
 # a mapped root user namespace. Do not weaken Ubuntu's host AppArmor policy.
 prefix=[] if os.geteuid()==0 else ['unshare','-Ur']
 def sync_run(addr):return subprocess.run([*prefix,q,'-L',root,root/'usr/bin/lua5.1',syncfile,outpath,cfg,t/'state',addr],env=env,text=True,capture_output=True)
 orig=[(cfg/n).read_bytes() for n in ('smartdns','dhcp','dae')]
 for adr,rc in [('192.0.2.53',10),('192.0.2.53',0),('192.0.2.54',10)]:
  result=sync_run(adr);assert result.returncode==rc,(result.returncode,result.stderr);assert adr in (outpath/'managed.conf').read_text();assert 'server 119.29.29.29\n' in (outpath/'managed.conf').read_text() and 'nameserver /taobao.com/' in (outpath/'managed.conf').read_text()
 assert (outpath/'managed.conf').stat().st_mode&0o777==0o600
 assert outpath.stat().st_mode&0o777==0o700
 assert orig==[(cfg/n).read_bytes() for n in ('smartdns','dhcp','dae')]
 uci('add_list','dhcp.@dnsmasq[0].server=/local-fixture.example/')
 uci('commit','dhcp')
 assert sync_run('192.0.2.57').returncode==10 and '192.0.2.57' in (outpath/'managed.conf').read_text()
 before=(outpath/'managed.conf').read_bytes()
 uci('add_list','dhcp.@dnsmasq[0].server=192.0.2.99');uci('commit','dhcp')
 assert sync_run('192.0.2.58').returncode==0 and before==(outpath/'managed.conf').read_bytes()
 uci('del_list','dhcp.@dnsmasq[0].server=192.0.2.99');uci('commit','dhcp')

 # User deletes every preset, then WAN drops and comes back.
 for sid in ('ponwrt_default_dnspod','ponwrt_default_114','ponwrt_default_taobao'):uci('delete','smartdns.'+sid)
 uci('commit','smartdns')
 # Both primary and dynamic alias are down in this fixture mode.
 syncfile.write_text(sync.replace("up=true","up=arg[4]~='down'"))
 assert sync_run('down').returncode==10
 empty_conf=(outpath/'managed.conf').read_text()
 assert not any(addr in empty_conf for addr in ('119.29.29.29','114.114.114.114','223.5.5.5','127.0.0.1'))
 assert json.loads((outpath/'status.json').read_text())['no_upstream'] is True
 assert sync_run('192.0.2.55').returncode==10
 assert '192.0.2.55' in (outpath/'managed.conf').read_text() and '119.29.29.29' not in (outpath/'managed.conf').read_text()

 print('PASS actual ARM64 sync file generation/ownership/idempotence/WAN replacement; no UCI flash writes on event')
 arm('usr/sbin/dnsmasq','--test','--conf-file=/dev/null','--no-resolv','--server=127.0.0.1#6053','--address=/private.test/192.0.2.42','--address=/private6.test/2001:db8::42','--no-hosts',capture_output=True)
 smart=t/'smartdns.conf';smart.write_text('bind 127.0.0.1:16053\nbind-tcp 127.0.0.1:16053\ncache-size 0\nlog-level info\nlog-file '+str(t/'parser.log')+'\n'+conf)
 proc=subprocess.Popen([q,'-L',root,root/'usr/sbin/smartdns','-x','-f','-p','-','-c',smart],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 try:
  proc.wait(timeout=2);raise AssertionError('native SmartDNS quit early')
 except subprocess.TimeoutExpired:proc.terminate()
 out=proc.communicate(timeout=5)[0]
 assert 'type: udp' in out and '203.0.113.53:53' in out and '2001:db8::53:5353' in out,out
 print('PASS actual ARM64 SmartDNS 48.5 loads generated configuration and exact dnsmasq 2.93 parses fixed forwarding, IPv4/v6 address, nohosts')
 smart.write_text('bind 127.0.0.1:16053\nbind-tcp 127.0.0.1:16053\ncache-size 0\nlog-level info\nlog-file '+str(t/'vendor-parser.log')+'\n'+vendor_conf)
 proc=subprocess.Popen([q,'-L',root,root/'usr/sbin/smartdns','-x','-f','-p','-','-c',smart],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 try:
  proc.wait(timeout=2);raise AssertionError('native SmartDNS vendor preset quit early')
 except subprocess.TimeoutExpired:proc.terminate()
 out=proc.communicate(timeout=5)[0]
 for addr in ('223.5.5.5','223.6.6.6','2400:3200::1','2400:3200:baba::1','119.29.29.29','2402:4e00::','2402:4e00:1::','114.114.114.114','114.114.115.115','1.1.1.1','1.0.0.1','2606:4700:4700::1111','2606:4700:4700::1001'):
  assert addr+':53' in out,(addr,out)
 print('PASS actual ARM64 SmartDNS accepts all thirteen exact official IPv4/IPv6 vendor preset endpoints in isolated parser')
