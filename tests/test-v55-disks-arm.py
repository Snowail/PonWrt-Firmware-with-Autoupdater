#!/usr/bin/env python3
"""Actual V5 ARM64 Lua disk controller and authenticated RPC gate.
All kernel data, state-file I/O, mutations and daemon spawn are synthetic; no
physical block device opened. Native binary regular-image smoke test is separate.
"""
import argparse,json,os,pathlib,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('rootfs',type=pathlib.Path);p.add_argument('qemu',type=pathlib.Path);a=p.parse_args()
root=a.rootfs.resolve();repo=pathlib.Path(__file__).resolve().parents[1]
env=dict(os.environ,LUA_PATH=f'{repo}/overlay/usr/lib/lua/?.lua;{root}/usr/lib/lua/?.lua;{root}/usr/lib/lua/?/init.lua;;',LUA_CPATH=f'{root}/usr/lib/lua/?.so;;')
cmd=[str(a.qemu.resolve()),'-L',str(root),str(root/'usr/bin/lua5.1')]
LUA=r'''
local J,F,N,U,B=require('luci.jsonc'),require('nixio.fs'),require('nixio'),require('uci'),require('ubus')
local M=require('luci.ponwrt_disks')
local mem,variant,mutations,seq,uuid,partitions,scheme,random={},'',0,8,'ABCD-EF12',true,'dos',0
local path='/sys/devices/platform/usb3/3-1/3-1:1.0/host0/target0/block/sda'
local BASE='/tmp/ponwrt-disks'
local geometry={{name='sda1',start=2048,size=131072,type='7'}}
local function stat(n)
 if n=='sda' then return {type='blk',rdev=2048} elseif n=='sda1' then return {type='blk',rdev=2049} end
end
local function iter(t)local i=0;return function()i=i+1;return t[i] end end
F.dir=function(p)
 if p=='/sys/class/block' then return iter(partitions and {'sda','sda1','mmcblk0','mtdblock0','loop0'} or {'sda','mmcblk0','mtdblock0','loop0'}) end
 if p:match('/holders$') then return iter(variant=='holder' and {'dm-0'} or {}) end
 return nil
end
F.realpath=function(p)
 if p=='/sys/class/block/sda' then return variant=='not-usb' and '/sys/devices/platform/ata/block/sda' or path end
 if partitions and p=='/sys/class/block/sda1' then return path..'/sda1' end
end
F.lstat=function(p)
 if p=='/dev/sda' then return stat('sda') end
 if partitions and p=='/dev/sda1' then return stat('sda1') end
 if variant=='sharing' and p=='/tmp/ponwrt-share-smb' then return {type='dir'} end
 if p=='/etc/config/fstab' then return {type='reg'} end
 local v=mem[p];if v then return {type=type(v)=='table' and 'dir' or 'reg',uid=0,modedec=type(v)=='table' and 700 or 600,nlink=1} end
end
F.stat=function(p)
 if p=='/proc/100/fd/9' then return stat(variant=='badfd' and 'sda' or (variant=='whole' and 'sda' or 'sda1')) end
 return F.lstat(p)
end
F.mkdir=function(p,mode)assert(mode=='700');if mem[p] then return false end;mem[p]={};return true end
F.rmdir=function(p)mem[p]=nil;return true end
F.writefile=function(p,s)mem[p]=s;return true end
F.chmod=function(_,mode)assert(mode=='600');return true end
F.unlink=function(p)if not mem[p] then return false end;mem[p]=nil;return true end
F.rename=function(a,b)if not mem[a] then return false end;mem[b]=mem[a];mem[a]=nil;return true end
F.access=function()return true end
N.getpid=function()return 100 end
N.openlog=function()end;N.syslog=function()end;N.closelog=function()end
N.fork=function()return 123 end -- enqueue only; worker explicitly invoked
N.open=function(p,flags)
 assert(p=='/dev/sda' or p=='/dev/sda1')
 return {stat=function()return stat(variant=='badfd' and 'sda' or p:match('/dev/(.+)$')) end,fileno=function()return 9 end,close=function()end}
end
io.open=function(p,mode)
 local val
 if p=='/dev/urandom' then random=random+1;val=string.rep(string.char(random),24)
 elseif p=='/proc/self/mountinfo' or p=='/proc/1/mountinfo' then
  val='10 1 0:5 / /proc rw - proc proc rw\n'
  if variant=='mounted' then val=val..'11 1 8:1 / /mnt/usb rw - exfat /dev/sda1 rw\n' end
 elseif p=='/proc/swaps' then val='Filename Type Size Used Priority\n'..(variant=='swap' and '/dev/sda1 partition 128 0 -2\n' or '')
 elseif p:sub(1,#BASE)==BASE then val=mem[p]
 elseif p=='/sys/bus/usb/devices/3-1/serial' then val='fixture-original'
 elseif p:match('^/sys/class/block/') then
  local n,prop=p:match('^/sys/class/block/([^/]+)/(.+)$')
  if n=='sda' then
   val=({dev='8:0',size='125173760',ro=variant=='readonly' and '1' or '0',diskseq=tostring(seq),['queue/logical_block_size']='512',['device/model']='Flash Disk',['device/vendor']='Test'})[prop]
  elseif partitions and n=='sda1' then val=({dev='8:1',size=tostring(geometry[1].size),ro='0',partition='1',start=tostring(geometry[1].start)})[prop] end
 end
 if type(val)~='string' then return nil end
 return {read=function(self,n)return val end,close=function()end}
end
U.cursor=function()
 return {load=function()return true end,get=function()return '0' end,
 foreach=function(_,conf,kind,fn)
  if kind=='global' and variant=='anonymous' then fn({anon_mount='1'}) end
  if kind=='mount' and variant=='fstab' then fn({uuid='ABCD-EF12',enabled='1',target='/mnt/usb'}) end
 end}
end
local fs='exfat'
B.connect=function()
 return {call=function(_,obj,method)
  assert(obj=='luci' and method=='getBlockDevices')
  if not partitions then return {} end
  return {sda1={dev='/dev/sda1',uuid=uuid,label='SAMSUNG',type=fs}}
 end,close=function()end}
end
local function run(tool,args,input,max,seconds)
 if tool=='/usr/sbin/sfdisk' and args[1]=='--json' then
  assert(args[2]=='/dev/sda')
  if scheme=='none' then return 1,'sfdisk: /dev/sda: does not contain a recognized partition table' end
  local p={label=scheme,id='fixture-table-id',device='/dev/sda',unit='sectors',sectorsize=512}
  if partitions then p.partitions={}
   for _,r in ipairs(geometry) do p.partitions[#p.partitions+1]={node='/dev/'..r.name,start=r.start,size=r.size,type=r.type} end
  end
  return 0,J.stringify({partitiontable=p})
 end
 mutations=mutations+1
 if tool=='/usr/sbin/sfdisk' then
  assert(args[1]=='--lock=nonblock' and args[2]=='--wipe' and args[3]=='always' and args[4]=='--wipe-partitions' and args[5]=='always' and args[6]=='/proc/100/fd/9')
  scheme=input:match('label: (%w+)')
  geometry={};for start,size,typ in input:gmatch('start=(%d+),size=(%d+),type=([^\n]+)') do geometry[#geometry+1]={name='sda'..(#geometry+1),start=tonumber(start),size=tonumber(size),type=typ} end
  partitions=#geometry>0
 elseif tool:match('mkfs%.exfat$') then
  assert(table.concat(args,' ')=='-P none -K /proc/100/fd/9')
  fs='exfat';uuid='ABCD-1234'
 elseif tool:match('mkfs%.fat$') then
  assert(table.concat(args,' ')=='-F 32 /proc/100/fd/9')
  fs='vfat';uuid='ABCD-4321'
 elseif tool:match('mkfs%.ext4$') then
  assert(table.concat(args,' '):find('nodiscard',1,true) and args[#args]=='/proc/100/fd/9')
  fs='ext4';uuid='ABCD-5678'
 else error('unexpected destructive command '..tool) end
 return variant=='command-failure' and 1 or 0,''
end
-- Inject only the native command boundary; actual controller state machine,
-- geometry, authorization proof and validation logic run unchanged.
local seen={}
local function inject(fn)
 if seen[fn] then return end;seen[fn]=true
 for i=1,100 do
  local k,v=debug.getupvalue(fn,i);if not k then break end
  if k=='run' then debug.setupvalue(fn,i,run) elseif type(v)=='function' then inject(v) end
 end
end
inject(M.call);inject(M.worker)
local function call(method,q)return M.call(method,q or {}) end
local function preview(device,action,fs,kind,layout)
 return call('preview',{device=device,action=action,filesystem=fs or '',scheme=kind or '',layout=layout or ''})
end
local function format(fs)return preview('/dev/sda1','format',fs) end
local function apply(p,confirm)return call('apply',{token=p.token,confirm=confirm or p.confirm}) end
assert(call('status').ok and call('status').phase=='none' and not mem[BASE])
local inv=call('inspect')
assert(inv.ok and #inv.disks==1 and inv.disks[1].device=='/dev/sda' and inv.disks[1].scheme=='dos' and inv.disks[1].partitions[1].filesystem=='exfat')
for _,v in ipairs({'/dev/mmcblk0','/dev/mtdblock0','/dev/loop0','/dev/sda;reboot','/dev/../sda','/dev/sdz9'}) do
 assert(not preview(v,'format','ext4').ok,'unsafe target '..v)
end
for _,v in ipairs({'not-usb','mounted','sharing','holder','swap','fstab','anonymous','readonly'}) do
 variant=v;assert(not format('ext4').ok,'blocked state '..v)
end
variant=''
for _,v in ipairs({'','ntfs','ext4;reboot','/bin/sh'}) do assert(not format(v).ok) end
for _,v in ipairs({'1:ext4','999999999999:exfat','2:fat32','16:fake','16:ext4,','16:ext4,,16:exfat'}) do
 assert(not preview('/dev/sda','layout','','gpt',v).ok,v)
end
assert(not preview('/dev/sda','layout','','dos','16:ext4,16:ext4,16:ext4,16:ext4,16:ext4').ok)
assert(not preview('/dev/sda1','layout','','gpt','16:ext4').ok)
assert(not preview('/dev/sda','format','ext4').ok)
local p=format('ext4');assert(p.ok and p.confirm=='ERASE /dev/sda1')
assert(not apply(p,'ERASE /dev/sda').ok and mutations==0)
seq=9;assert(not apply(p).ok and mutations==0)
seq=8
p=format('ext4');assert(p.ok);variant='mounted';assert(not apply(p).ok);variant=''
p=format('ext4');assert(p.ok);uuid='0000-FFFF';assert(not apply(p).ok);uuid='ABCD-EF12'
p=format('ext4');assert(p.ok);local r=apply(p);assert(r.ok and mutations==0 and call('status').phase=='queued')
variant='badfd';assert(not M.worker(r.job));assert(mutations==0 and call('status').phase=='failed');variant=''
p=format('ext4');assert(p.ok);r=apply(p);assert(r.ok);seq=10;assert(not M.worker(r.job) and mutations==0);seq=8
for _,f in ipairs({'ext4','exfat','fat32'}) do
 p=format(f);assert(p.ok,p.error);r=apply(p);assert(r.ok);assert(M.worker(r.job));assert(call('status').phase=='succeeded' and call('status').reason=='');assert(not M.worker(r.job));assert(not apply(p).ok)
end
assert(mutations==3)
variant='whole';p=preview('/dev/sda','layout','','gpt','64:ext4');assert(p.ok,p.error);r=apply(p);assert(r.ok);assert(M.worker(r.job));assert(scheme=='gpt' and mutations==4)
p=preview('/dev/sda','layout','','dos','');assert(p.ok,p.error);r=apply(p);assert(r.ok);assert(M.worker(r.job));assert(scheme=='dos' and not partitions and mutations==5)
p=preview('/dev/sda','layout','','dos','128:exfat');assert(p.ok,p.error);r=apply(p);assert(r.ok);assert(M.worker(r.job));assert(scheme=='dos' and partitions and mutations==6)
variant='command-failure';p=format('exfat');assert(p.ok);r=apply(p);assert(r.ok);assert(not M.worker(r.job));assert(call('status').phase=='failed')
print('PASS ARM64 USB disk geometry, native command argv, destructive preview/typed confirmation, stale diskseq/UUID, mount/swap/holder/readonly/fstab/SMB/invalid target, replay, worker recheck, GPT/MBR layout including empty, ext4/exFAT/FAT32 readback fixture')
'''
# Regression for actual nixio.fs mode parsing/cold boot, not the mock above.
# All native filesystem I/O is restricted to a fresh dedicated temp directory.
# Replace only the private state base; no device discovery or write command.
NATIVE=r"""
local M,F,N=require('luci.ponwrt_disks'),require('nixio.fs'),require('nixio')
local parent=os.getenv('PONWRT_STATE_TEST')
local base=parent..'/state'
local seen,functions={},{}
local function visit(fn)
 if seen[fn] then return end;seen[fn]=true
 for i=1,100 do
  local k,v=debug.getupvalue(fn,i);if not k then break end
  if k=='BASE' then debug.setupvalue(fn,i,base)
  elseif type(v)=='function' then functions[k]=v;visit(v) end
 end
end
visit(M.call);visit(M.worker)
assert(functions.base and functions.write and functions.private)
local r=M.call('status',{});assert(r.ok and r.phase=='none' and not F.lstat(base))
-- Numeric decimal mode is rejected by the deployed nixio library; the fixed
-- source uses valid symbolic octal strings, not numbers.
assert(not pcall(F.mkdir,parent..'/invalid',448) and not F.lstat(parent..'/invalid'))
N.umask('077')
local root=N.getuid()==0
local created=functions.base();assert((not not created)==root)
local st=assert(F.lstat(base));assert(st.type=='dir' and tonumber(st.modedec)==700 and st.uid==N.getuid())
if root then
 assert(functions.write('job',{id=string.rep('a',48),phase='succeeded',started=os.time()}))
 local f=assert(F.lstat(base..'/job'));assert(f.type=='reg' and tonumber(f.modedec)==600 and f.uid==0 and f.nlink==1)
 assert(M.call('status',{}).phase=='succeeded')
 assert(F.mkdir(base..'/lock','700'));assert(M.call('status',{}).phase=='unknown')
 assert(F.rmdir(base..'/lock'));assert(F.unlink(base..'/job'))
 assert(F.writefile(base..'/job','invalid-json'));assert(F.chmod(base..'/job','600'));assert(M.call('status',{}).phase=='unknown')
 assert(F.unlink(base..'/job'))
 assert(F.mkdir(base..'/lock','700'));assert(M.call('status',{}).phase=='unknown');assert(F.rmdir(base..'/lock'))
 assert(F.chmod(base,'755'));assert(not M.call('status',{}).ok);assert(F.chmod(base,'700'))
else
 assert(not M.call('status',{}).ok,'non-root state must fail closed')
 local file=base..'/modecheck';assert(F.writefile(file,'fixture'));assert(F.chmod(file,'600'));assert(tonumber(F.lstat(file).modedec)==600)
end
print('PASS actual ARM64 nixio cold status and octal permissions; root state read/write checks='..tostring(root))
"""
with tempfile.TemporaryDirectory(prefix='ponwrt-disk-state-') as d:
 subprocess.run(cmd+['-e',NATIVE],env={**env,'PONWRT_STATE_TEST':d},check=True)
subprocess.run(cmd+['-e',LUA],env=env,check=True)
rpc=repo/'overlay/usr/libexec/rpcd/ponwrt.disks'
def gate(method,params):
 code='arg={"call",'+json.dumps(method)+'};package.preload["luci.ponwrt_disks"]=function()return {call=function(method,q)return {ok=true,method=method,q=q} end} end;dofile('+json.dumps(str(rpc))+')'
 return json.loads(subprocess.check_output(cmd+['-e',code],env=env,input=json.dumps(params).encode()))
for method,q in [('inspect',{}),('status',{}),('preview',{'device':'/dev/sda1','action':'format','filesystem':'exfat','scheme':'','layout':''}),('apply',{'token':'a'*48,'confirm':'ERASE /dev/sda1'})]:
 r=gate(method,{**q,'ubus_rpc_session':'a'*32});assert r['ok'] and r['method']==method and (r['q']==q or not q and r['q']==[])
 for bad in ({**q,'path':'/etc'}, {**q,'ubus_rpc_session':'x'}, {**q,'ubus_rpc_session':1},[q]):
  assert gate(method,bad)=={'ok':False,'error':'invalid'}
print('PASS actual ARM64 disk RPC entry parser, exact method fields + stripped HTTP session')
