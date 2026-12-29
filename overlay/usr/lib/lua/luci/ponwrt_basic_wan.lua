-- SPDX-License-Identifier: MIT
-- Basic, primary-PON broadband planner. Private result contains only fixed UCI
-- set/add operations; the public summary is deliberately free of credentials.
local VLAN=require('luci.ponwrt_wanplan')
local M={}
local function need(v,m) if not v then error(m,0) end return v end
local function get(rows,n,t)
 local r
 for _,x in ipairs(rows) do if x['.name']==n then need(not r and x['.type']==t,'complex');r=x end end
 return r
end
local function credential(s) return type(s)=='string' and #s>=1 and #s<=128 and not s:find('[%z\1-\31\127]') end
local function mode(w,w6)
 if w6 and (w6.disabled=='1' or w6.auto=='0') then
  if w.proto=='pppoe' and w.ipv6=='auto' then return 'custom' end
  return 'off'
 end
 if w6 then return w.proto=='pppoe' and w.ipv6=='0' and 'custom' or 'on' end
 if w.proto=='pppoe' and w.ipv6=='1' then return 'custom' end
 return w.proto=='pppoe' and w.ipv6=='auto' and 'on' or 'off'
end
local function endpoints(rows,vlan)
 local w=need(get(rows,'wan','interface'),'wan');local w6=get(rows,'wan6','interface')
 need((w.proto=='pppoe' or w.proto=='dhcp') and w.auto~='0','complex')
 if w6 then need(w6.proto=='dhcpv6' and (w6.device=='@wan' or w6.device==w.device) and not w6.ifname,'wan6') end
 return w,w6
end
-- Native netifd delegate defaults to true. Explicit DHCPv6 WAN6 owns
-- the upstream prefix; PPP auto's generated child inherits parent delegate
-- (target /lib/netifd/ppp6-up). Preserve conflicting/unknown advanced values.
local function delegation(w,w6)
 local function flag(v)
  if v==nil or v=='1' then return 'on' end
  if v=='0' then return 'off' end
  return 'custom'
 end
 local a,b=flag(w.delegate),w6 and flag(w6.delegate) or nil
 if b and w.proto=='pppoe' and w.ipv6=='auto' and a~=b then return 'custom' end
 return b or a
end
local function hascreds(w) return credential(w.username) and credential(w.password) and true or false end
function M.status(rows,kdev,line)
 local w=need(get(rows,'wan','interface'),'wan');local id=w.device=='pon0' and '' or (w.device or ''):match('^pon0%.(%d+)$');need(id~=nil,'wan');local v=VLAN.plan(rows,id,kdev);local a,b=endpoints(rows,v)
 return {ok=true,line='pon0',lines={'pon0'},line_mode=line,device=v.old,vid=v.vid,proto=w.proto,ipv6=mode(a,b),delegate=delegation(a,b),ipv6_configured=b~=nil or a.ipv6~=nil,has_username=credential(w.username) and true or false,has_password=credential(w.password) and true or false,has_credentials=hascreds(w)}
end
-- Native ppp.sh ppp_exitcode_tostring() in the pinned 6.18.67 build.
-- Only known fixed codes are returned: data[] can contain credentials or
-- provider strings and is deliberately discarded. LASTERROR persists across
-- retries, so success/pending and newly selected protocols take precedence.
local ppp_codes={OK=0,FATAL_ERROR=1,OPTION_ERROR=2,NOT_ROOT=3,NO_KERNEL_SUPPORT=4,
 USER_REQUEST=5,LOCK_FAILED=6,OPEN_FAILED=7,CONNECT_FAILED=8,PTYCMD_FAILED=9,
 NEGOTIATION_FAILED=10,PEER_AUTH_FAILED=11,IDLE_TIMEOUT=12,CONNECT_TIME=13,
 CALLBACK=14,PEER_DEAD=15,HANGUP=16,LOOPBACK=17,INIT_FAILED=18,
 AUTH_TOPEER_FAILED=19,TRAFFIC_LIMIT=20,CNID_AUTH_FAILED=21}
local generic_codes={NO_DEVICE=true,DEVICE_CLAIM_FAILED=true,SETUP_FAILED=true,
 INVALID_ADDRESS=true,INVALID_GATEWAY=true,UNKNOWN_ERROR=true}
function M.dial_status(rows,s)
 local w,bridge,bridgeiface,bridgedev
 for _,r in ipairs(rows or {}) do
  if r['.name']=='wan' and r['.type']=='interface' then w=r
  elseif r['.name']=='pw_pon_bridge_meta' and r['.type']=='ponwrt_bridge' then bridge=r
  elseif r['.name']=='pw_pon_bridge' and r['.type']=='interface' then bridgeiface=r
  elseif r['.name']=='pw_pon_bridge_dev' and r['.type']=='device' then bridgedev=r end
 end
 local out={ok=true,state='unknown'}
 if not w then return out end
 if bridge and bridge.kind=='internet' and w.disabled=='1' and bridgeiface and bridgeiface.device=='br-pw-pon' and bridgeiface.proto=='none' and bridgedev and bridgedev.type=='bridge' and bridgedev.name=='br-pw-pon' then
  out.state='bridge';return out
 end
 if w.proto~='pppoe' and w.proto~='dhcp' then out.state='custom';return out end
 out.proto=w.proto
 if w.disabled=='1' or w.auto=='0' then out.state='stopped';return out end
 if type(s)~='table' or s.proto~=w.proto or type(s.up)~='boolean' or type(s.pending)~='boolean' then return out end
 -- A native device mismatch can occur while reloading; discard its old error.
 if type(w.device)=='string' and s.device~=nil and s.device~=w.device then return out end
 if s.up then out.state='up';return out end
 if s.pending then out.state='pending';return out end
 local last
 if type(s.errors)=='table' then
  for _,e in ipairs(s.errors) do
   if type(e)=='table' and (e.subsystem==w.proto or e.subsystem=='interface' or e.subsystem=='proto') then last=e end
  end
 end
 if last then
  local n=w.proto=='pppoe' and last.subsystem=='pppoe' and ppp_codes[last.code]
  if n==5 or n==0 then out.state='stopped';return out end
  out.state='failed'
  if type(n)=='number' then out.code=last.code;out.exit_code=n
  elseif generic_codes[last.code] then out.code=last.code end
  return out
 end
 if s.autostart==false then out.state='stopped'
 elseif s.available==false then out.state='unavailable'
 elseif s.autostart==true and s.available==true then out.state='down' end
 return out
end
function M.plan(rows,a,kdev,line)
 need(a.line=='pon0','line');need(a.proto=='dhcp' or a.proto=='pppoe','protocol');need(a.ipv6=='keep' or a.ipv6=='on' or a.ipv6=='off','ipv6');need(a.account=='keep' or a.account=='replace','account');local pd=a.delegate or 'keep';need(pd=='keep' or pd=='on' or pd=='off','delegate')
 local v=VLAN.plan(rows,a.vid,kdev);local w,w6=endpoints(rows,v)
 if a.proto~=w.proto then
  -- Do not convert manually routed/policy/custom topology by guessing which
  -- protocol-specific settings should be discarded. Ordinary metric/DNS/MTU/
  -- retained PPP credentials do not need removal or rewriting.
  local simple={device=true,proto=true,username=true,password=true,ipv6=true,metric=true,peerdns=true,dns=true,defaultroute=true,mtu=true,keepalive=true,auto=true,disabled=true,release=true,force_link=true,delegate=true}
  for k in pairs(w) do need(k:sub(1,1)=='.' or simple[k],'complex') end
 end
 local account=a.account
 if a.proto=='dhcp' then need(account=='keep' and (a.username=='' or a.username==nil) and (a.password=='' or a.password==nil),'account')
 elseif account=='replace' then
  -- Empty fields mean retain that field independently. A fresh/missing
  -- stored value still requires a valid replacement, never an empty secret.
  need((a.username==nil or a.username=='') and credential(w.username) or credential(a.username),'credentials')
  need((a.password==nil or a.password=='') and credential(w.password) or credential(a.password),'credentials')
 else need(hascreds(w) and (a.username=='' or a.username==nil) and (a.password=='' or a.password==nil),'credentials') end
 local sets,adds={},{}
 local function set(section,row,k,val)
  if row[k]~=val then sets[section]=sets[section] or {};sets[section][k]=val end
 end
 set('wan',w,'device',v.target);set('wan',w,'proto',a.proto)
 if a.proto=='pppoe' and account=='replace' then
  if credential(a.username) then set('wan',w,'username',a.username) end
  if credential(a.password) then set('wan',w,'password',a.password) end
 end
 -- Keep current IPv6 behavior unless the user explicitly selects on/off.
 -- An explicit DHCPv6 WAN6 aliases @wan; PPP IPv6 negotiates link-local
 -- without auto-spawning another dynamic DHCPv6 interface.
 local priorpd=delegation(w,w6)
 need(pd=='keep' or priorpd~='custom','delegate')
 local effective=a.ipv6
 if effective=='keep' and a.proto~=w.proto then effective=mode(w,w6);need(effective~='custom','ipv6') end
 if effective=='on' then
  if a.proto=='pppoe' then set('wan',w,'ipv6','1') end
  if w6 then set('wan6',w6,'device','@wan');set('wan6',w6,'disabled','0');set('wan6',w6,'auto','1')
  else
   local new6={proto='dhcpv6',device='@wan',disabled='0',auto='1'}
   local targetpd=pd=='keep' and priorpd or pd
   need(targetpd~='custom','delegate')
   if targetpd=='off' then new6.delegate='0' elseif pd=='on' then new6.delegate='1' end
   adds[#adds+1]={type='interface',name='wan6',values=new6}
  end
 elseif effective=='off' then
  if a.proto=='pppoe' then set('wan',w,'ipv6','0') end
  if w6 then set('wan6',w6,'device','@wan');set('wan6',w6,'disabled','1') end
 elseif v.wan6 then set('wan6',w6,'device',v.target) end
 if pd~='keep' then
  local raw=pd=='on' and '1' or '0'
  -- Only edit the actual DHCPv6 source. A dynamically created PPP child
  -- uses the parent setting. Preserve explicit independent WAN6 options.
  if w6 then
   set('wan6',w6,'delegate',raw)
   if w.proto=='pppoe' and w.ipv6=='auto' and effective=='keep' then set('wan',w,'delegate',raw) end
  else set('wan',w,'delegate',raw) end
 end
 if v.create then table.insert(adds,1,{type='device',name=v.section,values={name=v.target,type='8021q',ifname='pon0',vid=v.vid}}) end
 local changed=next(sets)~=nil or #adds>0
 return {sets=sets,adds=adds,change=changed,summary={line='pon0',line_mode=line,old=v.old,target=v.target,old_proto=w.proto,proto=a.proto,vid=v.vid,ipv6_before=mode(w,w6),ipv6=a.ipv6,ipv6_effective=effective,delegate_before=priorpd,delegate=pd,delegate_effective=pd=='keep' and priorpd or pd,credentials=a.proto=='dhcp' and 'unused' or account,username_changed=sets.wan~=nil and sets.wan.username~=nil,password_changed=sets.wan~=nil and sets.wan.password~=nil,ipv6_config_changed=(sets.wan~=nil and sets.wan.ipv6~=nil) or sets.wan6~=nil,change=changed,create=v.create,wan6_add=not w6 and effective=='on'},request={line=a.line,vid=a.vid,proto=a.proto,ipv6=a.ipv6,delegate=pd,account=account,username=account=='replace' and (a.username or '') or '',password=account=='replace' and (a.password or '') or ''}}
end
-- Deterministic length-prefixed snapshot. Kept in process memory only and
-- hashed via a private pipe to SHA-256. No credentials in preview replies.
local function canon(v,level)
 level=level or 0;need(level<=8,'complex')
 local t=type(v)
 if t=='string' then return 's'..#v..':'..v end
 if t=='number' or t=='boolean' then return t..':'..tostring(v)..';' end
 need(t=='table','complex');local keys={} for k in pairs(v) do need(type(k)=='string' or type(k)=='number','complex');keys[#keys+1]=k end
 table.sort(keys,function(a,b) return type(a)..tostring(a)<type(b)..tostring(b) end)
 local out={'{' } for _,k in ipairs(keys) do out[#out+1]=canon(k,level+1);out[#out+1]=canon(v[k],level+1) end out[#out+1]='}';return table.concat(out)
end
function M.snapshot(rows,p,line)
 local s=canon({rows=rows,request=p.request,line=line});need(#s<=131072,'complex');return s
end
return M
