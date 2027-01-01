#!/usr/bin/env python3
"""Actual ARM64 Lua parser, registration planning and strict receipt projection."""
import argparse,os,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);p.add_argument('--qemu',type=Path,required=True);a=p.parse_args()
repo=Path(__file__).resolve().parents[1];r=a.rootfs
script=r'''
local M=require'luci.ponwrt_device_accounting'
local mac='02:11:22:33:44:55';local other='02:11:22:33:44:56'
local prefix='schema graphite-qdma-g2-device-v1\nscope routed_ipv4_nat_pon_lan1_hw\n'
local head='epoch 123456789 state valid owners 1 capacity 96\n'
local row='owner '..mac..' slot 1 direction down measured bytes 18446744073709551615 packets 1\nowner '..mac..' slot 1 direction up unknown\n'
local parsed=M.parse(prefix..head..row)
assert(parsed and parsed.epoch=='123456789' and parsed.rows[mac].down_bytes=='18446744073709551615' and parsed.rows[mac].up_bytes==nil)
assert(M.parse(prefix..'epoch 0 state disabled owners 0 capacity 96\n'))
assert(M.parse(prefix..'epoch 0 state invalid owners 0 capacity 96\n'))
assert(not M.parse(prefix..head..row:gsub('18446744073709551615','18446744073709551616')))
assert(not M.parse(prefix..head..row:gsub('direction up','direction down')))
assert(not M.parse(prefix..head..row:gsub('slot 1','slot 97')))
assert(not M.parse(prefix..head:gsub('epoch','xepoch')..row))
assert(not M.parse(prefix..head..row:gsub('unknown','measured bytes 0 packets -1')))
assert(not M.parse(prefix..head:gsub('valid','invalid')..row))
assert(not M.parse(prefix..head..row..'\n'))
assert(not M.parse(prefix..head:gsub('owners 1','owners 2')..row))
local d={mac=mac,key='br-lan/'..mac,network='lan',device='br-lan',routerPort='lan1',ports={'lan1'},ips={'10.0.0.20'}}
local l={interface='lan',up=true,l3_device='br-lan',['ipv4-address']={{address='10.0.0.1',mask=24}}}
local w={interface='wan',up=true,proto='pppoe',device='pon0.81',l3_device='pppoe-wan'}
local ifs={interface={l,w}}
local nbr={dev='br-lan',lladdr=mac,dst='10.0.0.20',state={'REACHABLE'}}
local out={complete=true,devices={d}}
local plan=M.plan(out,ifs,{nbr});assert(#plan==1 and plan[1].ip==nbr.dst)
local project=M.project(parsed,{[mac]=nbr.dst},plan,5);assert(project.rows[1].down_bytes=='18446744073709551615')
assert(#M.project(parsed,{[mac]='10.0.0.21'},plan,5).rows==0)
assert(#M.project(parsed,{},plan,5).rows==0)
for _,state in ipairs({'STALE','DELAY','PROBE'})do
 nbr.state={state};local register,existing=M.plan(out,ifs,{nbr})
 assert(#register==0 and #existing==1)
 assert(#M.project(parsed,{[mac]=nbr.dst},existing,5).rows==1)
 assert(#M.project(parsed,{},existing,5).rows==0)
end
for _,state in ipairs({'FAILED','INCOMPLETE','PERMANENT','NOARP','UNKNOWN'})do
 nbr.state={state};local register,existing=M.plan(out,ifs,{nbr})
 assert(#register==0 and #existing==0)
end
nbr.state={'REACHABLE','FAILED'};local a,b=M.plan(out,ifs,{nbr});assert(#a==0 and #b==0)
nbr.state={'REACHABLE'}
local register,existing=M.plan(out,ifs,{nbr,{dev='br-lan',lladdr=other,dst=nbr.dst,state={'FAILED'}}})
assert(#register==0 and #existing==0)
register,existing=M.plan(out,ifs,{nbr,{dev='br-lan',lladdr=mac,dst=nbr.dst,state={'FAILED'}}})
assert(#register==0 and #existing==0)

d.routerPort='lan2';assert(#M.plan(out,ifs,{nbr})==0);d.routerPort='lan1'
d.ports={'lan1','lan2'};assert(#M.plan(out,ifs,{nbr})==0);d.ports={'lan1'}
assert(#M.plan(out,ifs,{nbr,{dev='br-lan',lladdr=other,dst=nbr.dst,state={'REACHABLE'}}})==0)
assert(#M.plan(out,ifs,{nbr,{dev='br-lan',lladdr=mac,dst='10.0.0.21',state={'REACHABLE'}}})==0)
ifs.interface[3]={interface='wan2',up=true,proto='pppoe',device='lan2',l3_device='pppoe-wan2'}
assert(#M.plan(out,ifs,{nbr})==0);ifs.interface[3]=nil
w.device='lan2';assert(#M.plan(out,ifs,{nbr})==0);w.device='pon0.81'
out.complete=false;assert(#M.plan(out,ifs,{nbr})==0)
-- Exercise actual module entry point with an isolated debugfs/VFS fixture.
out.complete=true
local J=require'luci.jsonc'
local realOpen=io.open
local files,nodes={},{}
local root='/tmp/ponwrt-device-accounting';local rd='/sys/kernel/debug/ppe/qdma_g2_devices';local add='/sys/kernel/debug/ppe/qdma_g2_devices_add'
local now,reads,writes=1,0,0;local cfg='0';local board='nokia,xg-040g-md-ubi\n';local active=false
local function node(kind,mode)return {type=kind,uid=0,gid=0,modedec=mode,nlink=1}end
nodes[rd]=node('reg',400);nodes[add]=node('reg',200)
package.loaded['uci']={cursor=function()return {get=function()return cfg end}end}
local lockAllowed=true
package.loaded['nixio']={getuid=function()return 0 end,open=function(path,mode)
 if path==root..'/lock' then nodes[path]=node('reg',600);return {lock=function()return lockAllowed end,close=function()end} end
 assert(path==add and mode=='w');return {write=function(_,line)assert(line==mac..' 10.0.0.20 pppoe-wan');writes=writes+1;active=true;return #line end,close=function()end}
end}
package.loaded['nixio.fs']={stat=function(p)return nodes[p] end,lstat=function(p)return nodes[p] end,mkdir=function(p)nodes[p]=nodes[p] or node('dir',700)end,chmod=function(p,m)nodes[p]=node('reg',tonumber(m));return true end,rename=function(a,b)nodes[b],files[b]=nodes[a],files[a];nodes[a],files[a]=nil,nil;return true end}
io.open=function(path,mode)
 if mode=='w' then return {write=function(_,v)files[path]=v;return true end,close=function()end} end
 local value=path=='/tmp/sysinfo/board_name' and board or path=='/proc/uptime' and tostring(now)..' 0' or path=='/proc/sys/kernel/random/boot_id' and '01234567-89ab-cdef-0123-456789abcdef\n' or files[path]
 if path==rd then reads=reads+1;value=active and prefix..head..row or prefix..'epoch 0 state disabled owners 0 capacity 96\n' end
 if value then return {read=function()return value end,close=function()end}end
end
local status,hw=M.sample(out,ifs,{nbr})
assert(status.available and not status.enabled and status.state=='off' and not hw and reads==0 and writes==0)
cfg='1';status,hw=M.sample(out,ifs,{nbr});assert(status.state=='valid' and #hw.rows==1 and reads==2 and writes==1)
nbr.state={'STALE'}
now=2;status,hw=M.sample(out,ifs,{nbr});assert(#hw.rows==1 and reads==2 and writes==1)
lockAllowed=false;status,hw=M.sample(out,ifs,{nbr});assert(#hw.rows==1 and reads==2 and writes==1);lockAllowed=true
now=7;status,hw=M.sample(out,ifs,{nbr});assert(#hw.rows==1 and reads==3 and writes==1)
nbr.state={'FAILED'};now=8;status,hw=M.sample(out,ifs,{nbr});assert(#hw.rows==0 and writes==1)
nbr.state={'STALE'};d.routerPort=nil;now=9;status,hw=M.sample(out,ifs,{nbr});assert(#hw.rows==0 and writes==1)
d.routerPort='lan1';nbr.state={'REACHABLE'}
nbr.dst='10.0.0.21';d.ips={nbr.dst};now=40;status,hw=M.sample(out,ifs,{nbr});assert(#hw.rows==0 and writes==1)
cfg='0';status,hw=M.sample(out,ifs,{nbr});assert(status.state=='off' and not hw and writes==1)
board='nokia,other-board\n';cfg='1';status,hw=M.sample(out,ifs,{nbr});assert(not status.available and not hw)
io.open=realOpen
print('PASS native G2 exact schema/u64, immutable receipt, LAN1 reachable neighbor identity, ambiguity, PPP scope, default-off, cache and registration cadence')
'''
env={**os.environ,'LUA_PATH':str(repo/'overlay/usr/lib/lua/?.lua')+';'+str(r/'usr/lib/lua/?.lua')+';;','LUA_CPATH':str(r/'usr/lib/lua/?.so')+';;'}
subprocess.run([str(a.qemu),'-L',str(r),str(r/'usr/bin/lua5.1'),'-e',script],env=env,check=True)
