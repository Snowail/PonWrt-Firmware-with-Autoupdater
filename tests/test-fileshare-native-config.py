#!/usr/bin/env python3
"""Actual ARM64 raw libuci named section creation, preservation and reload."""
import os,subprocess,sys,tempfile
from pathlib import Path
root,qemu=map(Path,sys.argv[1:3])
repo=Path(__file__).resolve().parents[1]
script=r'''
local U,J=require'uci',require'luci.jsonc'
local M=require'luci.ponwrt_fileshare'
local base=os.getenv('PONWRT_SHARE_UCI_TEST')
local real_cursor=U.cursor
-- Only redirect the actual C binding's input dirs, not its methods.
U.cursor=function()return real_cursor(base..'/config',base..'/saved') end
local function get(fn,key)for i=1,100 do local n,v=debug.getupvalue(fn,i);if n==key then return v end;if not n then break end end;error(key)end
local start=get(M.action,'start')
local save=get(start,'save_share')
local saved=get(M.status,'saved')
local u=U.cursor();assert(u:load('ponwrt_fileshare'));assert(u.section==nil)
assert(u:get('ponwrt_fileshare','smb')=='share' and u:get('ponwrt_fileshare','ftp')==nil)
local r={path='/mnt/media',uuid='ABCD-1234',shares={{name='Media',directory='media',writable=false},{name='Upload',directory='upload',writable=true}}}
assert(save('ftp',r,false),'first FTP section creation failed')
u=U.cursor();assert(u:load('ponwrt_fileshare'));assert(u:get('ponwrt_fileshare','ftp')=='share')
assert(u:get('ponwrt_fileshare','ftp','path')==r.path and u:get('ponwrt_fileshare','ftp','uuid')==r.uuid)
assert(u:get('ponwrt_fileshare','ftp','autostart')==nil and u:get('ponwrt_fileshare','ftp','password')==nil)
assert(saved('ftp').shares[2].name=='Upload' and saved('ftp').shares[2].writable)
assert(u:get('ponwrt_fileshare','smb','path')=='/mnt/legacy' and u:get('ponwrt_fileshare','smb','autostart')=='1')
assert(save('smb',r,true) and saved('smb').autostart)
assert(save('smb',nil,false) and saved('smb').autostart==false and saved('smb').shares[2].writable)
assert(u:set('ponwrt_fileshare','ftp','foreign') and u:commit('ponwrt_fileshare'))
assert(not save('ftp',r,false),'wrong existing section type accepted')
print('PASS raw ARM64 libuci first FTP section creation, reload, multi-directory data, SMB legacy preservation, no FTP credentials/autostart, wrong section refused')
'''
with tempfile.TemporaryDirectory(prefix='ponwrt-fileshare-native-uci-') as d:
 t=Path(d);(t/'config').mkdir();(t/'saved').mkdir()
 (t/'config/ponwrt_fileshare').write_text("config share 'smb'\n option path '/mnt/legacy'\n option uuid 'AAAA-1111'\n option autostart '1'\n")
 env=dict(os.environ,PONWRT_SHARE_UCI_TEST=d,LUA_PATH=f'{repo}/overlay/usr/lib/lua/?.lua;{root}/usr/lib/lua/?.lua;;',LUA_CPATH=f'{root}/usr/lib/lua/?.so;;')
 subprocess.run([str(qemu),'-L',str(root),str(root/'usr/bin/lua5.1'),'-e',script],env=env,check=True)
