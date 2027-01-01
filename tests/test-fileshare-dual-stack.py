#!/usr/bin/env python3
"""Native ARM64 verified LAN IPv6 scope and actual proc tcp6 listener grammar."""
import os,subprocess,sys
from pathlib import Path
root,qemu=map(Path,sys.argv[1:3])
repo=Path(__file__).resolve().parents[1]
env=dict(os.environ,LUA_PATH=f'{repo}/overlay/usr/lib/lua/?.lua;{root}/usr/lib/lua/?.lua;;',LUA_CPATH=f'{root}/usr/lib/lua/?.so;;')
script=r'''
local M=require'luci.ponwrt_fileshare'
local J=require'luci.jsonc'
local function clone(v)return J.parse(J.stringify(v))end
local st={
 ['ipv6-address']={},
 ['ipv6-prefix-assignment']={
  {address='2001:db8:1234:560::',mask=60,valid=300,['local-address']={address='2001:db8:1234:560::1',mask=60}},
  {address='fd00:12:34::',mask=60,['local-address']={address='fd00:12:34::1',mask=60}}
 }}
local actual={{ifname='br-lan',addr_info={
 {family='inet6',['local']='2001:db8:1234:560::1',prefixlen=60,scope='global',valid_life_time=300},
 {family='inet6',['local']='fd00:12:34::1',prefixlen=60,scope='global'},
 {family='inet6',['local']='fe80::abcd',prefixlen=64,scope='link'},
 {family='inet6',['local']='2001:db8:999::1',prefixlen=64,scope='global'},
}}}
local a=M.ipv6_lan(st,'br-lan',actual)
assert(a and table.concat(a.addresses,',')=='2001:db8:1234:560::1,fd00:12:34::1,fe80::abcd',a and table.concat(a.addresses,','))
assert(table.concat(a.prefixes,',')=='2001:db8:1234:560::/60,fd00:12:34::/60,fe80::/64')
local s=clone(st);s['ipv6-prefix-assignment'][1].valid=299;local x=clone(actual);x[1].addr_info[1].valid_life_time=299
assert(J.stringify(a)==J.stringify(M.ipv6_lan(s,'br-lan',x)))
x[1].addr_info[1].tentative=true
assert(#M.ipv6_lan(s,'br-lan',x).addresses==2)
x=clone(actual);x[1].addr_info[1].prefixlen=64
assert(#M.ipv6_lan(st,'br-lan',x).addresses==2)
x=clone(actual);x[1].ifname='pon0';assert(not M.ipv6_lan(st,'br-lan',x))
x=clone(st);x['ipv6-prefix-assignment'][1].valid=0;assert(#M.ipv6_lan(x,'br-lan',actual).addresses==2)
local lan={ip='10.0.0.1',device='br-lan',cidr='10.0.0.0/24',ipv6=a}
local guard=M.guard_config('smb',lan)
for _,v in ipairs({'iifname != "br-lan" tcp dport 445 drop','ip6 daddr != { 2001:db8:1234:560::1, fd00:12:34::1, fe80::abcd } tcp dport 445 drop','ip6 saddr != { 2001:db8:1234:560::/60, fd00:12:34::/60, fe80::/64 } tcp dport 445 drop','ip daddr != 10.0.0.1','ip saddr != 10.0.0.0/24'})do assert(guard:find(v,1,true),v) end
assert(M.guard_config('ftp',lan):find('meta nfproto ipv6 tcp dport',1,true))
local listener
for i=1,100 do local n,v=debug.getupvalue(M.supervise,i);if not n then break end;if n=='listener' then listener=v end end
assert(listener)
local v4,v6
io.open=function(path,mode)
 local content;if path=='/proc/net/tcp' then content=v4 else content=v6 end
 if content==false then return nil end
 local i=0;local rows={'header',content}
 return {lines=function()return function()i=i+1;return rows[i]end end,close=function()end}
end
v4=nil;v6=' 0: 00000000000000000000000000000000:01BD 00000000000000000000000000000000:0000 0A'
assert(listener('smb',lan)==true and listener('ftp',lan)==false)
v6=' 0: 00000000000000000000000000000001:01BD 00000000000000000000000000000000:0000 0A'
assert(listener('smb',lan)==false)
v6=nil;v4=' 0: 00000000:01BD 00000000:0000 0A';assert(listener('smb',lan)==true)
v4=' 0: 0100000A:01BD 00000000:0000 0A';assert(listener('smb',lan)==true)
v4=' 0: 0100000A:0015 00000000:0000 0A';assert(listener('ftp',lan)==true)
print('PASS real ARM64 IPv6 prefix scope, expiry stability, wrong interface/undeclared/tentative exclusion, dual-stack native wildcard listener, preserved FTP IPv4-only')
'''
subprocess.run([str(qemu),'-L',str(root),str(root/'usr/bin/lua5.1'),'-e',script],env=env,check=True)
