#!/usr/bin/lua5.1
-- Separate, short-lived rpcd UCI transaction. Never commits a browser session's
-- outstanding edits or accepts a path, section name or raw command. Basic WAN
-- credentials are processed only through fixed UCI fields and never returned.
local J,F,U,P=require('luci.jsonc'),require('nixio.fs'),require('ubus'),require('luci.ponwrt_wanplan')
local dir='/var/run/ponwrt-wanvlan'; local file=dir..'/active'; local preview_file=dir..'/basic-preview'
local function need(v,m) if not v then error(m,0) end return v end
local function rpc(c,obj,fn,args)
 local rv,err=c:call(obj,fn,args or {})
 need(not err,'rpc_'..fn);return rv or {}
end
local function uptime() return math.floor(tonumber((F.readfile('/proc/uptime') or ''):match('^[%d.]+')) or 0) end
local function secret32(x) return type(x)=='string' and #x==32 and x:match('^%x+$') end
local function secure(p,type_,mode)
 local s=F.lstat(p);return s and s.uid==0 and s.type==type_ and s.modedec==mode and (type_~='reg' or (s.nlink==1 and s.size<=1024))
end
local function state()
 if not F.lstat(dir) then return nil end
 need(secure(dir,'dir',700),'state');if not F.lstat(file) then return nil end
 need(secure(file,'reg',600),'state')
 local s=J.parse(F.readfile(file) or '')
 need(s and secret32(s.sid) and secret32(s.token) and type(s.until_)=='number','state')
 if s.until_<=uptime() then F.unlink(file);return nil end
 return s
end
local function save(s)
 if not F.lstat(dir) then need(F.mkdir(dir,'700'),'state') end
 need(secure(dir,'dir',700) and not F.lstat(file),'state')
 -- Private root-owned directory and process-wide lock from rpcd entrypoint.
 local f=need(io.open(file,'w'),'state')
 need(f:write(J.stringify(s)) and f:close() and secure(file,'reg',600),'state')
end
local function random32() local x=(F.readfile('/proc/sys/kernel/random/uuid') or ''):gsub('[%s%-]','');need(secret32(x),'token');return x end
local function read_preview()
 if not F.lstat(dir) then return nil end
 need(secure(dir,'dir',700),'state');if not F.lstat(preview_file) then return nil end
 need(secure(preview_file,'reg',600),'state');local s=J.parse(F.readfile(preview_file) or '')
 need(s and secret32(s.token) and type(s.digest)=='string' and #s.digest==64 and s.digest:match('^%x+$') and type(s.until_)=='number','state')
 if s.until_<=uptime() then F.unlink(preview_file);return nil end;return s
end
local function save_preview(s)
 if not F.lstat(dir) then need(F.mkdir(dir,'700'),'state') end
 need(secure(dir,'dir',700),'state');if F.lstat(preview_file) then need(secure(preview_file,'reg',600),'state');need(F.unlink(preview_file),'state') end
 local f=need(io.open(preview_file,'w'),'state');need(f:write(J.stringify(s)) and f:close() and secure(preview_file,'reg',600),'state')
end
local function line_info()
 local c=require('uci').cursor();local mode,found
 need(c:foreach('pon','xpon',function(s) if s.device=='pon0' then need(not found,'line');found=true;mode=s.mode or '' end end),'line')
 need(found and (mode=='' or mode=='gpon' or mode=='xgpon' or mode=='xgspon' or mode=='epon-1g' or mode=='epon-10g-1g' or mode=='epon-10g-10g'),'line');return mode
end
local function inventory(c)
 need(F.stat('/sys/class/net/pon0','type')=='dir','no_pon')
 local a=rpc(c,'network.interface.lan','status')
 need(a.up==true and a.l3_device=='br-lan','lan')
 local cur=require('uci').cursor()
 local dirty=cur:changes('network')
 need(dirty~=nil and not next(dirty),'pending')
 local sections={}
 need(cur:foreach('network',nil,function(s) sections[#sections+1]=s end),'wan')
 return sections
end
-- Restrict Basic bridge choices to actual board-declared physical LAN ports.
-- USB/tunnel/virtual devices and user-defined VLAN/bridge members are excluded.
local function bridge_inventory(c)
 local rows=inventory(c);local cur=require('uci').cursor();local fw={}
 local dirty=cur:changes('firewall');need(dirty~=nil and not next(dirty),'pending')
 need(cur:foreach('firewall',nil,function(s)fw[#fw+1]=s end),'bridge_firewall')
 local raw=F.readfile('/etc/board.json') or '';need(#raw>0 and #raw<=65536,'bridge_board')
 local board=J.parse(raw);local lan=type(board)=='table' and type(board.network)=='table' and board.network.lan;need(type(lan)=='table','bridge_board')
 local names=lan.ports or lan.device;local ports={}
 if type(names)=='string' then local a={} for n in names:gmatch('%S+') do a[#a+1]=n end names=a end
 need(type(names)=='table' and #names>=2 and #names<=16,'bridge_management')
 for _,n in ipairs(names) do
  if type(n)=='string' and #n<=15 and n:match('^[a-zA-Z][a-zA-Z0-9_-]*$') and n~='pon0' and n~='lo' and n~='br-lan' then
   local path='/sys/class/net/'..n;local link=F.readlink(path)
   if type(link)=='string' and not link:find('/virtual/net/',1,true) and F.stat(path,'type')=='dir' and (F.readfile(path..'/type') or ''):match('^1%s*$') then
    ports[n]={member=F.stat('/sys/class/net/br-lan/brif/'..n)~=nil,carrier=(F.readfile(path..'/carrier') or ''):match('^1%s*$')~=nil}
   end
  end
 end
 local entries=need(F.dir('/sys/class/net'),'bridge_board');for n in entries do if n:match('^pon0%.') then ports._tagged_runtime=true end end
 return rows,ports,fw
end
local function plan(c,v) return P.plan(inventory(c),v,function(n) return F.stat('/sys/class/net/'..n)~=nil end) end
local function current(c)
 local s=inventory(c);local want
 for _,r in ipairs(s) do if r['.type']=='interface' and r['.name']=='wan' then
  want=r.device=='pon0' and '' or (r.device or ''):match('^pon0%.(%d+)$');break end end
 need(want~=nil,'wan');return P.plan(s,want,function(n) return F.stat('/sys/class/net/'..n)~=nil end)
end
-- Independent read-only port telemetry. A broken/absent UCI or netifd
-- management interface must not hide actual board port counters.
local function switch_inventory(c)
 local model=require('luci.ponwrt_switch')
 local board=F.readfile('/etc/board.json') or ''
 local b=#board<=65536 and #board>0 and J.parse(board) or nil
 local ports,known=model.inventory(b,F)
 local rows,dirty,active={},true,false
 pcall(function()
  local cur=require('uci').cursor()
  if cur:foreach('network',nil,function(s)rows[#rows+1]=s end) then
   local changes=cur:changes('network');dirty=type(changes)~='table' or next(changes)~=nil
  end
 end)
 local ok,n=pcall(rpc,c,'network.interface.lan','status')
 active=ok and n.up==true and n.l3_device=='br-lan'
 local run=model.runtime(F)
 local time=tonumber((F.readfile('/proc/uptime') or ''):match('^[%d.]+'))
 return model,rows,ports,run,active,dirty,known,time
end
-- The Switch page opts in to the optical snapshot. Terminal rate sampling
-- keeps using switch_status with no arguments and never runs this command.
local function switch_optical(model,ports)
 for _,p in ipairs(ports) do if p.role=='pon' and p.name=='pon0' then
  local info={state='unknown'}
  local f=io.popen('/usr/bin/timeout 2 /usr/sbin/ponctl --device pon0 status --json 2>/dev/null','r')
  if f then
   local s=f:read(32769) or '';f:close()
   if #s>0 and #s<=32768 then local ok,d=pcall(J.parse,s);if ok then info=model.optical(d) end end
  end
  p.optical=info
 end end
end
local function switch_plan(c,a)
 local m,rows,ports,run,active,dirty,known=switch_inventory(c)
 need(known,'switch_board')
 local p=m.plan(rows,ports,run,active,dirty,a)
 local sig=need(require('luci.ponwrt_wan_digest').sha256(m.snapshot(rows,p,run,ports)),'digest')
 return p,sig
end
local defs={registration_status=true,registration_save=true,switch_status=true,switch_preview=true,switch_apply=true,status=true,preview=true,apply=true,confirm=true,rollback=true,basic_status=true,dial_status=true,basic_preview=true,basic_apply=true,bridge_status=true,bridge_preview=true,bridge_apply=true}
local params={
 registration_status={},registration_save={optical_mode=true,serial=true,registration=true,loid=true,loid_password=true},
 switch_status={include_optical=true},status={},basic_status={},bridge_status={},dial_status={},
 switch_preview={igmp=true,stp=true},switch_apply={igmp=true,stp=true,expect=true},
 bridge_preview={kind=true,port=true,vid=true},bridge_apply={kind=true,port=true,vid=true,expect=true},
 basic_preview={line=true,vid=true,proto=true,ipv6=true,delegate=true,account=true,username=true,password=true},
 basic_apply={line=true,vid=true,proto=true,ipv6=true,delegate=true,account=true,username=true,password=true,expect=true},
 preview={vid=true},apply={vid=true,expect=true},confirm={token=true},rollback={token=true}
}
local function registration_rows(cur)
 local rows={};need(cur:foreach('pon',nil,function(s)rows[#rows+1]=s end),'registration_config');return rows
end
local function registration_capable()
 for _,name in ipairs({'pon-auth-mode-control-v1','pon-auth-mode-daemon-v1'}) do
  local p='/usr/share/ponwrt/'..name;local s=F.lstat(p)
  if not s or s.uid~=0 or s.type~='reg' or s.nlink~=1 or s.modedec~=644 or F.readfile(p)~='1\n' then return false end
 end
 return true
end
local function registration_pending()
 local p=dir..'/registration-reboot'
 if not F.lstat(p) then return false end
 need(secure(dir,'dir',700) and secure(p,'reg',600),'state')
 return true
end
local function registration_save(a)
 local model=require('luci.ponwrt_registration')
 local UC=require('uci');local cur=UC.cursor()
 local dirty=cur:changes('pon');need(type(dirty)=='table' and not next(dirty),'pending')
 local rows=registration_rows(cur);local capable=registration_capable();local cap=model.capabilities(F);local plan=model.plan(rows,a,capable,cap)
 if #plan==0 then local s=model.status(rows,capable,cap);s.reboot_required=registration_pending();s.changed=false;return s end
 if not F.lstat(dir) then need(F.mkdir(dir,'700'),'state') end
 need(secure(dir,'dir',700),'state')
 -- No service restart here. Changes take effect on the next explicit reboot.
 -- Separate savedir avoids staging in a browser or another UCI session.
 local work=dir..'/registration-'..random32();need(F.mkdir(work,'700'),'state')
 local had=registration_pending();local marker=dir..'/registration-reboot';local commit_started=false
 local ok,res=pcall(function()
  local private=UC.cursor('/etc/config',work)
  local before=registration_rows(private)
  local p2=model.plan(before,a,capable,model.capabilities(F))
  need(J.stringify(p2)==J.stringify(plan),'stale')
  for _,v in ipairs(plan) do
   if v[3]=='' and (v[1]=='line0' and v[2]=='mode' or v[1]=='line0_omci' and v[2]=='auth_mode') then need(private:delete('pon',v[1],v[2]),'registration_save')
   else need(private:set('pon',v[1],v[2],v[3]),'registration_save') end
  end
  if not had then
   local f=need(io.open(marker,'w'),'state');need(f:write('1') and f:close() and secure(marker,'reg',600),'state')
  end
  need(private:save('pon'),'registration_save');commit_started=true
  need(private:commit('pon'),'registration_save')
  local after=UC.cursor();for _,v in ipairs(plan) do need((after:get('pon',v[1],v[2]) or '')==v[3],'registration_save') end
  local s=model.status(registration_rows(after),capable,cap);s.reboot_required=true;s.changed=true;return s
 end)
 -- Savedir contains only the fixed UCI package name. Never recursive removal.
 F.unlink(work..'/pon');F.rmdir(work)
 if not ok then if not had and not commit_started then F.unlink(marker) end;error(res,0) end
 return res
end
local function main(m,a)
 need(defs[m],'method');need(type(a)=='table','invalid')
 -- uhttpd-mod-ubus appends the authenticated session id. Native rpcd ACLs
 -- authorize the request; this transport metadata is never used as a token.
 if a.ubus_rpc_session~=nil then need(secret32(a.ubus_rpc_session),'invalid');a.ubus_rpc_session=nil end
 for k in pairs(a) do need(params[m][k],'invalid') end
 local c=need(U.connect(),'rpc')
 -- Telemetry remains independent of a trial or invalid Basic configuration.
 -- Direct native status, no logread, no credentials, no UCI/runtime writes.
 if m=='dial_status' then
  local rows={};local cur=require('uci').cursor()
  need(cur:foreach('network',nil,function(s) rows[#rows+1]=s end),'wan')
  local ok,s=pcall(rpc,c,'network.interface.wan','status')
  return require('luci.ponwrt_basic_wan').dial_status(rows,ok and s or nil)
 end
 local st=state()
 if m=='registration_status' or m=='registration_save' then
  need(F.stat('/sys/class/net/pon0','type')=='dir','no_pon')
  if m=='registration_save' then need(not st,'pending');inventory(c);return registration_save(a) end
  local cur=require('uci').cursor();local model=require('luci.ponwrt_registration');local s=model.status(registration_rows(cur),registration_capable(),model.capabilities(F));s.reboot_required=registration_pending();s.pending=st~=nil;return s
 end
 if m=='switch_status' then
  need(a.include_optical==nil or a.include_optical=='1','invalid')
  local model,rows,ports,run,active,dirty,known,time=switch_inventory(c)
  if a.include_optical=='1' then switch_optical(model,ports) end
  local config=model.status(rows,ports,run,active,dirty)
  if not known then config.editable=false;config.reason='switch_board' end
  if st then config.editable=false;config.reason='pending' end
  local boot=(F.readfile('/proc/sys/kernel/random/boot_id') or ''):match('^([%da-f-]+)');if not boot or #boot~=36 then boot=nil end
  return {ok=true,ports=ports,known=known,sampled=time,boot_id=boot,config=config,pending=st~=nil,remaining=st and st.until_-uptime() or nil}
 end
 if m=='status' or m=='basic_status' or m=='bridge_status' then
  if st then return {ok=true,pending=true,remaining=st.until_-uptime()} end
  if m=='bridge_status' then local rows,ports,fw=bridge_inventory(c);return require('luci.ponwrt_basic_bridge').status(rows,function(n)return F.stat('/sys/class/net/'..n)~=nil end,ports,fw,line_info()) end
  if m=='basic_status' then return require('luci.ponwrt_basic_wan').status(inventory(c),function(n)return F.stat('/sys/class/net/'..n)~=nil end,line_info()) end
  local p=current(c);return {ok=true,device=p.old,proto=p.proto,vid=p.vid}
 end
 if m=='confirm' or m=='rollback' then
  need(st and secret32(a.token) and a.token==st.token,'expired')
  rpc(c,'uci',m,{ubus_rpc_session=st.sid})
  F.unlink(file);pcall(rpc,c,'session','destroy',{ubus_rpc_session=st.sid});return {ok=true}
 end
 need(not st,'pending')
 local p,sig,basic,bridge,switch
 local function kdev(n)return F.stat('/sys/class/net/'..n)~=nil end
 if m=='switch_preview' or m=='switch_apply' then
  switch=true;p,sig=switch_plan(c,a)
  if m=='switch_preview' then
   if not p.change then return {ok=true,plan=p.summary} end
   local token=random32();save_preview({token=token,digest=sig,until_=uptime()+120});return {ok=true,plan=p.summary,expect=token}
  end
  local prev=read_preview();need(p.change and prev and secret32(a.expect) and a.expect==prev.token and sig==prev.digest,'stale');need(F.unlink(preview_file),'state')
 elseif m=='bridge_preview' or m=='bridge_apply' then
  bridge=require('luci.ponwrt_basic_bridge');local rows,ports,fw=bridge_inventory(c);local mode=line_info();p=bridge.plan(rows,a,kdev,ports,fw,mode)
  local digest=require('luci.ponwrt_wan_digest').sha256;sig=need(digest(bridge.snapshot(rows,fw,p,mode)),'digest')
  if m=='bridge_preview' then local token=random32();save_preview({token=token,digest=sig,until_=uptime()+120});return {ok=true,plan=p.summary,expect=token} end
  local prev=read_preview();need(prev and secret32(a.expect) and a.expect==prev.token and sig==prev.digest,'stale');need(F.unlink(preview_file),'state')
 elseif m=='basic_preview' or m=='basic_apply' then
  basic=require('luci.ponwrt_basic_wan');local rows=inventory(c);local mode=line_info();p=basic.plan(rows,a,kdev,mode)
  local digest=require('luci.ponwrt_wan_digest').sha256;sig=need(digest(basic.snapshot(rows,p,mode)),'digest')
  if m=='basic_preview' then local token=random32();save_preview({token=token,digest=sig,until_=uptime()+120});return {ok=true,plan=p.summary,expect=token} end
  local prev=read_preview();need(p.change and prev and secret32(a.expect) and a.expect==prev.token and sig==prev.digest,'stale');need(F.unlink(preview_file),'state')
 else
  p=plan(c,a.vid);sig=P.signature(p)
  if m=='preview' then return {ok=true,plan=p,expect=sig} end
  need(p.change and a.expect==sig,'stale')
 end
 local random=random32()
 local sid=rpc(c,'session','create',{timeout=135}).ubus_rpc_session
 need(secret32(sid) and sid~=string.rep('0',32),'session')
 local armed=false
 local ok,res=pcall(function()
  need(secret32(random),'token')
  rpc(c,'session','grant',{ubus_rpc_session=sid,scope='uci',objects={{'network','read'},{'network','write'}}})
  -- Verify distinct savedir: newly created session must have zero deltas.
  local d=rpc(c,'uci','changes',{ubus_rpc_session=sid}).changes
  need(type(d)=='table' and not next(d),'pending')
  if switch then
   rpc(c,'uci','set',{ubus_rpc_session=sid,config='network',section=p.section,values=p.values})
   local final,final_sig=switch_plan(c,a)
   need(final.change and final_sig==sig,'stale')
  elseif bridge then
   for _,add in ipairs(p.adds) do local r=rpc(c,'uci','add',{ubus_rpc_session=sid,config='network',type=add.type,name=add.name,values=add.values});need(r.section==add.name,'collision') end
   for section,values in pairs(p.sets) do rpc(c,'uci','set',{ubus_rpc_session=sid,config='network',section=section,values=values}) end
   for _,d in ipairs(p.deletes) do rpc(c,'uci','delete',{ubus_rpc_session=sid,config='network',section=d.section,options=d.options}) end
   local rows,ports,fw=bridge_inventory(c);local mode=line_info();local final=bridge.plan(rows,a,kdev,ports,fw,mode)
   need(require('luci.ponwrt_wan_digest').sha256(bridge.snapshot(rows,fw,final,mode))==sig,'stale')
  elseif basic then
   for _,add in ipairs(p.adds) do local r=rpc(c,'uci','add',{ubus_rpc_session=sid,config='network',type=add.type,name=add.name,values=add.values});need(r.section==add.name,'collision') end
   for section,values in pairs(p.sets) do rpc(c,'uci','set',{ubus_rpc_session=sid,config='network',section=section,values=values}) end
   local rows=inventory(c);local mode=line_info();local final=basic.plan(rows,a,kdev,mode)
   need(require('luci.ponwrt_wan_digest').sha256(basic.snapshot(rows,final,mode))==sig,'stale')
  else
   if p.create then
    local r=rpc(c,'uci','add',{ubus_rpc_session=sid,config='network',type='device',name=p.section,values={name=p.target,type='8021q',ifname='pon0',vid=p.vid}});need(r.section==p.section,'collision')
   end
   for _,section in ipairs(p.wan6 and {'wan','wan6'} or {'wan'}) do rpc(c,'uci','set',{ubus_rpc_session=sid,config='network',section=section,values={device=p.target}}) end
   need(P.signature(plan(c,a.vid))==sig,'stale')
  end
  save({sid=sid,token=random,until_=uptime()+90})
  rpc(c,'uci','apply',{ubus_rpc_session=sid,timeout=90,rollback=true})
  armed=true
  return {ok=true,token=random,seconds=90}
 end)
 if not ok then
  if not armed then
   pcall(function() local s=state();if s and s.sid==sid then F.unlink(file) end end)
   pcall(rpc,c,'session','destroy',{ubus_rpc_session=sid})
  end
  error(res,0)
 end
 return res
end
local input=io.read(2049) or ''
local ok,r=pcall(function() need(#input<=2048,'invalid');local args=input=='' and {} or J.parse(input);need(type(args)=='table','invalid');return main(arg[1],args) end)
local code=not ok and tostring(r) or ''
print(J.stringify(ok and r or {ok=false,error=code:match('^[%w_]+$') and code or 'internal'}))
