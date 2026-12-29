-- SPDX-License-Identifier: MIT
-- A narrow self-service operation. No caller-supplied account or SID trust.
local M={}
local N,F,J,U,C=require('nixio'),require('nixio.fs'),require('luci.jsonc'),require('ubus'),require('uci')
local aliasfile='/etc/config/ponwrt_account'
local function fail(code) return {ok=false,error=code} end
local function name(x) return type(x)=='string' and #x>=1 and #x<=32 and x:match('^[A-Za-z_][A-Za-z0-9_.-]*$')~=nil end
local function aliasname(x) return type(x)=='string' and #x>=3 and #x<=32 and x:match('^[a-z][a-z0-9_-]*$')~=nil end
local function sid(x) return type(x)=='string' and #x==32 and x:match('^[0-9a-f]+$')~=nil end
local function cleanfile(p,max,strict)
 local s,e=F.lstat(p)
 if not s then return nil,e==2 end
 if s.type~='reg' or s.uid~=0 or s.gid~=0 or s.nlink~=1 or s.size>max or s.modestr:sub(5,5)=='w' or s.modestr:sub(8,8)=='w' or strict and s.modedec~=600 then return nil,false end
 local raw=F.readfile(p);local t=F.lstat(p)
 if not raw or #raw~=s.size or not t or s.ino~=t.ino or s.dev~=t.dev or s.mtime~=t.mtime or s.ctime~=t.ctime or s.size~=t.size or s.modedec~=t.modedec then return nil,false end
 return raw,true
end
local function unixusers()
 local raw=cleanfile('/etc/passwd',65536,false);if not raw then return nil end
 local users={}
 for line in raw:gmatch('[^\n]+') do
  local user,uid=line:match('^([^:]+):[^:]*:(%d+):')
  if not user or users[user] then return nil end
  users[user]=tonumber(uid)
 end
 return users
end
local function native()
 local users=unixusers();if not users then return nil end
 local c=C.cursor();if not c then return nil end
 local ok,changes=pcall(c.changes,c,'rpcd')
 if not ok or type(changes)=='table' and next(changes) then return nil end
 local known,duplicate,loginNames={},{},{}
 local success=pcall(c.foreach,c,'rpcd','login',function(s)
  local u=s.username
  if name(u) then
   if loginNames[u] then duplicate[u]=true end
   loginNames[u]=true;known[u]=s.password
  end
 end)
 if not success then return nil end
 return {users=users,logins=known,dups=duplicate,loginNames=loginNames}
end
local function eligible(n,user)
 return n and name(user) and n.users[user]~=nil and (user=='root' and n.users[user]==0 or user~='root' and n.users[user]~=0)
        and not n.dups[user] and n.logins[user]=='$p$'..user
end
local function configured()
 local raw,ok=cleanfile(aliasfile,160,true)
 if not ok then return nil,false end
 if not raw then return 'root',true,nil end
 local a=raw:match("^config account 'main'\n\toption alias '([a-z][a-z0-9_-]*)'\n$")
 if not aliasname(a) then return nil,false end
 return a,true,raw
end
local function validalias(n,a)
 return eligible(n,'root') and aliasname(a) and (a=='root' or n.users[a]==nil and not n.loginNames[a] and not n.dups[a])
end
local function request(method)
 local raw=io.read(32769);if not raw or #raw>32768 then return nil end
 local a=J.parse(raw);if type(a)~='table' or not sid(a.ubus_rpc_session) then return nil end
 local spec=method=='status' and {} or method=='alias' and {alias=true,old=true} or method=='password' and {old=true,new=true,confirm=true}
 if not spec then return nil end
 for k,v in pairs(a) do if k~='ubus_rpc_session' and (not spec[k] or type(v)~='string') then return nil end end
 for k in pairs(spec) do if type(a[k])~='string' then return nil end end
 return a
end
local function session(bus,s,method)
 local a=bus:call('session','get',{ubus_rpc_session=s})
 local v=a and a.values
 if type(v)~='table' or not name(v.username) or not sid(v.token) then return nil end
 local p=bus:call('session','access',{ubus_rpc_session=s,scope='ubus',object='ponwrt.account',['function']=method})
 if not p or p.access~=true then return nil end
 return v.username
end
local function verify(bus,user,pw)
 if type(pw)~='string' or #pw>512 or pw:find('[%z\1-\31\127]') then return false end
 local auth=bus:call('session','login',{username=user,password=pw,timeout=5})
 local token=auth and auth.ubus_rpc_session
 if not sid(token) then return false end
 -- This credential check is not a web login and must never leave a session.
 bus:call('session','destroy',{ubus_rpc_session=token})
 local remains=bus:call('session','get',{ubus_rpc_session=token})
 return not remains or not remains.values
end
local function policy(pw)
 if type(pw)~='string' or #pw<8 or #pw>128 or pw:find('[%z\1-\31\127]') then return false end
 local c=C.cursor()
 if not c then return false end
 local p=c:get_all('rpcd','policy')
 if not p or p.enabled~='1' then return true end
 local min=tonumber(p.pw_length or '8')
 if not min or min<1 or min>128 or #pw<min then return false end
 if p.digits=='1' and not pw:find('%d') then return false end
 if p.uc_lc=='1' and (not pw:find('%u') or not pw:find('%l')) then return false end
 if p.special_characters=='1' and not pw:find('[^%w%s]') then return false end
 return true
end
local function shadow(user)
 local raw=cleanfile('/etc/shadow',262144,false);if not raw then return nil end
 local hash,count=nil,0
 for line in raw:gmatch('[^\n]+') do
  local u,h=line:match('^([^:]+):([^:]*):')
  if u==user then hash=h;count=count+1 end
 end
 if count~=1 then return nil end
 return hash
end
local function matches_hash(pw,hash)
 if hash=='' then return pw=='' end
 if type(hash)~='string' or hash:sub(1,1)=='!' or hash:sub(1,1)=='*' then return false end
 local ok,value=pcall(N.crypt,pw,hash)
 return ok and value==hash
end
local function passwd(user,pw,empty)
 local r,w=N.pipe();if not r then return false end
 local pid=N.fork()
 if pid==0 then
  w:close()
  local null=N.open('/dev/null','w+')
  if not null or not N.dup(r,N.stdin) or not N.dup(null,N.stdout) or not N.dup(null,N.stderr) then os.exit(127) end
  r:close();null:close()
  -- No secret in argv, environment, shell, filename, or RPC log.
  if empty then N.exec('/usr/bin/timeout','-k','2s','12s','/bin/busybox','passwd','-d',user)
  else N.exec('/usr/bin/timeout','-k','2s','12s','/bin/busybox','passwd',user) end
  os.exit(127)
 end
 r:close()
 if not pid then w:close();return false end
 if not empty then if not w:writeall(pw..'\n'..pw..'\n') then w:close();N.waitpid(pid);return false end end
 w:close()
 local _,why,code=N.waitpid(pid)
 return why=='exited' and code==0
end
local function saveAlias(a,old)
 local dir=F.lstat('/etc/config')
 if not dir or dir.type~='dir' or dir.uid~=0 or dir.gid~=0 or dir.modestr:sub(5,5)=='w' or dir.modestr:sub(8,8)=='w' then return false end
 local randomness=N.open('/dev/urandom','r');if not randomness then return false end
 local bits=randomness:read(16);randomness:close();if not bits or #bits~=16 then return false end
 local key=bits:gsub('.',function(c)return string.format('%02x',c:byte())end)
 local tmp=aliasfile..'.new-'..key
 local f=N.open(tmp,N.open_flags('wronly','creat','excl'),'600');if not f then return false end
 local content="config account 'main'\n\toption alias '"..a.."'\n"
 local ok=f:writeall(content);f:close()
 if not ok or not F.chmod(tmp,'600') then F.unlink(tmp);return false end
 local proof,safe=cleanfile(tmp,160,true)
 local _,current_ok,current=configured()
 if not safe or proof~=content or not current_ok or current~=old or not validalias(native(),a) then F.unlink(tmp);return false end
 if not F.rename(tmp,aliasfile) then F.unlink(tmp);return false end
 local v,good=configured()
 return good and v==a
end
function M.call(method)
 local a=request(method);if not a then return fail('invalid') end
 local bus=U.connect();if not bus then return fail('session') end
 local user=session(bus,a.ubus_rpc_session,method);if not user then return fail('session') end
 local n=native();local supported=eligible(n,user)==true
 local alias,readable,raw=configured()
 if method=='status' then
  return {ok=true,username=user,alias=user=='root' and readable and validalias(n,alias) and alias or user,
   passwordSupported=supported,aliasSupported=user=='root' and supported and readable,aliasConflict=user=='root' and (not readable or raw~=nil and not validalias(n,alias)) or false}
 end
 if not supported then return fail('unsupported') end
 if not verify(bus,user,a.old) then return fail('reauth') end
 -- Repeat the native session and account mapping after reauthentication.
 if session(bus,a.ubus_rpc_session,method)~=user or not eligible(native(),user) then return fail('session') end
 if method=='alias' then
  if user~='root' or not readable then return fail('unsupported') end
  if not validalias(native(),a.alias) then return fail('collision') end
  if a.alias==alias then return {ok=true,alias=alias} end
  if not saveAlias(a.alias,raw) then return fail('conflict') end
  return {ok=true,alias=a.alias}
 end
 if a.new~=a.confirm or a.new==a.old or not policy(a.new) then return fail('policy') end
 local prior=shadow(user);if prior==nil or prior:sub(1,1)=='!' or prior:sub(1,1)=='*' then return fail('unsupported') end
 if not matches_hash(a.old,prior) then return fail('conflict') end
 -- The native BusyBox password edit has its own atomic shadow lock.
 passwd(user,a.new,false);local after=shadow(user)
 local ours=after and after~=prior and matches_hash(a.new,after)
 if ours and verify(bus,user,a.new) then return {ok=true} end
 if after and after~=prior then
  -- Do not roll back someone else's intervening password change. Restore
  -- only a hash proven to represent our new password and still current.
  if not ours or shadow(user)~=after or not eligible(native(),user) then return fail('rollback_failed') end
  if not passwd(user,a.old,prior=='') or not verify(bus,user,a.old) then return fail('rollback_failed') end
 end
 return fail('password_failed')
end
return M
