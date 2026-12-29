-- SPDX-License-Identifier: MIT
-- Pure, deny-by-default planner for ordinary ZeroTier task transactions.
-- No daemon, filesystem, shell or UCI access here: the adapter supplies actual
-- committed configs, verified joined device identity and kernel inventory.
local M={}
local function need(v,m)if not v then error(m,0) end return v end
local function copy(x)if type(x)~='table' then return x end local y={} for k,v in pairs(x) do y[k]=copy(v) end return y end
local function on(x,missing)return x==nil and missing or x=='1' or x==true or x=='true' or x=='yes' or x=='on' end
local function id(v)return type(v)=='string' and #v==16 and v:match('^[0-9a-fA-F]+$') and v:lower() or nil end
local function sid(v)return type(v)=='string' and #v<=64 and v:match('^[%w_]+$') and v or nil end
local function device(v)return type(v)=='string' and #v>=3 and #v<=15 and v:match('^zt[%w]+$') and v or nil end
local function alias(v)
 if type(v)~='string' or #v>15 or not v:match('^[A-Za-z][A-Za-z0-9_]*$') then return nil end
 local x=v:lower();if x=='lo' or x=='loopback' or x:match('^wan') or x:match('^wwan') or x:match('^pon') or x:match('^lan') or x:match('^guest') or x:match('^br_') or x:match('^cellular') then return nil end
 return v
end
local function rname(s)return s and s['.name'] end
local function named(rows,n)for _,r in ipairs(rows or {})do if rname(r)==n then return r end end end
local function networks(d,nwid)
 local found
 for _,r in ipairs(d.zerotier or {})do if r['.type']=='network' and id(r.id)==nwid then need(not found,'duplicate_network');found=r end end
 return found
end
local function record(d,nwid)
 local found
 for _,r in ipairs(d.ponwrt_zt or {})do
  if r['.type']=='binding' and id(r.id)==nwid then need(not found and rname(r)=='z_'..nwid and alias(r.interface) and (r.dns=='0' or r.dns=='1') and (not r.bound_device or device(r.bound_device)) and (not r.dns_owner or r.bound_device and sid(r.dns_owner)) and (not r.adopted or r.adopted=='1'),'bad_owner');found=r end
 end
 return found
end
local function safe_net(n)return n and not on(n.allow_default) and not on(n.allow_global) and not on(n.allow_dns) and not on(n.fw_allow_input) and not on(n.fw_allow_forward) and not on(n.fw_allow_masq) end
local function arr(x)if x==nil or x=='' then return {} end if type(x)=='table' then return x end return {x} end
local function same(a,b)
 if type(a)~=type(b)then return false end;if type(a)~='table' then return a==b end
 for k,v in pairs(a)do if not same(v,b[k])then return false end end;for k in pairs(b)do if a[k]==nil then return false end end;return true
end
local function matches(v,n,dev)
 for _,t in ipairs(arr(v))do if type(t)=='string' then for item in t:gmatch('%S+')do if item==n or item=='@'..n or dev and (item==dev or item=='@'..dev)then return true end end end end;return false
end
local function row_ref(row,n,dev)
 for k,v in pairs(row)do if k:sub(1,1)~='.' and matches(v,n,dev)then return true end end;return false
end
local function left_refs(d,n,dev,own)
 -- No automatic attachment to a pre-existing firewall zone or DHCP server;
 -- do not remove a device relied on by other configured interfaces.
 for _,r in ipairs(d.network or {})do if rname(r)~=own and row_ref(r,n,dev)then return true end end
 for _,r in ipairs(d.firewall or {})do if row_ref(r,n,dev)then return true end end
 for _,r in ipairs(d.dhcp or {})do if r['.type']~='dnsmasq' and row_ref(r,n,dev)then return true end end
 return false
end
local function assert_alias(d,n,nwid,old)
 need(alias(n),'bad_interface')
 local existing=named(d.network,n)
 if existing and not(old and old.interface==n and existing.ponwrt_zt_owner==nwid)then need(false,'interface_conflict')end
 need(not(d.kernel and d.kernel[n]) or existing and existing.ponwrt_zt_owner==nwid,'interface_conflict')
 for _,r in ipairs(d.ponwrt_zt)do if r['.type']=='binding' and r.id~=nwid and r.interface==n then need(false,'interface_conflict')end end
 need(not left_refs(d,n,nil,existing and rname(existing) or nil),'interface_referenced')
end
local function own_interface(d,rec,nwid)
 if not rec.bound_device or rec.bound_device=='' then return nil end
 need(alias(rec.interface) and device(rec.bound_device),'bad_owner')
 local r=named(d.network,rec.interface)
 if not r then return nil end
 need(r['.type']=='interface' and r.proto=='none' and r.device==rec.bound_device and r.ponwrt_zt_owner==nwid,'managed_modified')
 for k in pairs(r)do need(k:sub(1,1)=='.' or k=='proto' or k=='device' or k=='ponwrt_zt_owner','managed_modified')end
 return r
end
local function exact(v,dev)
 if type(v)=='table' then return #v==1 and v[1]==dev end
 return v==dev
end
local function native(r,dev)
 return dev~=nil and r and r['.type']=='interface' and (r.proto=='none' or r.proto==nil or r.proto=='') and
  (exact(r.device,dev) or exact(r.ifname,dev)) and
  (not r.device or exact(r.device,dev)) and (not r.ifname or exact(r.ifname,dev))
end
local function runtime_matches(st,dev)
 return st and st.up==true and st.proto=='none' and
  (st.device==dev or st.l3_device==dev) and (not st.device or st.device==dev) and
  (not st.l3_device or st.l3_device==dev)
end
M.runtime_matches=runtime_matches
function M.candidates(d,nwid)
 local l=d.live and d.live[nwid];local out={}
 if not(l and l.status=='OK' and l.safe and device(l.device)) then return out end
 for _,r in ipairs(d.network or {}) do
  local name=rname(r)
  if alias(name) and native(r,l.device) and (not r.ponwrt_zt_owner or r.ponwrt_zt_owner==nwid) then
   local usable=true
   for _,b in ipairs(d.ponwrt_zt or {}) do if b['.type']=='binding' and b.id~=nwid and b.interface==name then usable=false end end
   -- Old implicit-protocol and legacy ifname bindings must be confirmed by
   -- netifd, rather than guessed from an incomplete UCI section.
   if usable and (r.ponwrt_zt_owner==nwid or runtime_matches(d.netifd and d.netifd[name],l.device)) then out[#out+1]=name end
  end
 end
 table.sort(out);return out
end
M.native=native
local function resolved(d,token,dev,n)
 if token==dev or token==n then return true end
 local r=named(d.network,token);return dev~=nil and native(r,dev) or false
end
local function dns_scope(d,n,dev)
 local instances={};for _,r in ipairs(d.dhcp or {})do if r['.type']=='dnsmasq' then instances[#instances+1]=r end end
 if #instances~=1 then return {code='dns_multiple'} end
 local cfg=instances[1];if not sid(rname(cfg))then return {code='dns_custom'}end
 if cfg.port=='0' then return {code='dns_disabled',sid=rname(cfg)} end
 -- dnsmasq init uses config_list_foreach (and resolves logical interfaces).
 -- Unknown scalar/malformed lists and fixed listen addresses remain native.
 for _,k in ipairs({'interface','notinterface','listen_address'})do if cfg[k]~=nil and type(cfg[k])~='table' then return {code='dns_custom',sid=rname(cfg)}end end
 if #arr(cfg.listen_address)>0 then return {code='dns_custom',sid=rname(cfg)}end
 for _,t in ipairs(arr(cfg.notinterface))do
  if type(t)~='string' or t:find('[*?%[%]]') then return {code='dns_custom',sid=rname(cfg)}end
  if resolved(d,t,dev,n)then return {code='dns_excluded',sid=rname(cfg)}end
 end
 local values=arr(cfg.interface)
 if #values==0 then return {code=on(cfg.localservice,false) and 'dns_default' or 'dns_default_unsafe',sid=rname(cfg)}end
 for _,t in ipairs(values)do
  if type(t)~='string' or t:find('[*?%[%]]') then return {code='dns_custom',sid=rname(cfg)}end
 end
 for _,t in ipairs(values)do if resolved(d,t,dev,n)then return {code='dns_included',sid=rname(cfg)}end end
 return {code='dns_whitelist',sid=rname(cfg)}
end
M.dns_scope=dns_scope
local function canon(x)
 if x==nil then return 'N' elseif type(x)=='boolean' then return x and 'T' or 'F' elseif type(x)=='number' or type(x)=='string' then local v=tostring(x);return type(x):sub(1,1)..#v..':'..v end
 need(type(x)=='table','bad_state');local keys={}for k in pairs(x)do keys[#keys+1]=k end;table.sort(keys,function(a,b)return tostring(a)<tostring(b)end)
 local o={'{'};for _,k in ipairs(keys)do o[#o+1]=canon(k);o[#o+1]=canon(x[k])end;o[#o+1]='}';return table.concat(o)
end
M.canonical=canon
function M.plan(input,req)
 need(type(req)=='table','invalid');for k in pairs(req)do need(k=='action' or k=='id' or k=='interface' or k=='dns','invalid')end
 need(req.dns==nil or type(req.dns)=='boolean','invalid');local nwid=need(id(req.id),'bad_network_id');local action=need(({add=true,configure=true,join=true,bind=true,leave=true,delete=true,orphan_cleanup=true})[req.action],'invalid') and req.action
 local d=copy(input);local ops,summary,verify={},{ },nil
 local function add(conf,name,t,values)
  need(not named(d[conf],name),'interface_conflict')
  local r=copy(values);r['.name']=name;r['.type']=t;d[conf][#d[conf]+1]=r
  ops[#ops+1]={op='add',config=conf,section=name,type=t,values=copy(values)};return r
 end
 local function set(conf,r,values)
  local diff={}for k,v in pairs(values)do if not same(r[k],v)then r[k]=copy(v);diff[k]=copy(v)end end
  if next(diff)then ops[#ops+1]={op='set',config=conf,section=rname(r),values=diff}end
 end
 local function delopt(conf,r,k)
  if r[k]~=nil then r[k]=nil;ops[#ops+1]={op='delopt',config=conf,section=rname(r),option=k}end
 end
 local function del(conf,r)
  for i,x in ipairs(d[conf])do if x==r then table.remove(d[conf],i);break end end
  ops[#ops+1]={op='delete',config=conf,section=rname(r)}
 end
 local n=networks(d,nwid);local rec=record(d,nwid)
 local global=named(d.zerotier,'global')
 need(global and global['.type']=='zerotier','bad_config')
 local function remove_owned_dns(r)
  if not r.dns_owner or r.dns_owner=='' then return end
  need(sid(r.dns_owner),'bad_owner');local cfg=named(d.dhcp,r.dns_owner)
  if cfg then
   need(cfg['.type']=='dnsmasq','managed_modified')
   if cfg.interface~=nil then
    need(type(cfg.interface)=='table','managed_modified');local left,count={},0
    for _,v in ipairs(cfg.interface)do if v==r.interface then count=count+1 else left[#left+1]=v end end
    need(count<=1,'managed_modified')
    if count==1 then
     -- Never turn a formerly explicit allowlist into default-all, even if
     -- someone removed its other filters in Professional mode.
     need(#left>0,'dns_last_interface');set('dhcp',cfg,{interface=left});summary[#summary+1]='从 dnsmasq 明确监听列表移除本功能添加的 '..r.interface
    end
   end
  end
  delopt('ponwrt_zt',r,'dns_owner')
 end
 local function unbind(r)
  local owned=not r.adopted and own_interface(d,r,nwid) or nil
  -- If marker/record were altered or another network reused the name, do
  -- not let a stale journal delete that network's DNS or interface config.
  local occupied=named(d.network,r.interface)
  need(not occupied or owned==occupied or r.adopted and native(occupied,r.bound_device) and not occupied.ponwrt_zt_owner,'managed_modified')
  if owned then need(not left_refs(d,r.interface,r.bound_device,rname(owned)),'interface_referenced')end
  remove_owned_dns(r)
  if owned then del('network',owned);summary[#summary+1]='移除本功能创建的接口 '..r.interface end
  delopt('ponwrt_zt',r,'bound_device');delopt('ponwrt_zt',r,'adopted')
 end
 local function bind(r)
  need(n and on(n.enabled,true) and on(global.enabled,false),'not_joined')
  local l=d.live and d.live[nwid];need(l and l.status=='OK' and device(l.device) and l.safe==true,'not_authorized')
  local name,dev=need(alias(r.interface),'bad_interface'),l.device
  need(not r.bound_device or r.bound_device==dev,'device_changed')
  local existing=named(d.network,name)
  local choices=M.candidates(d,nwid);local selected=false
  for _,v in ipairs(choices) do if v==name then selected=true end end
  if existing and existing.ponwrt_zt_owner==nwid then
   local old=own_interface(d,r,nwid);need(old==existing,'managed_modified')
  elseif existing then
   need(selected and not existing.ponwrt_zt_owner,'interface_conflict')
   set('ponwrt_zt',r,{bound_device=dev,adopted='1'})
   summary[#summary+1]='复用已确认的原有接口 '..name..' → '..dev..'（保留原全部配置）'
  else
   need(not r.bound_device,'managed_modified')
   need(#choices==0,'choose_existing')
   assert_alias(d,name,nwid,r)
   need(not left_refs(d,name,dev,nil),'interface_referenced')
   add('network',name,'interface',{proto='none',device=dev,ponwrt_zt_owner=nwid})
   set('ponwrt_zt',r,{bound_device=dev})
   summary[#summary+1]='创建真实 netifd 无协议接口 '..name..' → '..dev
  end
  set('ponwrt_zt',r,{dns='1'})
  local scope=dns_scope(d,name,dev)
  local rt=d.runtime_dns and d.runtime_dns[scope.sid or '']
  need(not rt or rt[dev]~='excluded','dns_excluded')
  do
   if scope.code=='dns_whitelist' then
    need(not r.dns_owner,'managed_modified');local cfg=need(named(d.dhcp,scope.sid),'dns_custom');local values=copy(cfg.interface);values[#values+1]=name
    set('dhcp',cfg,{interface=values});set('ponwrt_zt',r,{dns_owner=scope.sid});summary[#summary+1]='将 '..name..' 加入现有 dnsmasq 明确监听列表（其他项保持不变）'
   elseif scope.code=='dns_default' then summary[#summary+1]='dnsmasq 默认监听本地接口，无需新增或改写监听列表'
   elseif scope.code=='dns_included' then summary[#summary+1]='现有 dnsmasq 已包含该接口，不接管手工配置'
   else need(false,scope.code) end
  end
  verify={id=nwid,interface=name,device=dev,dns=true,dns_sid=dns_scope(d,name,dev).sid}
 end
 if action=='add' then
  need(not n and not rec,'duplicate_network');local name=need(alias(req.interface),'bad_interface');assert_alias(d,name,nwid,nil)
  local sec='ponwrt_zt_'..nwid;need(not named(d.zerotier,sec),'interface_conflict')
  add('zerotier',sec,'network',{id=nwid,enabled='0',allow_managed='1',allow_global='0',allow_default='0',allow_dns='0',fw_allow_input='0',fw_allow_forward='0',fw_allow_masq='0'})
  add('ponwrt_zt','z_'..nwid,'binding',{id=nwid,interface=name,dns='1'})
  summary[#summary+1]='保存默认停用的网络及接口名 '..name..'；加入并获得授权后核验实际网卡'
 elseif action=='orphan_cleanup' then
  need(not n and rec,'not_found');unbind(rec);del('ponwrt_zt',rec);summary[#summary+1]='清理已不存在的 ZeroTier 网络所属记录'
 else
  need(n and sid(rname(n)),'not_found')
  if action=='join' then
   need(safe_net(n),'advanced_network');need(id(n.id)==nwid,'bad_network_id');
   if req.interface~=nil then local name=need(alias(req.interface),'bad_interface');assert_alias(d,name,nwid,rec);if rec and rec.interface~=name then unbind(rec)end;if rec then set('ponwrt_zt',rec,{interface=name,dns='1'})else rec=add('ponwrt_zt','z_'..nwid,'binding',{id=nwid,interface=name,dns='1'})end end
   set('zerotier',n,{enabled='1'});summary[#summary+1]='加入受信任控制端网络 '..nwid..'；控制端仍需批准'
  elseif action=='configure' then
   local name=need(alias(req.interface),'bad_interface')
   local l=d.live and d.live[nwid]
   local authorized=on(n.enabled,true) and on(global.enabled,false) and l and l.status=='OK' and l.safe
   need(authorized or safe_net(n),'advanced_network')
   if rec and rec.interface~=name then unbind(rec) end
   if not authorized then assert_alias(d,name,nwid,rec) end
   if not rec then rec=add('ponwrt_zt','z_'..nwid,'binding',{id=nwid,interface=name,dns='1'})
   else set('ponwrt_zt',rec,{interface=name,dns='1'})end
   if authorized then bind(rec) end
   summary[#summary+1]='保存明确的接口名并确保 DNS 监听；无授权设备时保留等待状态'
  elseif action=='bind' then need(rec,'not_found');bind(rec)
  elseif action=='leave' or action=='delete' then
   if rec then unbind(rec);if action=='delete'then del('ponwrt_zt',rec)end end
   if action=='leave'then set('zerotier',n,{enabled='0'});summary[#summary+1]='退出此 ZeroTier 网络，保留网络 ID 和已选择的接口意图'
   else del('zerotier',n);summary[#summary+1]='删除所选 ZeroTier 网络记录（不删除本机身份）'end
  end
 end
 summary[#summary+1]='不自动修改防火墙、WAN、默认路由或其他 DNS 条目；实际访问权限仍由原有防火墙决定'
 return {ops=ops,summary=summary,change=#ops>0,verify=verify}
end
function M.view(d)
 local rows,orphans={},{};local g=named(d.zerotier,'global');local active=g and on(g.enabled,false) or false
 for _,n in ipairs(d.zerotier)do
  if n['.type']=='network' then
   local nwid=id(n.id)
   if nwid then
    local ok,r=pcall(record,d,nwid);r=ok and r or nil
    local l=d.live and d.live[nwid];local info={id=nwid,enabled=on(n.enabled,true),safe=safe_net(n),joined=l and l.status or 'unknown',device=l and l.device or nil,ipv4=l and l.ipv4 or {},ipv6=l and l.ipv6 or {}}
    local choices=M.candidates(d,nwid)
    info.candidates=choices
    local authorized=info.enabled and active and l and l.status=='OK' and l.safe==true
    info.can_configure=authorized or safe_net(n)
    local selected=r and r.interface or nil
    if #choices==1 and (not selected or not native(named(d.network,selected),l and l.device)) then selected=choices[1] end
    if selected then
     info.interface=selected;info.want_dns=true;info.dns_owned=r and r.dns_owner~=nil or false
     local existing=named(d.network,selected);local dev=l and l.device or r and r.bound_device
     info.configured=dev and native(existing,dev) or false
     info.bound=info.configured and authorized and runtime_matches(d.netifd and d.netifd[selected],dev) or false
     info.native=info.configured and not existing.ponwrt_zt_owner or false
     info.bound_device=dev;local scope=dns_scope(d,selected,dev);info.dns_scope=scope.code
     if d.runtime_dns and scope.sid then info.dns_runtime=d.runtime_dns[scope.sid] and d.runtime_dns[scope.sid][dev or ''] or 'unknown'end
     if authorized and r then
      local pok,p=pcall(M.plan,d,{action='bind',id=nwid});info.manual_ready=pok and p.change or false;info.auto_ready=info.manual_ready and not r.bound_device and r.dns=='1' and #choices==0 or false;if not pok then info.block=type(p)=='string' and p:match('^[%w_]+$') and p or 'internal' end
     end
    end
    rows[#rows+1]=info
   end
  end
 end
 for _,r in ipairs(d.ponwrt_zt)do if r['.type']=='binding' and id(r.id) then local ok,n=pcall(networks,d,id(r.id));if ok and not n then orphans[#orphans+1]={id=id(r.id),interface=r.interface}end end end
 return {networks=rows,orphans=orphans,global=active}
end
return M
