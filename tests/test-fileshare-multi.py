#!/usr/bin/env python3
"""Actual ARM64 Lua/Nixio tests with isolated temp dirs and mountinfo fixtures."""
import os,subprocess,sys,tempfile
from pathlib import Path
root,qemu=map(Path,sys.argv[1:3])
repo=Path(__file__).resolve().parents[1]
script=r'''
local M,J,N,F=require'luci.ponwrt_fileshare',require'luci.jsonc',require'nixio',require'nixio.fs'
local function share(name,directory,writable)return {name=name,directory=directory,writable=writable}end
assert(M.valid_password('Password1') and M.valid_password('abcd1234'))
for _,x in ipairs({'12345678','abcdefgh','abc1234','abcd1234:',string.rep('a',65)})do assert(not M.valid_password(x),x)end
local legacy=M.shares('smb',nil);assert(#legacy==1 and legacy[1].name=='USB' and legacy[1].directory=='' and not legacy[1].writable)
assert(M.shares('ftp','')[1].name=='data' and not M.shares('ftp',nil)[1].writable)
local shares={share('Media','media',false),share('Incoming','uploads/new',true)}
assert(M.shares('smb',J.stringify(shares)) and M.shares('ftp',shares))
for _,bad in ipairs({
 {share('Media','../etc',false)}, {share('Media','/etc',false)}, {share('Media','a//b',false)},
 {share('Media','a/../b',false)}, {share('Media','a/',false)}, {share('Media','a\\b',false)},
 {share('global','a',true)}, {share('Media]','a',false)}, {share('x','a',0)},
 {share('x','a',true),share('X','b',false)}, {share('x','a',true),share('y','A',false)},
 {share('x','a',true),share('y','a/sub',false)}, {share('x','',true),share('y','b',false)},
})do assert(not M.shares('smb',bad),J.stringify(bad))end
local lan={device='br-lan',ip='192.0.2.1',cidr='192.0.2.0/24'}
local smb=M.smb_config('/tmp/fixture',lan,shares)
assert(smb:find('[Media]\npath = /tmp/fixture/jail/Media\nread only = yes',1,true))
assert(smb:find('[Incoming]\npath = /tmp/fixture/jail/Incoming\nread only = no',1,true))
assert(smb:find('server signing = mandatory',1,true) and smb:find('smb3 encryption = mandatory',1,true))
local ftp=M.ftp_config('/tmp/fixture',lan,shares)
assert(ftp:find('local_root=/tmp/fixture-jail',1,true) and ftp:find('secure_chroot_dir=/tmp/fixture/empty',1,true))
-- Root-only creation and no unsafe existing home/jail acceptance.
local nodes={}
local fs={
 lstat=function(p)return nodes[p]end,
 mkdir=function(p,mode)if nodes[p] then return false end;nodes[p]={type='dir',uid=0,gid=0,modedec=tonumber(mode)};return true end,
 chmod=function(p,mode)nodes[p].modedec=tonumber(mode);return true end,
 chown=function(p,uid,gid)nodes[p].uid=uid;nodes[p].gid=gid;return true end,
 realpath=function(p)return p=='/var/empty' and '/tmp/empty' or p end,
 dir=function(p)return function()return nodes[p].entry end end,
}
local guest={uid=32768,gid=32768,dir='/var/empty'}
assert(not M.ftp_home('/var/empty',fs,guest,false))
assert(M.ftp_home('/var/empty',fs,guest,true) and nodes['/var/empty'].modedec==755)
nodes['/var/empty'].entry='unexpected';assert(not M.ftp_home('/var/empty',fs,guest,true));nodes['/var/empty'].entry=nil
nodes['/var/empty'].type='lnk';assert(not M.ftp_home('/var/empty',fs,guest,true));nodes['/var/empty'].type='dir'
nodes['/var/empty'].modedec=777;assert(not M.ftp_home('/var/empty',fs,guest,true))
assert(M.ftp_jail('/tmp/fixture-jail',fs,guest,true) and M.ftp_jail('/tmp/fixture-jail',fs,guest,false))
assert(nodes['/tmp/fixture-jail'].uid==0 and nodes['/tmp/fixture-jail'].gid==32768 and nodes['/tmp/fixture-jail'].modedec==750)
assert(not M.ftp_jail('/tmp/fixture-jail',fs,guest,true))
nodes['/tmp/fixture-jail'].gid=0;assert(not M.ftp_jail('/tmp/fixture-jail',fs,guest,false))
assert(ftp:find('write_enable=YES',1,true) and ftp:find('virtual_use_local_privs=YES',1,true) and ftp:find('anonymous_enable=NO',1,true) and ftp:find('allow_writeable_chroot=NO',1,true))
assert(M.ftp_config('/tmp/fixture',lan,legacy):find('write_enable=NO',1,true))
local base=os.getenv('PONWRT_FS_FIXTURE')
local account={uid=N.getuid(),gid=N.getgid()}
local function check(path,acct)return F.access(path,'rwx') and F.lstat(path).uid==acct.uid end
assert(M.prepare_directory(base,shares[1],account,F,true,check)==base..'/media')
assert(M.prepare_directory(base,shares[2],account,F,true,check)==base..'/uploads/new')
assert(F.lstat(base..'/uploads/new').type=='dir')
local n=0
local function wrapped(fn)local out={};for k,v in pairs(F)do out[k]=v end;return out end
assert(not M.prepare_directory(base,share('Missing','not-created',false),account,F,false,check))
assert(not F.lstat(base..'/not-created'))
assert(F.symlink('/tmp',base..'/escape'))
assert(not M.prepare_directory(base,share('Escape','escape/foo',true),account,F,true,check))
assert(not M.prepare_directory(base,share('Locked','media',true),account,F,true,function()return false end))
-- Extract the actual private mountinfo parser called in both supervision and
-- crash recovery. Neither a fake root nor wrong policy can pass.
local function get(fn,key)for i=1,100 do local n,v=debug.getupvalue(fn,i);if n==key then return v end;if not n then break end end error(key)end
local writable_as=get(M.supervise,'writable_as')
assert(writable_as(base..'/uploads/new',account),'exact native write permission probe failed')
assert(M.active_directory_identity('8:1',F.lstat(base..'/media'))==M.active_directory_identity('8:1',F.lstat(base..'/media')))
assert(M.active_directory_identity('8:1',F.lstat(base..'/media'))~=M.active_directory_identity('8:1',F.lstat(base..'/uploads/new')))
local flags=get(M.supervise,'bind_flags')
local fixture=''
io.open=function(path,mode)
 assert(path=='/proc/self/mountinfo')
 local i=0;return {lines=function()return function()i=i+1;if i==1 then return fixture end end end,close=function()end}
end
local target='/tmp/ponwrt-share-ftp-jail/Incoming'
fixture='101 33 8:1 /uploads/new '..target..' rw,nosuid,nodev,noexec,nosymfollow - ext4 /dev/sda1 rw'
assert(flags(target,'8:1',true,'/uploads/new'))
assert(not flags(target,'8:1',false,'/uploads/new') and not flags(target,'8:1',true,'/media'))
fixture=fixture:gsub(' rw,nosuid',' ro,nosuid')
assert(flags(target,'8:1',false,'/uploads/new'))
fixture=fixture:gsub(',nosymfollow','')
assert(not flags(target,'8:1',false,'/uploads/new'))
-- Actual status combines only verified live mount identities across protocols.
local function inject(fn,key,value)for i=1,100 do local n=debug.getupvalue(fn,i);if n==key then debug.setupvalue(fn,i,value);return end;if not n then break end end error(key)end
local reqs={smb={identity='8:1',shares={{name='Media',directory='media',writable=false},{name='Incoming',directory='uploads/new',writable=true}}},ftp={identity='8:1',shares={{name='DifferentAlias',directory='media',writable=false}}}}
local live={smb=true,ftp=true}
inject(M.status,'observe',function()return nil end)
inject(M.status,'candidates',function()return {} end)
inject(M.status,'account_ok',function()return true end)
inject(M.status,'state',function()return {phase='running'} end)
inject(M.status,'running',function(p)return live[p] end)
inject(M.status,'exists',function()return true end)
inject(M.status,'saved',function()return {} end)
inject(M.status,'provider',function()return true end)
inject(M.status,'creds',function()return false end)
inject(M.status,'smb_observation',function()return {} end)
inject(M.status,'request',function(p)return reqs[p] end)
inject(M.status,'bind_flags',function()return true end)
F.lstat=function(p)return {type='dir',ino=p:find('Incoming',1,true) and 2 or 1} end
assert(M.status().shared_count==2)
live.smb=false;assert(M.status().shared_count==1)
live.ftp=false;assert(M.status().shared_count==0)
live.smb=true;inject(M.status,'bind_flags',function()return false end)
assert(M.status().shared_count==nil)
print('PASS native ARM64 shares migration/validation, 8-character passwords, separate SMB/FTP policies, actual auto-create and symlink refusal, exact per-directory mount flags')
'''
with tempfile.TemporaryDirectory(prefix='ponwrt-fileshare-multi-') as d:
 env=dict(os.environ,PONWRT_FS_FIXTURE=d,LUA_PATH=f'{repo}/overlay/usr/lib/lua/?.lua;{root}/usr/lib/lua/?.lua;;',LUA_CPATH=f'{root}/usr/lib/lua/?.so;;')
 subprocess.run([str(qemu),'-L',str(root),str(root/'usr/bin/lua5.1'),'-e',script],env=env,check=True)
