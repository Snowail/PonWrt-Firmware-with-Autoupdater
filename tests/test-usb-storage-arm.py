#!/usr/bin/env python3
"""Run the actual ARM64 Lua USB inventory RPC with synthetic fixed kernel files.
No /dev write, no exec, no real USB/sysfs changes, no unmount or format."""
import argparse,json,os,subprocess,pathlib
p=argparse.ArgumentParser();p.add_argument('rootfs',type=pathlib.Path);p.add_argument('qemu',type=pathlib.Path);a=p.parse_args()
root=a.rootfs.resolve();qemu=a.qemu.resolve();script=pathlib.Path(__file__).resolve().parents[1]/'overlay/usr/libexec/rpcd/ponwrt.storage'
env=dict(os.environ,LUA_PATH=f'{root}/usr/lib/lua/?.lua;{root}/usr/lib/lua/?/init.lua;;',LUA_CPATH=f'{root}/usr/lib/lua/?.so;;')
cmd=[str(qemu),'-L',str(root),str(root/'usr/bin/lua5.1')]
RUN=r'''
local mode,script,request=arg[1],arg[2],arg[3]
local F=require('nixio.fs')
local nodes={'sda','sda1','sdb1','sdc1','mtdblock0','sdd1','sde1'}
local paths={
 sda='/sys/devices/platform/usb1/1-1/host0/target0/block/sda',
 sda1='/sys/devices/platform/usb1/1-1/host0/target0/block/sda/sda1',
 sdb1='/sys/devices/platform/usb2/2-1/host0/target0/block/sdb/sdb1',
 sdc1='/sys/devices/platform/ata/host0/block/sdc/sdc1',
 mtdblock0='/sys/devices/virtual/mtd/mtdblock0',
 sdd1='/sys/devices/platform/usb1/1-2/host0/target0/block/sdd/sdd1',
 sde1='/sys/devices/platform/usb1/1-2/host0/target0/block/sde/sde1'
}
local devs={sda=0,sda1=1,sdb1=17,sdd1=49,sde1=65,sdc1=33}
F.dir=function(p)
 assert(p=='/sys/class/block')
 if mode=='unavailable' then return nil end
 local i=0
 return function()i=i+1;return nodes[i] end
end
F.realpath=function(p)return paths[p:match('/([^/]+)$')] end
F.stat=function(p)
 local d=devs[p:match('/([^/]+)$')]
 if d==nil then return nil end
 return {type='blk',rdev=8*256+d+(mode=='mismatch' and p=='/dev/sdb1' and 1 or 0)}
end
local mt={
 '21 1 8:1 / /mnt/usb-data rw,relatime - ext4 /dev/disk/by-uuid/1234-abcd rw',
 '22 1 8:17 / /overlay rw,relatime - ext4 /dev/sdb1 rw',
 '23 1 8:33 / /mnt/NAS rw,relatime - ext4 /dev/sdc1 rw',
 '24 1 8:49 /sub /mnt/my\\040bind ro,relatime shared:9 - ext4 /dev/sdd1 rw',
 '25 1 8:65 / /mnt/usb-data/nested rw,relatime - vfat /dev/sde1 rw',
 '31 1 0:5 / /proc rw,relatime - proc proc rw'
}
io.open=function(path,mode2)
 if path=='/proc/self/mountinfo' then
  if mode=='mount-missing' then return nil end
  local i=0
  return {read=function(self,n) assert(n=='*l');i=i+1;return mt[i] end,close=function()end}
 end
 local node,prop=path:match('^/sys/class/block/([^/]+)/([^/]+)$')
 assert(node and devs[node]~=nil,'unexpected fixed read '..path)
 local str=prop=='size' and '2097152' or prop=='dev' and ('8:'..devs[node]) or prop=='partition' and node~='sda' and '1' or prop=='ro' and (node=='sdd1' and '1' or '0') or nil
 if not str then return nil end
 return {read=function(self,n) assert(type(n)=='number' and n<=65);return str..'\n' end,close=function()end}
end
io.read=function(n)assert(n==257);return request end
arg={'call','inventory'}
dofile(script)
'''
def run(mode,request='{}'):
 # Lua 5.1 -e arg handling differs, explicit prelude avoids executing test text as file.
 code='arg={'+','.join(json.dumps(str(x)) for x in [mode,script,request])+'};' + RUN
 out=subprocess.check_output(cmd+['-e',code],env=env,text=True);return json.loads(out)
r=run('normal');assert r['ok'] and r['complete'] and r['mounts_complete'],r
d={x['dev']:x for x in r['devices']}
assert set(d)=={'/dev/sda','/dev/sda1','/dev/sdb1','/dev/sdd1','/dev/sde1'},d
assert d['/dev/sda1']['identity']=='8:1' and d['/dev/sda1']['size']==1073741824 and d['/dev/sda1']['partition']==1 and d['/dev/sda1']['usb_port']=='1-1'
assert d['/dev/sda1']['mounts'][0]['target']=='/mnt/usb-data' and d['/dev/sdb1']['mounts'][0]['target']=='/overlay'
assert d['/dev/sdd1']['readonly'] and d['/dev/sdd1']['mounts'][0]['target']=='/mnt/my bind' and d['/dev/sdd1']['mounts'][0]['root']=='/sub'
assert {'identity':'8:33','target':'/mnt/NAS'} in r['targets'] and {'identity':'8:65','target':'/mnt/usb-data/nested'} in r['targets']
assert not run('unavailable')['ok']
r=run('mount-missing');assert r['ok'] and not r['mounts_complete']
r=run('mismatch');assert r['ok'] and not r['complete'] and '/dev/sdb1' not in [x['dev'] for x in r['devices']]
assert run('normal','{"ubus_rpc_session":"'+('a'*32)+'"}')==run('normal')
for x in ['{"ubus_rpc_session":"short"}','{"ubus_rpc_session":42}','{"ubus_rpc_session":"'+('Z'*32)+'"}','{"ubus_rpc_session":"'+('0'*32)+'","path":"/etc"}','["'+('0'*32)+'"]','{"path":"/etc/shadow"}','{"device":"../../etc"}','{"args":"x"}','{"x":"'+('a'*300)+'"}','null','{};cmd']:
 assert not run('normal',x)['ok']
# Actual runtime entrypoint with no access to host sysfs; error or inventory, never writes.
direct=subprocess.check_output(cmd+[str(script),'list'],env=env,text=True);assert json.loads(direct)=={'inventory':{}}
print('PASS ARM64 actual Lua/JSON/nixio module loading, symlink USB classification, dev_t proof, mountinfo aliases, extroot/bind/nested targets, escaped targets, unavailable/partial/forged request rejection')
