#!/usr/bin/env python3
"""Actual ARM64 Lua JSON and source backends, with read-only fake hardware.

Exercise the application payloads sent by native rpcd; live-graphite separately
exercises the successful login, real uhttpd/ubus transport and anonymous ACL.
No service commands, live files, network requests, or real credentials.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import shutil
import tempfile

BASE=Path(__file__).resolve().parents[1]
IPTV=BASE/'package/ponwrt-iptv-ui/root'
TV=BASE/'package/ponwrt-tv/root'
SPEC=importlib.util.spec_from_file_location('live_graphite',BASE/'tools/apk-proxy/live-graphite.py')
WIRE=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(WIRE)

# No request decoder or serializer is replaced. Manager uses real transaction
# engine/planner with only its hardware/storage adapter replaced; playlist/TV
# see a missing private library, disabled service, and a synthetic safe LAN.
LUA=r'''
local kind,src,ott,negative=arg[1],arg[2],arg[3],arg[4]
local fs=require('nixio.fs')
local probes=0
local function probe() probes=probes+1 end
local dofile_real=dofile
function dofile(p)
 if p=='/usr/libexec/ponwrt-tv-ott.lua' then return dofile_real(ott) end
 return dofile_real(p)
end
function fs.lstat(p)
 assert(p:match('^/etc/ponwrt%-tv') or p:match('^/etc/ponwrt%-iptv%-playlist') or p=='/etc/ponwrt-tls/ca/ca.crt' or p=='/usr/lib/lua/luci/ponwrt_tls_lan.lua',p)
 probe();return nil,2
end
function io.popen(cmd)
 probe()
 local data
 if cmd:find('uci -q get ponwrt_tv.main.access',1,true)==1 then data='lan\n'
 elseif cmd:find('uci -q get ponwrt_tv.main.enabled',1,true)==1 then data='0\n'
 elseif cmd:find('/usr/libexec/ponwrt-tls-control tv-check-lan',1,true)==1 then data='{"ok":true,"addr":"192.168.40.1","mask":24}'
 else error('unexpected command',0) end
 return {read=function() return data..'\n__PONWRT_TV_RC__0' end,close=function() end}
end
function os.execute() error('no service or shell execution in fixture',0) end
if kind=='ponwrt.iptv' then
 local txn=require('luci.ponwrt_iptv_txn')
 local new=txn.new
 txn.new=function(_,planner)
  local a={}
  function a.capture() probe();return {} end
  function a.services() probe();return {udpxy={enabled=false,running=false},igmpproxy={enabled=false,running=false}} end
  function a.load() probe();return nil end
  function a.snapshot() probe();return {network={},firewall={},devices={},interfaces={}} end
  function a.now() return 1800000000 end
  return new(a,planner)
 end
end
arg=kind=='ponwrt.tv' and {'rpc','status'} or {'status'}
dofile_real(src)
if negative=='negative' then assert(probes==0,'rejected request reached hardware/storage adapter') end
'''

# Exercise the entire real A.capture/A.snapshot, actual native UCI staging,
# nixio permissions, real shell fixture plugin and actual BusyBox netstat.
# The sandbox has no PF_UNIX/PF_NETLINK, so only the fixed netifd/ip command
# transport is modeled; CI's real chroot rpcd and isolated netns do it natively.
DETACHED_MANAGER=r"""
local mode=arg[1];local fs=require('nixio.fs')
local realio=io.open
local function read(path)
 local f=assert(realio(path,'rb'));local d=f:read('*a');f:close();return d
end
local calls={}
function io.popen(cmd)
 local data,rc
 local prefix=cmd:match("^(.-) 2>/dev/null; printf ")
 assert(prefix,'unexpected capture shape')
 calls[#calls+1]=prefix
 if prefix=='ubus -t 3 call network.interface dump' then
  data=mode=='missing' and '' or read('/qa-netifd.json');rc=mode=='missing' and 1 or 0
 elseif prefix=='ip -4 route show table all' then data='';rc=0
 elseif prefix=='ip -4 rule show' then data='0: from all lookup local\n32766: from all lookup main\n32767: from all lookup default\n';rc=0
 elseif prefix=='netstat -lnt' then data=read('/qa-netstat.txt');rc=0
 else error('unexpected probe',0) end
 return {read=function()return data..'\n__PONWRT_STATUS__'..rc end,close=function()end}
end
function os.execute(cmd)
 -- Only expected disabled service probes and the native private temp cleanup.
 if cmd:match('^/etc/init%.d/igmpproxy enabled ') or cmd:match('^/etc/init%.d/udpxy enabled ') or cmd:match('^pidof igmpproxy ') or cmd:match('^pidof udpxy ') then return 1 end
 local dir=cmd:match("^rm %-rf '(/tmp/ponwrt%-iptv%-[0-9a-f]+)' >/dev/null 2>&1$")
 assert(dir and #dir==81,'unexpected execution')
 for f in fs.dir(dir) do
  local path=dir..'/'..f
  if f~='.' and f~='..' then
   if fs.stat(path,'type')=='dir' then assert(fs.rmdir(path)) else assert(fs.unlink(path)) end
  end
 end
 assert(fs.rmdir(dir));return 0
end
arg={'status'};dofile('/usr/libexec/ponwrt-iptv-manager.lua')
if mode=='normal' then assert(#calls==4 and calls[1]=='ubus -t 3 call network.interface dump' and calls[4]=='netstat -lnt')
elseif mode=='missing' then assert(#calls==1 and calls[1]=='ubus -t 3 call network.interface dump')
else assert(#calls==0) end
"""

def full_detached_manager(root,qemu):
    with tempfile.TemporaryDirectory(prefix='iptv-native-detached-') as d:
        clone=Path(d)/'root';shutil.copytree(root,clone,symlinks=True)
        shutil.copy2(qemu,clone/'qa-qemu')
        # Only exact V5.5 application sources replace V5 runtime versions.
        for p in (IPTV/'usr/lib/lua/luci').glob('ponwrt_iptv*.lua'):
            shutil.copy2(p,clone/'usr/lib/lua/luci'/p.name)
        shutil.copy2(IPTV/'usr/libexec/ponwrt-iptv-manager.lua',clone/'usr/libexec/ponwrt-iptv-manager.lua')
        shutil.copy2(BASE/'overlay/usr/libexec/ponwrt-rpc-args.lua',clone/'usr/libexec/ponwrt-rpc-args.lua')
        WIRE.seed_detached_firstboot_network(clone);assert WIRE.seed_detached_iptv_runtime(clone)
        assert not (clone/'dev/urandom').exists()
        (clone/'dev/urandom').write_bytes(os.urandom(32)) # only disposable fixture randomness
        (clone/'qa-manager.lua').write_text(DETACHED_MANAGER)
        command=['unshare','--user','--map-root-user','--net','chroot',str(clone),'/qa-qemu','-L','/']
        def native(args,**kw):return subprocess.run(command+args,text=True,capture_output=True,check=True,**kw).stdout
        plugin='/usr/libexec/rpcd/network.interface'
        assert json.loads(native(['/bin/busybox','sh',plugin,'list']))=={'dump':{}}
        dump=native(['/bin/busybox','sh',plugin,'call','dump'])
        assert json.loads(dump)==WIRE.DETACHED_IPTV_DUMP
        (clone/'qa-netifd.json').write_text(dump)
        netstat=native(['/bin/busybox','netstat','-lnt']);assert 'Local Address' in netstat
        (clone/'qa-netstat.txt').write_text(netstat)
        def status(mode,args):return [0,json.loads(native(['/usr/bin/lua5.1','/qa-manager.lua',mode],input=json.dumps(args)))]
        cfg={p.name:p.read_bytes() for p in (clone/'etc/config').glob('*') if p.is_file() and not p.is_symlink()}
        good=status('normal',{'ubus_rpc_session':'a'*32});assert WIRE.iptv_status_valid('ponwrt.iptv',good),good
        bad=status('missing',{'ubus_rpc_session':'a'*32});assert bad==[0,{'ok':False,'message':'Cannot inspect system','errors':['Cannot inspect system']}],bad
        unknown=status('unknown',{'ubus_rpc_session':'a'*32,'ponwrt_unknown_field':True});assert WIRE.iptv_unknown_argument_rejected('ponwrt.iptv',unknown),unknown
        assert cfg=={p.name:p.read_bytes() for p in (clone/'etc/config').glob('*') if p.is_file() and not p.is_symlink()}
        print('PASS full native ARM64 manager A.capture/A.snapshot with actual libuci+Nixio, native read-only dump shell plugin and netstat; missing netifd exact fail-closed; unknown rejected before probes; zero UCI changes')

def main():
    p=argparse.ArgumentParser();p.add_argument('rootfs',type=Path);p.add_argument('qemu',type=Path);p.add_argument('--detached-manager',action='store_true');a=p.parse_args()
    root,qemu=a.rootfs.resolve(),a.qemu.resolve()
    env={**os.environ,'LUA_PATH':f'{IPTV}/usr/lib/lua/?.lua;{root}/usr/lib/lua/?.lua;{root}/usr/lib/lua/?/init.lua',
         'LUA_CPATH':f'{root}/usr/lib/lua/?.so;{root}/usr/lib/lua/?/core.so'}
    paths={'ponwrt.iptv':IPTV/'usr/libexec/ponwrt-iptv-manager.lua',
           'ponwrt.iptv-playlist':IPTV/'usr/libexec/ponwrt-iptv-playlist.lua','ponwrt.tv':TV/'usr/libexec/ponwrt-tv.lua'}
    metadata={'ponwrt.iptv':{'ok':False,'errors':['Invalid JSON request'],'message':'Invalid JSON request'},
              'ponwrt.iptv-playlist':{'ok':False,'error':'Invalid request'},'ponwrt.tv':{'ok':False,'error':'Invalid request metadata'}}
    with tempfile.TemporaryDirectory(prefix='iptv-rpc-wire-') as d:
        shim=Path(d)/'adapter.lua';shim.write_text(LUA)
        for obj,src in paths.items():
            def call(args,negative=False):
                cmd=[qemu,'-L',root,root/'usr/bin/lua5.1',shim,obj,src,TV/'usr/libexec/ponwrt-tv-ott.lua','negative' if negative else 'positive']
                r=subprocess.run(cmd,input=json.dumps(args),capture_output=True,text=True,check=True,env=env)
                return [0,json.loads(r.stdout)]
            good=call({'ubus_rpc_session':'a'*32})
            assert WIRE.iptv_status_valid(obj,good),(obj,good)
            assert not WIRE.iptv_unknown_argument_rejected(obj,good)
            bad=call({'ubus_rpc_session':'a'*32,'ponwrt_unknown_field':True},True)
            assert WIRE.iptv_unknown_argument_rejected(obj,bad),(obj,bad)
            assert not WIRE.iptv_status_valid(obj,bad)
            invalid=call({'ubus_rpc_session':'invalid'},True)
            assert invalid==[0,metadata[obj]],(obj,invalid)
            print(f'PASS native ARM64 {obj}: valid transport status; exact unknown field rejection {bad[1]}; malformed session rejected before hardware')

    if a.detached_manager:full_detached_manager(root,qemu)

if __name__=='__main__':main()
