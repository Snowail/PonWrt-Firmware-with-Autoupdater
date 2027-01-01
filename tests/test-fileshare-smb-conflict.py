#!/usr/bin/env python3
"""Actual ARM64 Lua module; only observed service/socket/file state substituted."""
import os,subprocess,sys
from pathlib import Path
root,qemu=map(Path,sys.argv[1:3])
repo=Path(__file__).resolve().parents[1]
env=dict(os.environ,LUA_PATH=f'{repo}/overlay/usr/lib/lua/?.lua;{root}/usr/lib/lua/?.lua;;',LUA_CPATH=f'{root}/usr/lib/lua/?.so;;')
script=r'''
local M=require'luci.ponwrt_fileshare'
local B=require'ubus'
local F=require'nixio.fs'
local scenario={}
local writes=0
local function inject(fn,key,value)
 for i=1,100 do
  local n=debug.getupvalue(fn,i)
  if n==key then debug.setupvalue(fn,i,value);return end
  if not n then break end
 end
 error('missing fixture anchor '..key)
end
local function get(fn,key)
 for i=1,100 do local n,v=debug.getupvalue(fn,i);if n==key then return v end;if not n then break end end
 error('missing fixture anchor '..key)
end
local function known(v)return v~=nil and v or false end
B.connect=function()return {close=function()end,call=function(_,object,method,a)
 assert(object=='service' and method=='list',object)
 local value=scenario[a.name]
 if value=='failed' then error('fixture ubus unavailable') end
 return value and {[a.name]={instances={one={running=value==true}}}} or {}
end}end
local function exists(path)return scenario.owned and path=='/tmp/ponwrt-share-smb' or false end
F.access=function(path,flag)assert(path=='/usr/sbin/smbd');return scenario.installed end
local real_open=io.open
io.open=function(path,mode)
 assert(path=='/proc/net/tcp' or path=='/proc/net/tcp6',path)
 if scenario.port=='unknown' and path=='/proc/net/tcp' then return nil end
 local rows={' sl local_address rem_address st ...'}
 if scenario.port and path==(scenario.v6 and '/proc/net/tcp6' or '/proc/net/tcp') then
  rows[#rows+1]=' 0: 00000000:01BD 00000000:0000 '..(scenario.connected and '01' or '0A')
 end
 local i=0;return {lines=function()return function()i=i+1;return rows[i]end end,close=function()end}
end
inject(M.status,'observe',function()return nil end)
inject(M.status,'candidates',function()return {} end)
inject(M.status,'saved',function()return {} end)
inject(M.status,'state',function()return scenario.owned and {phase='running'} or {} end)
inject(M.status,'provider',function()return true end)
inject(M.status,'account_ok',function()return true end)
inject(M.status,'creds',function()return false end)
inject(M.status,'exists',exists)
local function check(q,reason,active)
 scenario=q
 local s=M.status()
 assert(s.ok and s.services.ftp.available==true and s.services.ftp.conflict==nil)
 local x=s.services.smb
 assert(x.conflict==reason,(x.conflict or '-')..' vs '..(reason or '-'))
 assert(x.running==(active==true),tostring(x.running))
 if not active and reason then assert(x.busy==false and x.phase=='off') end
end
check({installed=true},nil)
check({installed=true,samba4='failed'},'smb-status-unknown')
check({installed=true,samba4=true},'samba-running')
check({installed=true,samba4=true,port=true,v6=true},'samba-running')
check({ksmbd=true},'external-ksmbd')
check({port=true},'smb-port-in-use')
check({port=true,v6=true},'smb-port-in-use')
check({port=true,connected=true},nil)
check({port='unknown'},'smb-status-unknown')
check({ksmbd='failed'},'smb-status-unknown')
check({owned=true,ksmbd=true,port=true},nil,true)
check({owned=true,ksmbd=true,samba4=true,port=true},'samba-running',true)
local start,stop=get(M.action,'start'),get(M.action,'stop')
inject(start,'provider',function()return true end);inject(start,'account_ok',function()return true end);inject(start,'state_dir',function()return true end)
inject(start,'exists',exists)
inject(start,'table_read',function()return nil end)
inject(start,'observe',function()error('must not reach mutation or disk inspection')end)
local req={protocol='smb',path='/mnt/media',uuid='ABCD-1234',password='FixtureOnlyPassword1!',autostart=false,ack=false}
for _,q in ipairs({{samba4=true},{ksmbd=true},{port=true},{port='unknown'}}) do
 scenario=q;local ok,reason=start(req);assert(ok==false and reason)
end
scenario={ksmbd=true};inject(stop,'private',function()return false end)
inject(stop,'save_smb',function()writes=writes+1;error('foreign stop must fail before mutation')end)
local ok,err=stop({protocol='smb'});assert(not ok and err=='external-ksmbd' and writes==0)
print('PASS native ARM64 fileshare status and start/stop gates: Samba, foreign ksmbd, IPv4/IPv6 listener, no listener, no false connected sockets, unknown, own session; no service writes')
'''
subprocess.run([str(qemu),'-L',str(root),str(root/'usr/bin/lua5.1'),'-e',script],env=env,check=True)
