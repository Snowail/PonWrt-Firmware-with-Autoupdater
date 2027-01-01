-- SPDX-License-Identifier: MIT
-- Ordinary-mode isolated PON access bridge. No default route or management
-- mutation unless internet conversion is explicitly selected. Pure planner.
local V=require('luci.ponwrt_wanplan')
local W=require('luci.ponwrt_basic_wan')
local M={}
local BR='br-pw-pon';local DEV='pw_pon_bridge_dev';local IFACE='pw_pon_bridge';local META='pw_pon_bridge_meta'
local function need(v,m) if not v then error(m,0) end return v end
local function list(x) if type(x)=='table' then return x end local a={} for n in tostring(x or ''):gmatch('%S+') do a[#a+1]=n end return a end
local function has(a,x) for _,v in ipairs(list(a)) do if v==x then return true end end return false end
local function same(a,b) a,b=list(a),list(b);if #a~=#b then return false end for i=1,#a do if a[i]~=b[i] then return false end end return true end
local function without(a,x) local out={} for _,v in ipairs(a) do if v~=x then out[#out+1]=v end end return out end
local function named(rows,n,t) local a for _,r in ipairs(rows) do if r['.name']==n then need(not a and (not t or r['.type']==t),'bridge_custom');a=r end end return a end
local function device(rows,n) local a for _,r in ipairs(rows) do if r['.type']=='device' and r.name==n then need(not a,'bridge_custom'); a=r end end return a end
local function keys_exact(r,values) if not r then return false end for k,v in pairs(values) do if type(v)=='table' then if not same(r[k],v) then return false end elseif r[k]~=v then return false end end for k in pairs(r) do if k:sub(1,1)~='.' and values[k]==nil then return false end end return true end
local function safe_port(p) return type(p)=='string' and #p<=15 and p:match('^[a-zA-Z][a-zA-Z0-9_-]*$') and p~='pon0' and p~='lo' and p~='br-lan' end
local function vid_of(d) if d=='pon0' then return '' end return type(d)=='string' and d:match('^pon0%.([1-9]%d*)$') end
local function valid_vid(v) return type(v)=='string' and (v=='' or #v<=4 and v:match('^[1-9]%d*$') and tonumber(v)<=4094) end
local function encoded(v) need(v==nil or v=='0' or v=='1','bridge_custom');return v or 'unset' end
local function firewall_check(rows,port,target)
 local defs
 for _,r in ipairs(rows) do
  if r['.type']=='defaults' then need(not defs,'bridge_firewall');defs=r end
  if r['.type']=='zone' then
   for _,n in ipairs(list(r.network)) do need(n~='*' and n~=IFACE,'bridge_firewall') end
   for _,n in ipairs(list(r.device)) do need(n~='*' and not n:find('[*+]') and n~=port and n~=target and n~=BR,'bridge_firewall') end
  end
 end
 need(defs and (defs.input=='REJECT' or defs.input=='DROP'),'bridge_firewall')
end
local function inventory(rows,ports)
 local lan=need(named(rows,'lan','interface'),'lan')
 local br=need(device(rows,'br-lan'),'lan')
 need(lan.device=='br-lan' and lan.proto=='static' and not lan.ifname and br.type=='bridge' and br.vlan_filtering~='1','lan')
 local all=list(br.ports);need(#all>=1 and #all<=16,'lan');local seen={}
 for _,v in ipairs(all) do need(not seen[v] and safe_port(v) and ports[v] and ports[v].member,'bridge_custom');seen[v]=true end
 for _,r in ipairs(rows) do need(not (r['.type']=='bridge-vlan' and r.device=='br-lan'),'bridge_custom') end
 return br,all
end
local function linked_other(all,selected,ports) local a={} for _,v in ipairs(all) do if v~=selected and ports[v] and ports[v].carrier and ports[v].member then a[#a+1]=v end end return a end
local function port_refs(rows,br,p,except)
 for _,r in ipairs(rows) do
  if r~=br and not (except and except[r]) then
   for _,x in ipairs(list(r.ports)) do need(x:match('^[^:]+')~=p,'bridge_used') end
   need(not has(r.device,p) and not has(r.ifname,p),'bridge_used')
  end
 end
end
local function dev_values(target,port) return {name=BR,type='bridge',ports={target,port},stp='0',igmp_snooping='0',ipv6='0',vlan_filtering='0'} end
local function iface_values() return {device=BR,proto='none',auto='1'} end
local function vlan_values(target,vid) return {name=target,type='8021q',ifname='pon0',vid=vid} end
local function check_other_refs(rows,except,port,target,vlan,wan,wan6)
 for _,r in ipairs(rows) do if not except[r] then
  need(not has(r.device,BR) and not has(r.ifname,BR) and r.name~=BR and not has(r.network,IFACE),'bridge_custom')
  for _,x in ipairs(list(r.ports)) do local n=x:match('^[^:]+');need(n~=BR and n~=target and n~=port,'bridge_used') end
  if r~=wan and r~=wan6 and r~=vlan then need(not has(r.device,target) and not has(r.ifname,target) and r.name~=target,'bridge_used') end
  if r['.type']=='interface' then need(r.device~='@'..IFACE and r.ifname~='@'..IFACE,'bridge_used') end
 end end
end
local function bridge_meta(rows)
 local m=named(rows,META,'ponwrt_bridge')
 if not m then need(not named(rows,DEV) and not named(rows,IFACE) and not device(rows,BR),'bridge_custom');return nil end
 local allowed={kind=true,port=true,target=true,vid=true,wan_device=true,wan_proto=true,original_ports=true,ports_style=true,wan_disabled=true,wan6_present=true,wan6_disabled=true,vlan_section=true}
 for k in pairs(m) do need(k:sub(1,1)=='.' or allowed[k],'bridge_custom') end
 need((m.kind=='internet' or m.kind=='isolated') and safe_port(m.port) and valid_vid(m.vid) and m.target==(m.vid=='' and 'pon0' or 'pon0.'..m.vid) and valid_vid(vid_of(m.wan_device)) and (m.wan_proto=='pppoe' or m.wan_proto=='dhcp' or m.wan_proto=='static') and (m.ports_style=='list' or m.ports_style=='string') and (m.wan6_present=='yes' or m.wan6_present=='no') and (m.wan_disabled=='unset' or m.wan_disabled=='0' or m.wan_disabled=='1') and (m.wan6_disabled=='unset' or m.wan6_disabled=='0' or m.wan6_disabled=='1'),'bridge_custom')
 need(type(m.vlan_section)=='string' and (m.vlan_section=='' or m.vlan_section=='pw_bridge_vlan_'..m.vid),'bridge_custom')
 local original=list(m.original_ports);local seen={};need(#original>=2 and #original<=16 and has(original,m.port),'bridge_custom');for _,p in ipairs(original) do need(safe_port(p) and not seen[p],'bridge_custom');seen[p]=true end
 return m
end
local function routed(rows,kdev)
 local wan=need(named(rows,'wan','interface'),'wan');local v=vid_of(wan.device)
 need(valid_vid(v),'wan');V.plan(rows,v,kdev)
 local w6=named(rows,'wan6','interface')
 need(not w6 or (w6.proto=='dhcpv6' and not w6.ifname and (w6.device=='@wan' or w6.device==wan.device)),'wan6')
 need((wan.proto=='pppoe' or wan.proto=='dhcp' or wan.proto=='static') and wan.auto~='0','wan')
 return wan,w6,v
end
function M.status(rows,kdev,ports,fw,line)
 local br,all=inventory(rows,ports);local meta=bridge_meta(rows)
 if meta then
  need(keys_exact(named(rows,DEV,'device'),dev_values(meta.target,meta.port)) and keys_exact(named(rows,IFACE,'interface'),iface_values()),'bridge_custom')
  return {ok=true,mode='bridge',kind=meta.kind,port=meta.port,target=meta.target,vid=meta.vid,device=meta.wan_device,line='pon0',line_mode=line,management=all}
 end
 local w,w6,vid=routed(rows,kdev);local choice={}
 for _,p in ipairs(all) do
  local other=linked_other(all,p,ports)
  local ok=pcall(function() need(#other>0,'bridge_management');port_refs(rows,br,p);firewall_check(fw,p,w.device) end)
  if ok then choice[#choice+1]={name=p,carrier=ports[p].carrier and true or false,management=other} end
 end
 return {ok=true,mode='routed',line='pon0',line_mode=line,device=w.device,vid=vid,proto=w.proto,ports=choice}
end
function M.plan(rows,a,kdev,ports,fw,line)
 local br,all=inventory(rows,ports);local s=bridge_meta(rows);local sets,adds,deletes={}, {}, {}
 local function add(n,t,v) need(not named(rows,n),'bridge_custom');adds[#adds+1]={name=n,type=t,values=v} end
 local function set(n,k,v) sets[n]=sets[n] or {};sets[n][k]=v end
 local function del(n,o) deletes[#deletes+1]={section=n,options=o} end
 local summary={line='pon0',line_mode=line,change=true,credentials='retained'}
 if a.kind=='restore' then
  need(s,'bridge_custom');need((a.port=='' or a.port==s.port) and (a.vid=='' or a.vid==s.vid),'bridge_custom')
  local dev=need(named(rows,DEV,'device'),'bridge_custom');local intf=need(named(rows,IFACE,'interface'),'bridge_custom')
  need(keys_exact(dev,dev_values(s.target,s.port)) and keys_exact(intf,iface_values()) and same(all,without(list(s.original_ports),s.port)) and ports[s.port] and not ports[s.port].member,'bridge_custom')
  need(#linked_other(all,s.port,ports)>0,'bridge_management')
  local w=need(named(rows,'wan','interface'),'wan');local w6=named(rows,'wan6','interface')
  need(w.device==s.wan_device and w.proto==s.wan_proto and (w6~=nil)==(s.wan6_present=='yes'),'bridge_custom')
  if w6 then need(w6.proto=='dhcpv6' and (w6.device=='@wan' or w6.device==w.device),'bridge_custom') end
  local vlan=s.vlan_section~='' and named(rows,s.vlan_section,'device') or nil
  if s.vlan_section~='' then need(keys_exact(vlan,vlan_values(s.target,s.vid)),'bridge_custom') end
  local vrow=device(rows,s.target);if s.vid~='' then need(vrow and vrow.type=='8021q' and vrow.ifname=='pon0' and tostring(vrow.vid)==s.vid,'bridge_custom') end
  check_other_refs(rows,{[dev]=true,[intf]=true,[s]=true,[br]=true},s.port,s.target,vrow,w,w6)
  for _,z in ipairs(fw) do if z['.type']=='zone' then need(not has(z.network,IFACE) and not has(z.device,BR),'bridge_firewall') end end
  set(br['.name'],'ports',s.ports_style=='list' and list(s.original_ports) or table.concat(list(s.original_ports),' '))
  if s.kind=='internet' then
   need(w.disabled=='1' and (not w6 or w6.disabled=='1'),'bridge_custom')
   if s.wan_disabled=='unset' then del('wan',{'disabled'}) else set('wan','disabled',s.wan_disabled) end
   if w6 then if s.wan6_disabled=='unset' then del('wan6',{'disabled'}) else set('wan6','disabled',s.wan6_disabled) end end
  else need(encoded(w.disabled)==s.wan_disabled and (not w6 or encoded(w6.disabled)==s.wan6_disabled),'bridge_custom') end
  del(IFACE);del(DEV);if vlan then del(s.vlan_section) end;del(META)
  summary.kind='restore';summary.port=s.port;summary.target=s.target;summary.vid=s.vid;summary.wan_device=w.device;summary.wan_action=s.kind=='internet' and 'restore' or 'retain';summary.wan6_action=s.kind=='internet' and w6 and 'restore' or 'retain';summary.management=all
 else
  need(not s and (a.kind=='internet' or a.kind=='isolated') and safe_port(a.port) and valid_vid(a.vid) and has(all,a.port),'bridge_custom')
  local w,w6,oldvid=routed(rows,kdev);local p=V.plan(rows,a.vid,kdev)
  local keep=linked_other(all,a.port,ports);need(#keep>0,'bridge_management')
  port_refs(rows,br,a.port);firewall_check(fw,a.port,p.target)
  need((a.kind=='internet' and a.vid==oldvid) or (a.kind=='isolated' and a.vid~='' and oldvid~='' and a.vid~=oldvid),'bridge_scope')
  if a.vid=='' then
   need(not ports._tagged_runtime,'bridge_scope')
   -- Physical bridge carries Ethernet tags too. Only allow explicit current
   -- untagged conversion when no tagged PON devices/configuration exist.
   for _,r in ipairs(rows) do
    need(not (r.ifname=='pon0' and r.vid) and not (type(r.name)=='string' and r.name:match('^pon0%.')) and not (type(r.device)=='string' and r.device:match('^pon0%.')),'bridge_scope')
   end
  end
  need(not kdev(BR),'bridge_custom')
  local vlan_section='';local explicit=device(rows,p.target)
  if a.vid~='' and not explicit then
   need(p.target==w.device or not kdev(p.target),'bridge_used')
   vlan_section='pw_bridge_vlan_'..a.vid;add(vlan_section,'device',vlan_values(p.target,a.vid))
  end
  set(br['.name'],'ports',type(br.ports)=='table' and without(all,a.port) or table.concat(without(all,a.port),' '))
  add(DEV,'device',dev_values(p.target,a.port));add(IFACE,'interface',iface_values())
  add(META,'ponwrt_bridge',{kind=a.kind,port=a.port,target=p.target,vid=a.vid,wan_device=w.device,wan_proto=w.proto,original_ports=all,ports_style=type(br.ports)=='table' and 'list' or 'string',wan_disabled=encoded(w.disabled),wan6_present=w6 and 'yes' or 'no',wan6_disabled=w6 and encoded(w6.disabled) or 'unset',vlan_section=vlan_section})
  if a.kind=='internet' then set('wan','disabled','1');if w6 then set('wan6','disabled','1') end end
  summary.kind=a.kind;summary.port=a.port;summary.target=p.target;summary.vid=a.vid;summary.wan_device=w.device;summary.wan_action=a.kind=='internet' and 'disable' or 'retain';summary.wan6_action=a.kind=='internet' and w6 and 'disable' or 'retain';summary.management=keep;summary.raw_trunk=a.vid==''
 end
 -- Last-checked private snapshot includes both network and firewall, not their
 -- public values. Carrier/physical membership is rechecked at apply.
 return {sets=sets,adds=adds,deletes=deletes,change=true,summary=summary,request={kind=a.kind,port=a.port or '',vid=a.vid or ''}}
end
function M.snapshot(rows,fw,p,line)
 return W.snapshot({network=rows,firewall=fw},p,line)
end
return M
