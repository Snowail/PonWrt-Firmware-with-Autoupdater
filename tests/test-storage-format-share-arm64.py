#!/usr/bin/env python3
"""Exact ARM64 ext4 formatter and same-descriptor readback, sparse files only."""
import json, os, subprocess, sys, tempfile
from pathlib import Path
assert len(sys.argv)==3, "usage: test-storage-format-share-arm64.py ROOTFS QEMU"
root=Path(sys.argv[1]).resolve(); qemu=Path(sys.argv[2]).resolve()
repo=Path(__file__).resolve().parents[1]
env={**os.environ,'LUA_PATH':f'{repo}/overlay/usr/lib/lua/?.lua;{root}/usr/lib/lua/?.lua;;','LUA_CPATH':f'{root}/usr/lib/lua/?.so;;'}
arm=[str(qemu),'-L',str(root)]
mkfs=root/'usr/sbin/mkfs.ext4'
if not mkfs.exists():mkfs=root/'sbin/mkfs.ext4'
assert mkfs.is_file()
lua=r"""
local N=require'nixio'
local m=require'luci.ponwrt_disks'
local gid=32881
local p={name='ponwrtshare',uid=32880,gid=gid,shell='/bin/false',dir='/var/empty'}
local g={name='ponwrtshare',gid=gid}
local sp={pwdp='!'}
local groups='root:x:0:\nponwrtshare:x:32881:\n'
local passwd='root:x:0:0:root:/root:/bin/ash\nponwrtshare:x:32880:32881:Share:/var/empty:/bin/false\n'
local fake={getpw=function() return p end,getgr=function() return g end,getsp=function() return sp end}
local function read(path) return path=='/etc/group' and groups or passwd end
assert(m.share_gid(fake,read)==gid)
local origg,origp=groups,passwd
for _,bad in ipairs{
 'other:x:32881:\n','ponwrtshare:x:32881:\n','extra:x:40000:ponwrtshare\n',
 'ponwrtshare:x:32881:someone\n','badline\n'} do
 groups=origg..bad;assert(not m.share_gid(fake,read),bad)
end
groups=origg
for _,bad in ipairs{
 'other:x:40001:32881::/var/empty:/bin/false\n',
 'other:x:32880:40001::/var/empty:/bin/false\n',
 'ponwrtshare:x:32880:32881::/var/empty:/bin/false\n',
 'badline\n'} do
 passwd=origp..bad;assert(not m.share_gid(fake,read),bad)
end
passwd=origp
sp.pwdp='passwordhash';assert(not m.share_gid(fake,read));sp.pwdp='!'
p.shell='/bin/ash';assert(not m.share_gid(fake,read));p.shell='/bin/false'
g.gid=1;assert(not m.share_gid(fake,read));g.gid=gid
assert(m.share_gid(fake,read)==gid)
local path,uuid,want,size=arg[1],arg[2],arg[3]=='yes',tonumber(arg[4])
local fd=assert(N.open(path,'r'))
assert(not not m.ext4_root(fd,size,uuid,gid)==want,path)
assert(not m.ext4_root(fd,size,uuid,gid+1))
assert(not m.ext4_root(fd,size,'00000000-0000-0000-0000-000000000001',gid))
assert(not m.ext4_root(fd,1024,uuid,gid))
fd:close()
-- Exercise the actual worker's execute closure with native Lua and isolated
-- proof/run dependencies. No actual ioctl, block devices or data writes;
-- exact formatter argv and old/new metadata branches are still real code.
local function up(f,name,v)
 for i=1,100 do
  local key,old=debug.getupvalue(f,i);if not key then break end
  if key==name then if v~=nil then debug.setupvalue(f,i,v) end;return old end
 end
 error('missing upvalue '..name)
end
local execute=up(m.worker,'execute')
local realN=up(execute,'N');local realF=up(execute,'F')
local origopen=realN.open;local origstat=realF.stat
local disk={name='sda',path='/sys/devices/test',id='8:0',diskseq='22',bytes=size*2,logical=512}
local part={name='sda1',id='8:1',start=2048,sectors=size/512}
local olduuid='11111111-1111-1111-1111-111111111111'
local before={disk=disk,wanted=part,fingerprint='confirmed',meta={sda1={uuid=olduuid,type='ext4'}}}
local after={disk=disk,wanted=part,fingerprint='new',meta={sda1={uuid=uuid,type='ext4'}}}
local plan={target='sda1',action='format',filesystem='ext4',fingerprint='confirmed',share_gid=gid}
local calls,writes,gidnow,failread=0,0,gid,false
local function proof(name)
 assert(name=='sda1');calls=calls+1
 return calls<=2 and before or after
end
up(execute,'proof',proof)
up(execute,'run',function(path,args)
 writes=writes+1
 assert(path:match('/mkfs%.ext4$'))
 assert(#args==4 and args[1]=='-F' and args[2]=='-E')
 assert(args[3]=='nodiscard,lazy_itable_init=1,lazy_journal_init=1,root_owner=0:32881,root_perms=2775')
 assert(args[4]:match('^/proc/%d+/fd/%d+$'))
 return 0,''
end)
m.share_gid=function()return gidnow end
realN.open=function(p,flags)
 assert(p=='/dev/sda1')
 local actual=assert(origopen(path,'r'))
 return {stat=function()return {type='blk',rdev=8*256+1}end,
  fileno=function()return actual:fileno()end,
  seek=function(_,...)return actual:seek(...)end,
  readall=function(_,...)return actual:readall(...)end,
  close=function()actual:close()end}
end
realF.stat=function(p)
 assert(p:match('^/proc/%d+/fd/%d+$'))
 return {type='blk',rdev=8*256+1}
end
local function attempt()
 calls,writes=0,0
 local ok,why=execute(plan)
 return ok,why,writes
end
local ok,why,w=attempt()
 assert(ok==want and w==1 and (want or why=='readback-failed'),tostring(why))
gidnow=gid+1;ok,why,w=attempt();assert(not ok and why=='share-account' and w==0)
gidnow=gid;plan.fingerprint='unconfirmed';ok,why,w=attempt();assert(not ok and why=='device-changed' and w==0)
plan.fingerprint='confirmed';after.meta.sda1.uuid=olduuid;ok,why,w=attempt();assert(not ok and why=='readback-failed' and w==1)
after.meta.sda1.uuid=uuid;after.meta.sdb1={uuid=uuid};ok,why,w=attempt();assert(not ok and why=='readback-failed' and w==1)
realN.open=origopen;realF.stat=origstat
print('PASS native service identity, actual execute argv and ext4 root/UUID/geometry readback: '..path)
"""
with tempfile.TemporaryDirectory() as d:
 d=Path(d);script=d/'verify.lua';script.write_text(lua)
 models=[
  ('default',32*1024*1024,[],True),
  ('1k',32*1024*1024,['-b','1024','-O','^64bit'],True),
  ('4k',128*1024*1024,['-b','4096','-O','64bit'],True),
  ('old-default',32*1024*1024,[],False),
 ]
 for kind,size,args,want in models:
  image=d/(kind+'.img')
  with image.open('wb') as f:f.truncate(size)
  assert image.is_file() and not image.is_symlink()
  opts='nodiscard,lazy_itable_init=1,lazy_journal_init=1'+(',root_owner=0:32881,root_perms=2775' if want else '')
  subprocess.run(arm+['-E',f'LD_LIBRARY_PATH={root}/usr/lib:{root}/lib',str(mkfs),'-F','-E',opts,*args,str(image)],check=True,stdout=subprocess.DEVNULL)
  uuid=subprocess.check_output(['blkid','-p','-s','UUID','-o','value',str(image)],text=True).strip()
  # Independent e2fsprogs reader corroborates raw Lua parser.
  inode=subprocess.check_output(['debugfs','-R','stat <2>',str(image)],text=True,stderr=subprocess.DEVNULL)
  assert ('Mode:  02775' in inode and 'Group: 32881' in inode) if want else ('Mode:  0755' in inode and 'Group:     0' in inode),inode
  assert 'User:     0' in inode,inode
  subprocess.run(arm+[str(root/'usr/bin/lua5.1'),str(script),str(image),uuid,'yes' if want else 'no',str(size)],check=True,env=env)
 print('PASS exact ARM64 ext4 permission creation, 1K/4K and 32/64-bit layouts; ordinary existing root remains unchanged')
