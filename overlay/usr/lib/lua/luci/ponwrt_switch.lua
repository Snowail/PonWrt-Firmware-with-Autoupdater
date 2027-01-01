-- SPDX-License-Identifier: MIT
-- Bounded physical Ethernet/PON netdev inventory and a constrained br-lan
-- planner. Board declarations identify panel ports; sysfs validates each one.
-- No ethtool process, PPE table, private interface addresses or writes to sysfs.
local M={}
local function need(v,m) if not v then error(m,0) end return v end
local function list(x)
 if type(x)=='table' then return x end
 local a={} if type(x)=='string' then for v in x:gmatch('%S+') do a[#a+1]=v end end
 return a
end
local function safe(n)
 return type(n)=='string' and #n<=15 and n:match('^[A-Za-z][A-Za-z0-9_-]*$') and n~='lo' and n~='br-lan'
end
local function read(F,p)
 local r=F.readfile(p);if type(r)~='string' or #r>256 then return nil end
 return r:match('^%s*(.-)%s*$')
end
local function count(F,p)
 local v=read(F,p)
 if not v or #v>20 or not v:match('^%d+$') then return nil end
 v=v:gsub('^0+','');if v=='' then v='0' end
 if #v==20 and v>'18446744073709551615' then return nil end
 return v -- UInt64 as decimal string; JSON doubles must not round counters.
end
local function int(F,p,upper)
 local v=count(F,p)
 local n=v and tonumber(v)
 return n and n<=upper and n or nil
end
local function bool(F,p)
 local v=read(F,p);return v=='1' and '1' or v=='0' and '0' or nil
end
local stp_port_state={['0']='disabled',['1']='listening',['2']='learning',['3']='forwarding',['4']='blocking'}
local function physical(F,n,role)
 if not safe(n) then return nil end
 local path='/sys/class/net/'..n
 local target=F.readlink(path)
 if type(target)~='string' or not target:find('/devices/',1,true) or
    target:find('/virtual/',1,true) or F.stat(path..'/wireless')~=nil or F.stat(path..'/phy80211')~=nil or F.stat(path,'type')~='dir' or
    read(F,path..'/type')~='1' then return nil end
 -- An actual Airoha PON port is the GDM2 netdev bound by the xpon
 -- controller; pinned driver creates the xpon symlink on successful bind.
 if role=='pon' then
  local x=F.readlink(path..'/xpon')
  if type(x)~='string' or F.stat(path..'/xpon','type')~='dir' then return nil end
 end
 local ifindex=int(F,path..'/ifindex',2147483647)
 if not ifindex or ifindex==0 then return nil end
 local flags=read(F,path..'/flags');local flagnum=flags and flags:match('^0x(%x+)$')
 flagnum=flagnum and tonumber(flagnum,16)
 local kind=read(F,path..'/operstate');if kind~='up' and kind~='down' and kind~='lowerlayerdown' and kind~='dormant' and kind~='unknown' and kind~='notpresent' and kind~='testing' then kind=nil end
 local speed=int(F,path..'/speed',1000000);if speed==0 then speed=nil end
 local duplex=read(F,path..'/duplex');if duplex~='full' and duplex~='half' then duplex=nil end
 local carrier=bool(F,path..'/carrier')
 local p={name=n,role=role,ifindex=ifindex,carrier=carrier,operstate=kind,
  bridge=F.stat('/sys/class/net/br-lan/brif/'..n)~=nil,
  admin=flagnum and (flagnum%2==1 and '1' or '0') or nil,
  speed=carrier=='1' and speed or nil,duplex=carrier=='1' and duplex or nil,
  mtu=int(F,path..'/mtu',1048576),stats={}}
 if p.bridge then p.stp_port_state=stp_port_state[read(F,'/sys/class/net/br-lan/brif/'..n..'/state') or ''] end
 for _,k in ipairs({'rx_bytes','tx_bytes','rx_packets','tx_packets','rx_errors','tx_errors','rx_dropped','tx_dropped'}) do
  p.stats[k]=count(F,path..'/statistics/'..k)
 end
 return p
end
function M.inventory(board,F)
 local nw=type(board)=='table' and board.network
 if type(nw)~='table' then return {},false end
 local names,seen={},{}
 local function accept(v,role)
  if safe(v) and not seen[v] and #names<16 then
   local r=v=='pon0' and 'pon' or role;local p=physical(F,v,r)
   if p then seen[v]=true;names[#names+1]=p end
  end
 end
 local lan=nw.lan;local wan=nw.wan
 if type(lan)=='table' then local a=list(lan.ports or lan.device);if #a>16 then return {},false end;for _,n in ipairs(a) do accept(n,'lan') end end
 if type(wan)=='table' then local a=list(wan.ports or wan.device);if #a>16 then return {},false end;for _,n in ipairs(a) do accept(n,'wan') end end
 -- Certain board.d profiles omit a WAN declaration; a controller-bound
 -- pon0 is still a real physical optical uplink, not a VLAN/tunnel.
 accept('pon0','pon')
 return names,true
end
-- Only whitelisted mode/registration fields from native ponctl status.
-- Nominal line rates are presented by the UI from the registered mode;
-- raw identity, authentication and other diagnostic fields never leave here.
local pon_modes={gpon=true,xgpon=true,xgspon=true,['epon-1g']=true,['epon-10g-1g']=true,['epon-10g-10g']=true}
function M.optical(d)
 if type(d)~='table' or d.schema_version~=1 or type(d.line)~='table' or type(d.registration)~='table' then return {state='unknown'} end
 local l,r=d.line,d.registration
 local active=type(l.active_mode)=='string' and pon_modes[l.active_mode] and l.active_mode or nil
 local configured=type(l.configured_mode)=='string' and pon_modes[l.configured_mode] and l.configured_mode or nil
 local registered=active and l.lifecycle=='operational' and l.optical_signal~=false and
  (active:sub(1,4)=='epon' and r.mpcp_state=='registered' or active:sub(1,4)~='epon' and r.onu_state=='O5')
 local state=registered and 'registered' or 'unknown'
 -- Explicit branches avoid boolean/string ambiguity in Lua's and/or form.
 if not registered then
  if l.optical_signal==false then state='no-signal'
  elseif l.active_mode=='none' or l.lifecycle=='stopped' then state='inactive'
  elseif active and (l.lifecycle=='wait-optical-signal' or l.lifecycle=='pma-configured' or l.lifecycle=='wait-line-sync' or l.lifecycle=='protocol-activating' or r.onu_state=='O1' or r.onu_state=='O2_3' or r.onu_state=='O4' or r.mpcp_state=='registering') then state='registering'
  elseif active and (r.onu_state=='O7' or r.mpcp_state=='denied' or l.lifecycle=='error') then state='inactive'
  else state='unknown' end
 end
 return {state=state,active_mode=active,configured_mode=configured}
end
function M.runtime(F)
 local b='/sys/class/net/br-lan'
 if F.stat(b..'/bridge','type')~='dir' then return {} end
 -- Linux defines BR_NO_STP=0, BR_KERNEL_STP=1, BR_USER_STP=2.
 -- OpenWrt's ustpd sets 2 for its userspace RSTP/STP bridge engine.
 local raw=read(F,b..'/bridge/stp_state')
 local engine=({['0']='disabled',['1']='kernel',['2']='userspace'})[raw or '']
 local stp=engine and (engine=='disabled' and '0' or '1') or nil
 local r={members={},igmp=bool(F,b..'/bridge/multicast_snooping'),querier=bool(F,b..'/bridge/multicast_querier'),stp=stp,stp_engine=engine,vlan=bool(F,b..'/bridge/vlan_filtering')}
 local entries=F.dir(b..'/brif')
 if not entries then return {} end
 for n in entries do
  if not safe(n) or #r.members>=16 then return {} end
  r.members[#r.members+1]=n
 end
 table.sort(r.members);return r
end
local function config(rows)
 local br,lan
 for _,r in ipairs(rows) do
  if r['.type']=='device' and r.name=='br-lan' then need(not br,'switch_custom');br=r end
  if r['.type']=='interface' and r['.name']=='lan' then need(not lan,'switch_custom');lan=r end
 end
 return br,lan
end
local function option(v)need(v==nil or v=='0' or v=='1','switch_custom');return v or 'default' end
local function refs(v,n)
 for _,x in ipairs(list(v)) do
  local dev=type(x)=='string' and x:match('^[^:@]+')
  if dev==n or dev and dev:sub(1,#n+1)==n..'.' then return true end
 end
 return false
end
local function guard(rows,ports,runtime,active,dirty)
 need(active,'switch_management')
 need(not dirty,'pending')
 local br,lan=config(rows)
 need(br and lan and br.type=='bridge' and safe(br['.name']) and
      lan.device=='br-lan' and lan.proto=='static' and lan.disabled~='1' and not lan.ifname and
      (br.vlan_filtering==nil or br.vlan_filtering=='0'),'switch_custom')
 need(runtime.vlan~=nil and runtime.igmp~=nil and runtime.stp~=nil and type(runtime.members)=='table','switch_runtime')
 need(runtime.vlan=='0','switch_custom')
 local names,by={},{};for _,p in ipairs(ports) do if p.role=='lan' then by[p.name]=p end end
 local members=list(br.ports);need(#members>=1 and #members<=16 and type(runtime.members)=='table' and #runtime.members==#members,'switch_custom')
 local linked=false
 for _,n in ipairs(members) do
  need(safe(n) and not names[n] and by[n] and by[n].bridge,'switch_custom'); names[n]=true
  if by[n].carrier=='1' and by[n].admin=='1' then linked=true end
 end
 for _,n in ipairs(runtime.members) do need(names[n],'switch_custom') end
 need(linked,'switch_management')
 -- No port or VLAN shared with another configured network/bridge. Separate
 -- existing IPTV/transparent bridge is untouched, but overlapping topology
 -- must use native Professional editors.
 for _,r in ipairs(rows) do
  if r~=br and r~=lan then
   need(not (r['.type']=='bridge-vlan' and r.device=='br-lan'),'switch_custom')
   if r['.type']=='device' or r['.type']=='interface' or r['.type']=='bridge-vlan' then
    need(r.device~='@lan' and r.ifname~='@lan' and not refs(r.device,'br-lan') and not refs(r.ifname,'br-lan') and not refs(r.ports,'br-lan'),'switch_custom')
    for n in pairs(names) do
     need(not refs(r.device,n) and not refs(r.ifname,n) and not refs(r.ports,n),'switch_custom')
     if r['.type']=='device' then
      -- A standalone physical port declaration with only link properties
      -- is allowed; a VLAN/aggregate over it is not.
      need(not (r.name==n and r.type and r.type~='ethernet' and r.type~='none'),'switch_custom')
     end
    end
   end
  end
 end
 option(br.stp);option(br.igmp_snooping);return br
end
function M.status(rows,ports,runtime,active,dirty)
 local r={runtime={igmp=runtime.igmp,querier=runtime.querier,stp=runtime.stp,stp_engine=runtime.stp_engine},editable=false}
 local ok,br=pcall(config,rows)
 if ok and br then
  local s,t=pcall(option,br.igmp_snooping);if s then r.igmp=t end
  s,t=pcall(option,br.stp);if s then r.stp=t end
 end
 ok,br=pcall(guard,rows,ports,runtime,active,dirty)
 if ok then r.editable=true else r.reason=tostring(br) end
 return r
end
function M.plan(rows,ports,runtime,active,dirty,a)
 local br=guard(rows,ports,runtime,active,dirty)
 local set,summary={},{}
 for _,kv in ipairs({{'igmp','igmp_snooping'},{'stp','stp'}}) do
  local key,uci=kv[1],kv[2]
  local v=a[key];need(v=='keep' or v=='0' or v=='1','switch_value')
  local old=option(br[uci]);local next_=v=='keep' and old or v
  if old~=next_ then set[uci]=next_ end
  summary[key]={old=old,target=next_}
 end
 summary.change=next(set)~=nil;summary.bridge='br-lan'
 return {section=br['.name'],values=set,change=summary.change,summary=summary,
  request={kind='switch-ports-v1',igmp=a.igmp,stp=a.stp}}
end
function M.snapshot(rows,plan,runtime,ports)
 local members={};for _,p in ipairs(ports) do
  if p.bridge then members[#members+1]={name=p.name,ifindex=p.ifindex} end
 end
 table.sort(members,function(a,b)return a.name<b.name end)
 return require('luci.ponwrt_basic_wan').snapshot({network=rows,bridge=runtime,ports=members},plan,'switch-ports-v1')
end
return M
