#!/usr/bin/env python3
"""Actual ARM64 Lua/JSON/Nixio/OpenSSL with synthetic read-only LAN/storage.
No hardware, real UCI writes, kernel modules, nft insertion or daemon starts."""
import argparse,base64,hashlib,json,os,pathlib,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('rootfs',type=pathlib.Path);p.add_argument('qemu',type=pathlib.Path)
p.add_argument('--ib',type=pathlib.Path,required=True);p.add_argument('--vsftpd',type=pathlib.Path);a=p.parse_args()
root,qemu,ib=map(pathlib.Path.resolve,(a.rootfs,a.qemu,a.ib))
repo=pathlib.Path(__file__).resolve().parents[1];mod=repo/'overlay/usr/lib/lua/luci/ponwrt_fileshare.lua'
env=dict(os.environ,LUA_PATH=f'{repo}/overlay/usr/lib/lua/?.lua;{root}/usr/lib/lua/?.lua;{root}/usr/lib/lua/?/init.lua;;',LUA_CPATH=f'{root}/usr/lib/lua/?.so;;')
cmd=[str(qemu),'-L',str(root),str(root/'usr/bin/lua5.1')]
LUA=r'''
local M=require('luci.ponwrt_fileshare')
local J=require('luci.jsonc')
local function clone(v)return J.parse(J.stringify(v)) end
local st={up=true,device='br-lan',l3_device='br-lan',['ipv4-address']={{address='10.0.0.1',mask=24}},route={}}
local zones={{name='lan',network={'lan'}},{name='wan',network={'wan','wan6'}}}
local ifaces={{interface='lan',device='br-lan',l3_device='br-lan'},{interface='wan',device='pon0.81',l3_device='pppoe-wan'}}
local lan=M.lan(st,zones,ifaces);assert(lan and lan.ip=='10.0.0.1' and lan.cidr=='10.0.0.0/24')
for _,change in ipairs({
 function(s,z,i)s.up=false end,
 function(s,z,i)s.device='pon0' end,
 function(s,z,i)s.l3_device='br-lan;reboot' end,
 function(s,z,i)s['ipv4-address'][1].address='8.8.8.8' end,
 function(s,z,i)s['ipv4-address'][1].address='192.168.1.0' end,
 function(s,z,i)s['ipv4-address'][2]={address='10.0.0.2',mask=24} end,
 function(s,z,i)s.route={{target='0.0.0.0',mask=0}} end,
 function(s,z,i)z[1].network={'lan','wan'} end,
 function(s,z,i)z[2].network={'lan'} end,
 function(s,z,i)z[2].device={'br-lan'} end,
 function(s,z,i)z[2].device={'*'} end,
 function(s,z,i)i[2].l3_device='br-lan' end,
 function(s,z,i)i[1].interface='not-lan' end
}) do local s,z,i=clone(st),clone(zones),clone(ifaces);change(s,z,i);assert(not M.lan(s,z,i),'invalid LAN accepted') end
assert(not M.lan(st,zones,nil))
local obs={lan=lan,info={ok=true,complete=true,mounts_complete=true,devices={
 {dev='/dev/sda1',identity='8:1',size=12345,mounts={{target='/mnt/media',root='/',fstype='ext4',readonly=false}}},
 {dev='/dev/sdb1',identity='8:17',mounts={{target='/overlay',root='/',fstype='ext4',readonly=false}}}},
 targets={{target='/mnt/media',identity='8:1'}}},
 blocks={['/dev/sda1']={dev='/dev/sda1',uuid='ABCD-1234',type='ext4'},['/dev/sdb1']={dev='/dev/sdb1',uuid='1234-ABCD',type='ext4'}}}
local yes=function()return true end
local no=function()return false end
local r=M.select(obs,'/mnt/media','abcd-1234',nil,yes,no);assert(r and r.dev=='/dev/sda1' and r.identity=='8:1')
for _,v in ipairs({'/','/overlay','/mnt','/mnt/../etc','/mnt/data/sub','/mnt/foo;reboot','/mnt/a\n'}) do assert(not M.select(obs,v,'ABCD-1234',nil,yes,no)) end
assert(not M.select(obs,'/mnt/media','ABCD-1234',nil,no,no),'symlink accepted')
assert(not M.select(obs,'/mnt/media','ABCD-1234','8:2',yes,no),'hotplug identity accepted')
assert(not M.select(obs,'/mnt/media','1234-ABCD',nil,yes,no),'wrong UUID accepted')
for _,change in ipairs({
 function(x)x.info.complete=false end,
 function(x)x.info.mounts_complete=false end,
 function(x)x.info.devices[1].mounts[1].root='/sub' end,
 function(x)x.info.devices[1].mounts[2]={target='/overlay',root='/',readonly=true} end,
 function(x)x.info.devices[1].mounts[2]={target='/mnt/alias',root='/',readonly=true} end,
 function(x)x.info.targets[2]={target='/mnt/media/nested',identity='8:17'} end,
 function(x)x.info.targets[2]={target='/mnt/media',identity='8:17'} end,
 function(x)x.info.targets={} end,
 function(x)x.blocks.duplicate={dev='/dev/sdc1',uuid='abcd-1234'} end,
 function(x)x.blocks['/dev/sda1'].uuid='EEEE-FFFF' end,
 function(x)x.info.devices[1].identity='8:34' end
}) do local x=clone(obs);change(x);assert(not M.select(x,'/mnt/media','ABCD-1234','8:1',yes,no),'stale/unsafe disk accepted') end
local req={path='/mnt/media',uuid='ABCD-1234',identity='8:1',readonly=false}
local select=function(x,p,u,i)return M.select(x,p,u,i,yes,no)end
local missing=clone(obs);missing.blocks['/dev/sda1']=nil
local z,why=select(missing,req.path,req.uuid,req.identity);assert(not z and why=='uuid-unavailable')
local reason,retry=M.observation_check('smb',missing,req,lan,select);assert(reason=='uuid-unavailable' and retry)
missing.blocks['/dev/sda1']={dev='/dev/sda1',uuid='EEEE-FFFF'};reason,retry=M.observation_check('smb',missing,req,lan,select);assert(reason=='uuid' and not retry)
missing=clone(obs);missing.blocks.duplicate={dev='/dev/sdc1',uuid='ABCD-1234'};reason,retry=M.observation_check('smb',missing,req,lan,select);assert(reason=='uuid' and not retry)
missing=clone(obs);missing.info.devices[1].identity='8:2';reason,retry=M.observation_check('smb',missing,req,lan,select);assert(reason=='device' and not retry)
missing=clone(obs);missing.lan_complete=false;reason,retry=M.observation_check('smb',missing,req,lan,select);assert(reason=='lan-read' and retry)
missing=clone(obs);missing.ipv6_complete=false;reason,retry=M.observation_check('smb',missing,req,lan,select);assert(reason=='lan-ipv6-read' and retry)
missing=clone(obs);missing.lan.ip='10.0.0.7';reason,retry=M.observation_check('smb',missing,req,lan,select);assert(reason=='lan-changed' and not retry)
assert(not M.observation_check('smb',obs,req,lan,select))
local x=clone(obs);x.info.devices[1].mounts[2]={target='/tmp/ponwrt-share-ftp-jail/data',root='/',readonly=true}
assert(not M.select(x,'/mnt/media','ABCD-1234','8:1',yes,no))
assert(M.select(x,'/mnt/media','ABCD-1234','8:1',yes,function(p)return p=='/tmp/ponwrt-share-ftp-jail/data' end))
x.info.devices[1].mounts[2].readonly=false
assert(not M.select(x,'/mnt/media','ABCD-1234','8:1',yes,yes))
for _,v in ipairs({'short','abcdefghijkl:','abcde fghijkl','abcdefghijkl"','abcdefghijkl\n','abcdefghijkl\\','密码Password123',string.rep('a',65)}) do assert(not M.valid_password(v)) end
assert(M.valid_password('FixtureOnlyPassword1!#'))
local ftp=M.ftp_config('/tmp/ponwrt-share-ftp',lan)
for _,v in ipairs({'listen_address=10.0.0.1','listen_ipv6=NO','anonymous_enable=NO','write_enable=NO','chroot_local_user=YES','allow_writeable_chroot=NO','guest_username=ponwrtshare','userlist_deny=NO','port_enable=NO','pasv_min_port=50100','pasv_max_port=50115','log_ftp_protocol=NO'}) do assert(ftp:find(v,1,true),v) end
local smb=M.smb_config('/tmp/ponwrt-share-smb',lan)
for _,v in ipairs({'interfaces = br-lan','bind interfaces only = yes','server min protocol = SMB3_00','server max protocol = SMB3_11','server signing = mandatory','smb3 encryption = mandatory','map to guest = Never','restrict anonymous = 2','read only = yes','guest ok = no','valid users = ponwrtshare','force user = ponwrtshare'}) do assert(smb:find(v,1,true),v) end
for _,p in ipairs({'ftp','smb'}) do
 local nft=M.guard_config(p,lan)
 for _,v in ipairs({'create table inet ponwrt_share_'..p,'priority -10','ct state { established, related } ct direction reply','meta nfproto ipv6','iifname != "br-lan"','ip daddr != 10.0.0.1','ip saddr != 10.0.0.0/24',' drop'}) do assert(nft:find(v,1,true),v) end
 assert(not nft:find(' accept\n',1,true))
end
print('PASS ARM64 LAN topology, unique direct USB UUID/path/identity, nested/alias/readonly bind, invalid credentials, fixed SMB3/FTP config and explicit guard grammar')
'''
# Keep the production runtime module and actual native libraries. Only fixtures
# replace current kernel/UBUS observations in pure validation functions.
subprocess.run(cmd+['-e',LUA],env=env,check=True)
# Real native filesystem mode parsing and state helper regression. No UCI,
# daemon, share path, actual USB or firewall mutation.
STATE_TEST=r"""
local M,F,N=require('luci.ponwrt_fileshare'),require('nixio.fs'),require('nixio')
local parent=os.getenv('PONWRT_SHARE_TEST')
local state=parent..'/state'
local seen,functions={},{}
local function visit(fn)
 if seen[fn] then return end;seen[fn]=true
 for i=1,100 do
  local k,v=debug.getupvalue(fn,i);if not k then break end
  if k=='STATE' then debug.setupvalue(fn,i,state)
  elseif type(v)=='function' then functions[k]=v;visit(v) end
 end
end
visit(M.action);visit(M.status);visit(M.supervise);visit(M.recover)
assert(functions.state_dir and functions.safe_write)
N.umask('077')
local root=N.getuid()==0
assert((not not functions.state_dir())==root)
local d=assert(F.lstat(state));assert(d.type=='dir' and tonumber(d.modedec)==700 and d.uid==N.getuid())
local f=state..'/fixture'
assert((not not functions.safe_write(f,'fixture'))==root)
local x=assert(F.lstat(f));assert(x.type=='reg' and tonumber(x.modedec)==600 and x.uid==N.getuid())
assert(F.chmod(f,'644'));assert(not functions.safe_write(f,'changed'))
assert(functions.jail_dir);assert((not not functions.jail_dir(state..'/jail'))==root)
assert(tonumber(F.lstat(state..'/jail').modedec)==755 and tonumber(F.lstat(state).modedec)==700)
assert(not functions.jail_dir(state..'/jail'),'existing directory must not be reused')
print('PASS actual ARM64 share state mode handling 0700/0600 + fail-closed existing invalid file; root='..tostring(root))
"""
with tempfile.TemporaryDirectory(prefix='ponwrt-share-state-') as d:
 subprocess.run(cmd+['-e',STATE_TEST],env={**env,'PONWRT_SHARE_TEST':d},check=True)
# Actual executable RPC parser receives authorized HTTP ubus metadata through
# stdin. Mock only the downstream mutation function: no real service starts.
rpc=repo/'overlay/usr/libexec/rpcd/ponwrt.fileshare'
def gate(method,params):
 code='arg={"call",'+json.dumps(method)+'};'+'''
package.preload['luci.ponwrt_fileshare']=function()
 return {status=function() return {ok=true,accepted='status'} end,
  action=function(method,q)return {ok=true,accepted=method,params=q} end}
end
dofile('''+json.dumps(str(rpc))+')'
 return json.loads(subprocess.check_output(cmd+['-e',code],env=env,input=json.dumps(params).encode()))
token='a'*32
assert gate('status',{})==gate('status',{'ubus_rpc_session':token})=={'ok':True,'accepted':'status'}
for method,params in [('start',{'protocol':'ftp','path':'/mnt/media','uuid':'ABCD-1234','password':'FixtureOnlyPassword1!#','autostart':False,'ack':True}),('stop',{'protocol':'ftp'}),('forget',{'protocol':'smb','ack':True})]:
 assert gate(method,{**params,'ubus_rpc_session':token})=={'ok':True,'accepted':method,'params':params}
 for invalid in ({**params,'ubus_rpc_session':'xyz'}, {**params,'ubus_rpc_session':31}, {**params,'path2':'/etc'},[{**params}]):
  assert gate(method,invalid)=={'ok':False,'error':'invalid'}
for invalid in ({'ubus_rpc_session':'z'*32},{'ubus_rpc_session':'0'*32,'path':'/etc'},['bad']):
 assert gate('status',invalid)=={'ok':False,'error':'invalid'}
print('PASS actual ARM64 RPC HTTP transport metadata whitelist, stripped before action, rejects malformed token/unknown keys/nonobject')
with tempfile.TemporaryDirectory() as td:
 td=pathlib.Path(td);apk=ib/'staging_dir/host/bin/apk'
 package=next((ib/'packages').glob('libopenssl-legacy-*.apk'))
 subprocess.run([apk,'--allow-untrusted','extract','--no-chown','--destination',td,package],check=True)
 provider=next(td.rglob('legacy.so'));openssl=[str(qemu),'-L',str(root),'-E','OPENSSL_MODULES='+str(provider.parent),str(root/'usr/bin/openssl'),'dgst','-md4','-binary','-provider','legacy']
 def digest(v):return subprocess.check_output(openssl,input=v.encode('utf-16le'))
 assert digest('password').hex()=='8846f7eaee8fb117ad06bdd830b7586c'
 raw=digest('FixtureOnlyPassword1!#');expected=base64.b64encode(raw).decode()
 # Inject only fixed exec result into hash helper while verifying exact secret
 # pipe bytes and argv; real ARM64 openssl digest above proves algorithm.
 script="local M=require('luci.ponwrt_fileshare'); local raw=string.char("+','.join(map(str,raw))+");"
 script+=r'''
 local replaced=false
 for i=1,20 do
  local n=debug.getupvalue(M.nt_hash,i)
  if not n then break end
  if n=='run' then
   debug.setupvalue(M.nt_hash,i,function(p,argv,input,max)
    assert(p=='/usr/bin/openssl' and table.concat(argv,' ')=='dgst -md4 -binary -provider legacy' and max==16)
    assert(input==('FixtureOnlyPassword1!#'):gsub('.',function(c)return c..'\0' end))
    return true,raw
   end)
   replaced=true;break
  end
 end
 assert(replaced);print(M.nt_hash('FixtureOnlyPassword1!#'))
 '''
 out=subprocess.check_output(cmd+['-e',script],env=env,text=True).strip();assert out==expected,(out,expected)
 print('PASS actual ARM64 OpenSSL legacy MD4 known NT vector and native DB base64 encoding; secret supplied only as pipe bytes')
 if a.vsftpd:
  # Parse real native binary in isolated cloud with network explicitly off.
  # Missing service account/root privilege is expected; no listen occurs.
  code="local M=require('luci.ponwrt_fileshare');print(M.ftp_config('/tmp/ponwrt-fixture-not-live',{ip='127.0.0.1',device='lo',cidr='127.0.0.0/24'}))"
  config=td/'ftp.conf';config.write_bytes(subprocess.check_output(cmd+['-e',code],env=env));config.chmod(0o600)
  p=subprocess.run([str(qemu),'-L',str(root),str(a.vsftpd.resolve()),str(config),'-olisten=NO','-olisten_ipv6=NO'],capture_output=True,timeout=5)
  out=(p.stdout+p.stderr).decode(errors='replace')
  assert 'unrecognised variable' not in out.lower() and 'bad bool value' not in out.lower(),out
  print('PASS native vsftpd config parser (no listener; cloud lacks device runtime)')
