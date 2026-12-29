-- SPDX-License-Identifier: MIT
-- Persistent console update policy and runtime transaction. The caller runs
-- this under the same gameblock flock as the legacy backend.
local M=require('luci.ponwrt_gameblock_matrix')
local D=require('luci.ponwrt_gameblock_dns')
local F,N,J,IP=require('nixio.fs'),require('nixio'),require('luci.jsonc'),require('luci.ip')
local R={}
local prefs='/etc/ponwrt-gameblock.json'
local state='/var/run/ponwrt-fwupdate.json'
local journal='/var/run/ponwrt-fwupdate-txn.json'
local dropname='/ponwrt-fwupdate.conf'
local conf='/var/run/ponwrt-fwupdate-dnsmasq.conf'
local pidfile='/var/run/ponwrt-fwupdate-dnsmasq.pid'
local nf='/var/run/ponwrt-fwupdate.nft'
local tablecmd='table inet ponwrt_fwupdate'
local function must(v,msg)if not v then error(msg,0)end return v end
local function exists(p)return F.lstat(p)~=nil end
local function regular(p,limit,private)
 local s=F.lstat(p)
 return s and s.type=='reg' and s.uid==0 and s.nlink==1 and s.size<=limit and
   (private and s.modedec==600 or not private and s.modedec%10%4<2 and math.floor(s.modedec/10)%10%4<2)
end
local function read(p,limit,private)
 if not exists(p)then return nil end
 must(regular(p,limit,private),'规则文件无法安全读取')
 local f=must(io.open(p,'rb'),'规则文件读取失败');local s=f:read(limit+1);f:close()
 return must(s and #s<=limit and s,'规则文件读取失败')
end
local function jsonread(p)
 local s=read(p,65536,true)
 return s and must(J.parse(s),'规则文件无效') or nil
end
local function write(p,s)
 if exists(p)then must(regular(p,65536,true),'规则文件已被外部改动')end
 local tmp=p..'.new'
 must(not exists(tmp),'存在未清理的临时规则文件')
 local f=must(io.open(tmp,'wb'),'规则文件写入失败')
 local ok=f:write(s) and f:close() and F.chmod(tmp,'600') and F.rename(tmp,p)
 if not ok then if regular(tmp,65536,true)then F.unlink(tmp)end;error('无法保存规则文件',0)end
end
local function jwrite(p,v)write(p,must(J.stringify(v),'规则文件无效'))end
local function del(p)
 if exists(p)then must(regular(p,65536,true) and F.unlink(p),'无法清理规则文件')end
end
local function cmd(argv,seconds,max)
 local args={'/usr/bin/timeout','-k','1',tostring(seconds or 6)}
 for _,v in ipairs(argv)do args[#args+1]=v end
 local out,n={},0;max=max or 65536
 local result=require('luci.sys').process.exec(args,function(s)
  if n<max then local z=s:sub(1,max-n);out[#out+1]=z;n=n+#z end
 end,function(s)
  if n<max then local z=s:sub(1,max-n);out[#out+1]=z;n=n+#z end
 end,false)
 return result.code,table.concat(out)
end
local function run(argv,t)local rc=cmd(argv,t);return rc==0 end
local function fw()
 local rc,s=cmd({'/usr/sbin/nft','list','ruleset'},6,1048576)
 return must(rc==0 and s:find('table inet fw4',1,true) and s,'防火墙状态无法读取')
end
local function actual_nft()
 local rc,s=cmd({'/usr/sbin/nft','list','table','inet','ponwrt_fwupdate'})
 if rc==0 then return s end
 -- Distinguish absent from netfilter failure.
 must(not fw():find(tablecmd,1,true),'自有屏蔽规则无法读取')
 return nil
end
local function norm(s)return(s:gsub('dstnat%s*%-%s*5','-105'):gsub('[%s;]',''))end
local function planconf(p)return M.scoped_conf(p,'dnsmasq',pidfile)end
local function owned_pid()
 if not exists(pidfile)then return nil end
 local text=read(pidfile,32,false);local pid=tonumber(text:match('^(%d+)%s*$'))
 must(pid and pid>1 and pid<2147483647,'专用 DNS PID 无效')
 local raw=F.readfile('/proc/'..pid..'/cmdline')
 if not raw or raw=='' then return nil end
 local executable,arg=raw:match('^([^%z]+)%z([^%z]+)%z')
 must(executable and executable:match('dnsmasq$') and arg=='--conf-file='..conf,'专用 DNS 进程身份已变化')
 return pid
end
local function clear_pid()
 if exists(pidfile)then must(regular(pidfile,32,false) and not owned_pid() and F.unlink(pidfile),'无法清理专用 DNS PID')end
end
local function stop_pid()
 local pid=owned_pid()
 if pid then
  must(N.kill(pid,15),'无法停止专用 DNS')
  for _=1,20 do if not owned_pid()then break end;N.nanosleep(0,100000000)end
  must(not owned_pid(),'专用 DNS 未停止')
 end
 clear_pid()
end
local function drain()
 -- Exclusive reserved translated port; no broad flush, no external DNS
 -- traffic. Both families/transports are filtered by the original dport 53
 -- AND reply source port of this resolver. Confirm that no mapping remains.
 for _,family in ipairs({'ipv4','ipv6'})do
  for _,proto in ipairs({'udp','tcp'})do
   local common={'-f',family,'-p',proto,'--orig-port-dst','53','--reply-port-src',tostring(M.port)}
   local a={'/usr/sbin/conntrack','-D'};for _,v in ipairs(common)do a[#a+1]=v end
   local rc,s=cmd(a,6)
   must(rc==0 or rc==1 and s:find('0 flow entries have been deleted',1,true),'专用 DNS 连接清理失败')
   a={'/usr/sbin/conntrack','-L'};for _,v in ipairs(common)do a[#a+1]=v end
   rc,s=cmd(a,6)
   must(rc==0 and s:find('0 flow entries have been shown',1,true),'专用 DNS 尚有连接')
  end
 end
end
local function query(port,domain,typ)
 local rc,s=cmd({'/usr/bin/dig','@127.0.0.1','-p',tostring(port),'+time=1','+tries=1','+short',domain,typ},3,4096)
 if rc~=0 then return nil end
 return s
end
local function sink(port,d)
 local a,aaaa=query(port,d,'A'),query(port,d,'AAAA')
 return a and a:match('^0%.0%.0%.0%s*$') and aaaa and aaaa:match('^::%s*$')
end
local function stable(ctx,native)
 return must(D.same(native,ctx.native_dns()),'运行中的 dnsmasq 实例发生变化，请重新预览')
end
local function restart_main(ctx,native)
 stable(ctx,native)
 must(run({'/etc/init.d/dnsmasq','restart'},12),'主 DNS 服务重启失败')
 must(D.wait_same(native,ctx.native_dns,function()N.nanosleep(0,200000000)end),'主 DNS 服务未恢复同一原生实例')
end
local function reserve_port()
 local s=fw();must(not s:find(tostring(M.port),1,true),'专用 DNS 端口与现有防火墙规则冲突')
 for _,name in ipairs({'tcp','udp','tcp6','udp6'})do
  local f=must(io.open('/proc/net/'..name,'r'),'无法检查专用 DNS 端口')
  local found=false
  for line in f:lines()do if line:match('^%s*%d+:%s+[%x]+:D131%s')then found=true;break end end
  f:close();must(not found,'专用 DNS 端口已被占用')
 end
end
local function scope_gate()
 local s=fw()
 local rc,chain=cmd({'/usr/sbin/nft','list','chain','inet','fw4','input_lan'})
 must(rc==0 and chain:find('jump accept_from_lan',1,true) and not chain:match('%f[%w]drop%f[%W]') and not chain:match('%f[%w]reject%f[%W]'),'当前 LAN 防火墙未确认允许专用 DNS')
 -- Do not compete with another local redirect / DNS DNAT.
 for line in s:gmatch('[^\n]+')do
  if not line:find(tostring(M.port),1,true)then
   must(not(line:find('dport',1,true) and line:match('%f[%d]53%f[%D]') and (line:find('redirect',1,true) or line:find('dnat',1,true))),'已存在其他 DNS 重定向规则')
  end
 end
end
local function nft_install(p)
 must(not actual_nft(),'存在其他同名规则')
 write(nf,p.nft)
 local checked=run({'/usr/sbin/nft','-c','-f',nf})
 if not checked then del(nf);error('专用 DNS 防火墙校验失败',0)end
 local applied=run({'/usr/sbin/nft','-f',nf});del(nf)
 must(applied and actual_nft() and norm(actual_nft())==norm(p.nft),'专用 DNS 防火墙未确认')
end
local function matching(plans,fn)
 for _,p in ipairs(plans)do if p and fn(p)then return p end end
end
-- Include only the known current, historical legacy, and previously
-- journaled canonical per-instance paths. Never scan arbitrary directories.
local function drops(plans,native)
 local paths,seen={},{}
 local function add(dir)
  if dir and not seen[dir]then
   must(D.valid_dir(dir),'规则目录无效')
   seen[dir]=true
   if D.safe_dir(F,dir,true)then
    local path=dir..dropname;local raw=read(path,65536,true)
    if raw then paths[#paths+1]={dir=dir,path=path,raw=raw}end
   end
  end
 end
 add(native.dir);add(D.legacy)
 for _,p in ipairs(plans)do add(p.native_dir)end
 return paths
end
local function remove(plans,ctx,native)
 -- Remove only exact owned resources, even after an interrupted transition.
 stable(ctx,native)
 local global=drops(plans,native)
 local sc=read(conf,65536,true)
 local nft=actual_nft()
 for _,g in ipairs(global)do
  must(matching(plans,function(p)return p.config.scope=='global' and p.native_dir==g.dir and p.dns==g.raw end),'全局 DNS 规则已被外部修改')
 end
 local c=sc and must(matching(plans,function(p)return p.config.scope=='devices' and planconf(p)==sc end),'专用 DNS 规则已被外部修改')
 local n=nft and must(matching(plans,function(p)return p.config.scope=='devices' and norm(p.nft)==norm(nft)end),'专用 DNS 防火墙已被外部修改')
 must(not exists(pidfile) or c,'存在非本功能的专用 DNS PID')
 if n then
  must(run({'/usr/sbin/nft','delete','table','inet','ponwrt_fwupdate'}) and not actual_nft(),'专用 DNS 防火墙无法撤销')
 end
 if c or n then
  local ok,e=pcall(drain)
  if not ok then
   if n then pcall(nft_install,n)end
   error(e,0)
  end
  stop_pid();del(conf)
 end
 local reload=false
 for _,g in ipairs(global)do
  D.safe_dir(F,g.dir)
  must(read(g.path,65536,true)==g.raw,'全局 DNS 规则已被外部修改')
  del(g.path)
  if g.dir==native.dir then reload=true end
 end
 if reload then restart_main(ctx,native)end
 if exists(nf)then
  local raw=read(nf,65536,true);must(matching(plans,function(p)return p.nft==raw end),'临时防火墙规则已被外部修改');del(nf)
 end
end
local function current(p,ctx)
 local native=ctx.native_dns()
 local global=drops(p and {p}or{},native);local sc=read(conf,65536,true);local nft=actual_nft()
 if not p or p.dns==''then return #global==0 and not sc and not nft and not exists(pidfile) end
 if p.native_dir~=native.dir then return false end
 if p.config.scope=='global'then return #global==1 and global[1].dir==p.native_dir and global[1].raw==p.dns and not sc and not nft and not exists(pidfile) and not not sink(53,p.domains[1]) end
 return #global==0 and sc==planconf(p) and nft and norm(nft)==norm(p.nft) and owned_pid() and not not sink(M.port,p.domains[1])
end
local function install(p,gate,ctx,native)
 if not p or p.dns=='' then return end
 must(gate(p.config.scope),'当前 DNS/DAE 环境不兼容')
 stable(ctx,native)
 must(p.native_dir==native.dir,'已确认规则的 dnsmasq 实例已变化')
 if p.config.scope=='global'then
  D.safe_dir(F,native.dir)
  local drop=native.dir..dropname
  must(not exists(drop),'存在其他 DNS 规则')
  write(drop,p.dns)
  must(run({'/usr/sbin/dnsmasq','--test','--conf-file='..drop}),'DNS 规则校验失败')
  restart_main(ctx,native)
  local ready=false
  for _=1,3 do if sink(53,p.domains[1])then ready=true;break end;N.nanosleep(0,200000000)end
  must(read(drop,65536,true)==p.dns and ready,'主 DNS 未返回预期的屏蔽结果')
 else
  scope_gate();reserve_port();must(not exists(conf) and not exists(pidfile) and not actual_nft(),'存在其他专用 DNS 配置')
  drain()
  write(conf,planconf(p))
  must(run({'/usr/sbin/dnsmasq','--test','--conf-file='..conf}),'专用 DNS 规则校验失败')
  must(run({'/usr/sbin/dnsmasq','--conf-file='..conf}) and owned_pid(),'专用 DNS 未启动')
  stable(ctx,native)
  must(sink(M.port,p.domains[1]),'专用 DNS 查询未返回预期结果')
  local a,b=query(53,'localhost','A'),query(M.port,'localhost','A')
  must(a and a~='' and a==b,'主 DNS 本地解析转发不可用')
  nft_install(p)
 end
end
-- Previous runtime/journal format stored only the policy and could only use
-- the fixed legacy directory. Do not modify persistent user preferences.
local function unpackplan(v)
 if not v then return nil end
 local p=M.compile(v.config or v,IP,v.config and (v.rule_version or 1) or 1)
 p.native_dir=must(D.valid_dir(v.config and v.native_dir or D.legacy),'规则目录无效')
 return p
end
local function packplan(p)
 return p and {config=p.config,native_dir=p.native_dir,rule_version=p.rule_version}or nil
end
local function loadprefs()return M.compile(jsonread(prefs) or M.defaults(),IP)end
local function loadstate()return unpackplan(jsonread(state))end
local function checks(ctx,scope)
 -- Legacy rule ownership must never be mixed with the new independent matrix.
 must(not ctx.legacy(),'请先撤销旧版 DNS 游戏屏蔽规则')
 ctx.safety(true,'dns')
 local rc,s=cmd({'/sbin/uci','-q','show','dae'})
 must(rc==0 and not s:match("%.enabled='1'"),'请先停用 DAE 自动启动及运行状态')
 if scope=='devices'then scope_gate()end
 return true
end
local function transact(next,old,ctx,persist)
 local prev=loadprefs()
 must(not exists(journal),'上次操作尚待恢复')
 local native=ctx.native_dns();next.native_dir=native.dir
 must(current(old,ctx),'当前规则状态已变化，请恢复后再试')
 local gate=function(scope)return checks(ctx,scope)end
 if next.dns~=''then gate(next.config.scope)end
 jwrite(journal,{previous=packplan(old),next=packplan(next)})
 local ok,err=pcall(function()
  local plans={};if old then plans[1]=old end;plans[#plans+1]=next
  remove(plans,ctx,native);install(next,gate,ctx,native)
  if next.dns~=''then jwrite(state,packplan(next))else del(state)end
  if persist then jwrite(prefs,next.config)end
  del(journal)
 end)
 if not ok then
  local recovered=pcall(function()
   local plans={next};if old then plans[#plans+1]=old end
   local now=ctx.native_dns();remove(plans,ctx,now);install(old,gate,ctx,now)
   if old then jwrite(state,packplan(old))else del(state)end
   -- previous prefs not written until the successful last stage; if the
   -- final journal unlink alone failed, restore the exact previous snapshot.
   if persist then jwrite(prefs,prev.config)end
   del(journal)
  end)
  error(tostring(err)..(recovered and '；已恢复上次规则' or '；请恢复规则状态'),0)
 end
 return true
end
function R.call(action,params,ctx)
 local cfg=loadprefs();local old=loadstate()
 local gate=function(scope)return checks(ctx,scope)end
 if action=='matrix_status'then
  local good,reason=pcall(gate,cfg.config.scope)
  local scopeok=pcall(gate,'devices')
  local observed,active=pcall(current,old,ctx)
  return {ok=true,config=cfg.config,domains=cfg.domains,count=cfg.count,allow=cfg.allow,builtin=cfg.builtin,compatible=good,reason=not good and tostring(reason)or nil,
   active=not not(old and observed and active),rules_need_refresh=old and old.rule_version<2 or false,recovery=exists(journal) or not observed or not active,legacy=ctx.legacy(),devices=ctx.devices(),scope_available=scopeok}
 elseif action=='matrix_suggest'then
  return {ok=true,domains=M.suggest(params.profile,params.level,ctx.catalog),tests=M.presets[params.profile].tests}
 elseif action=='matrix_preview'or action=='matrix_apply'then
  local req=must(J.parse(params.request),'无效规则')
  must(type(req)=='table' and type(req.config)=='table' and req.config.revision==cfg.config.revision,'页面配置已变化，请刷新')
  for k in pairs(req)do must(k=='config'or k=='confirmed','无效规则字段')end
  local next=M.compile(req.config,IP)
  if action=='matrix_preview'then
   return {ok=true,domains=next.domains,allow=next.allow,nft=next.config.scope=='devices' and next.nft or nil,scope=next.config.scope,count=next.count}
  end
  must(req.confirmed==true,'请确认应用范围')
  local function same(a,b)if #a~=#b then return false end;for i,v in ipairs(a)do if v~=b[i]then return false end end;return true end
  local sameScope=cfg.config.scope==next.config.scope and same(cfg.config.devices,next.config.devices) and same(cfg.config.allow,next.config.allow)
  -- Server derives approval from explicit past confirmation, never trusts
  -- client-supplied approval. Scope/strength/domain edits invalidate old
  -- disabled-row approvals until the next explicitly confirmed enable.
  for i,r in ipairs(next.config.rows)do
   local prior=cfg.config.rows[i]
   r.approved=r.enabled or (sameScope and prior.approved and prior.level==r.level and same(prior.domains,r.domains))
  end
  next.config.revision=cfg.config.revision+1
  transact(next,old,ctx,true);return {ok=true}
 elseif action=='matrix_boot'then
  if not exists(prefs)or cfg.dns==''then return {ok=true}end
  must(not old,'规则已应用')
  transact(cfg,nil,ctx,false);return {ok=true}
 elseif action=='matrix_recover'then
  local failed=jsonread(journal);local plans={}
  if old then plans[#plans+1]=old end
  local native=ctx.native_dns()
  -- Persistent preferences alone are not proof of ownership; only the
  -- runtime state and transaction journal bind a policy to a directory.
  if failed then
   if failed.previous then plans[#plans+1]=unpackplan(failed.previous)end
   if failed.next then plans[#plans+1]=unpackplan(failed.next)end
  end
  remove(plans,ctx,native);del(state);del(journal)
  -- Recovery is deliberately pass-through. The saved configuration remains
  -- visible; explicit "应用已保存规则" or next boot can restore it.
  return {ok=true}
 elseif action=='matrix_verify'then
  local row;for _,r in ipairs(cfg.config.rows)do if r.profile==params.profile then row=r end end
  must(row,'无效游戏平台')
  if not old or not current(old,ctx)or not row.enabled then return {ok=true,active=false,blocked=0,tested=0}end
  local port=old.config.scope=='devices'and M.port or 53;local tested,blocked=0,0;local allowed={}
  for _,d in ipairs(row.domains)do
   local effective=false;for _,v in ipairs(old.domains)do if d==v then effective=true;break end end
   if effective and tested<3 then tested=tested+1;if sink(port,d)then blocked=blocked+1 end end
  end
  local probes={}
  for _,d in ipairs(M.presets[params.profile].tests)do
   if #probes==2 then break end
   local a=query(port,d,'A');probes[#probes+1]={domain=d,resolved=not not(a and a:match('%d+%.%d+%.%d+%.%d+') and not a:find('0.0.0.0',1,true))}
  end
  return {ok=true,active=true,blocked=blocked,tested=tested,connectivity=probes,scope=old.config.scope}
 end
 error('Unknown operation',0)
end
return R
