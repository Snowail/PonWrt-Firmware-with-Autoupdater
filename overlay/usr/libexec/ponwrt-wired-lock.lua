-- SPDX-License-Identifier: MIT
-- Share the engine's and mirror's POSIX/nixio locks; BSD flock is different.
-- No process acquires these two locks in the opposite order.
local action=arg[1] or 'wired_apply'
if action~='wired_apply' and action~='usb_apply' and action~='draft' then os.exit(1) end
local nx=require'nixio'
local fs=require'nixio.fs'
local function fail(s) print('{"ok":false,"message":"'..s..'"}') end
local f=nx.open('/var/lock/ponwrt-multiwan.lock','w','600')
if not f or not f:lock('tlock',0) then
 fail('多线路管理正在更新，请重试');return
end
if action~='wired_apply' then
 local cmd=action=='usb_apply' and '/usr/libexec/rpcd/ponwrt.local private usb_apply' or '/usr/libexec/rpcd/ponwrt.local private draft'
 local rc=os.execute(cmd);f:close()
 if rc~=0 then os.exit(1) end
 return
end
local dir='/tmp/ponwrt-mirror'
local lock=dir..'/lock'
local state=dir..'/state'
local function privatefile(p)
 local s=fs.lstat(p);return s and s.type=='reg' and s.uid==0 and s.nlink==1 and s.modedec==600
end
fs.mkdir(dir,'700')
local d=fs.lstat(dir)
if not(d and d.type=='dir' and d.uid==0 and d.modedec==700) or
 (fs.lstat(lock) and not privatefile(lock)) or (fs.lstat(state) and not privatefile(state)) then
 fail('端口镜像配置不可用，请检查状态');f:close();return
end
local m=nx.open(lock,'a','600')
if not m or not privatefile(lock) or not m:lock('tlock',0) then
 if m then m:close() end
 fail('端口镜像正在更新，请重试');f:close();return
end
-- Fixed command only, inherited request stdin and response stdout.
local rc=os.execute('/usr/libexec/rpcd/ponwrt.local private wired_apply')
m:close();f:close()
if rc~=0 then os.exit(1) end
