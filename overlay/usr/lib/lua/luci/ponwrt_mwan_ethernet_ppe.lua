-- SPDX-License-Identifier: MIT
-- Experimental Ethernet second-uplink PPE intent. No side effects, no
-- automatic enablement, no dependence on public/production kernel APIs.
local M={}
local model=require'luci.ponwrt_multiwan'
local function integer(n,lo,hi) return type(n)=='number' and n%1==0 and n>=lo and n<=hi end
local function ipnum(s)
 if not model.ip(s) then return nil end
 local a,b,c,d=s:match('^(%d+)%.(%d+)%.(%d+)%.(%d+)$')
 return ((tonumber(a)*256+tonumber(b))*256+tonumber(c))*256+tonumber(d)
end
local function ipstr(n)
 local d=n%256;n=math.floor(n/256);local c=n%256;n=math.floor(n/256);local b=n%256
 return table.concat({math.floor(n/256),b,c,d},'.')
end
local function ipv4(s)
 if type(s)~='string' then return nil end
 local address,p=s:match('^([^/]+)/(%d+)$');p=tonumber(p)
 local n=ipnum(address)
 if not n or not integer(p,1,30) then return nil end
 local size=2^(32-p);local first=math.floor(n/size)*size
 if n==first or n==first+size-1 or n<16777216 or n>=3758096384 or math.floor(n/2^24)==127
  or math.floor(n/65536)==43518 then return nil end -- 169.254/16 link-local
 return {address=address,n=n,first=first,last=first+size-1,prefix=ipstr(first)..'/'..p}
end
local function contains(net,s)
 local n=ipnum(s)
 return n and n>net.first and n<net.last
end
local function distinct(a,b) return a.last<b.first or b.last<a.first end
local function index(n) return integer(n,1,2147483647) end
local function range(s)
 if type(s)~='string' then return nil end
 local address,p=s:match('^([^/]+)/(%d+)$')
 if not address then address,p=s,32 end
 p=tonumber(p);local n=ipnum(address)
 if not n or not integer(p,0,32) then return nil end
 local size=2^(32-p);local first=math.floor(n/size)*size
 return {first=first,last=first+size-1}
end
local function no_overlap(routes,lan,wan)
 for _,r in ipairs(routes) do
  if type(r)~='table' then return false end
  if r.dst~='default' and r.dst~='0.0.0.0/0' and r.dst~=lan.prefix and r.dst~=wan.prefix then
   local net=range(r.dst)
   if not net or not distinct(net,lan) or not distinct(net,wan) then return false end
  end
 end
 return true
end
local function portname(n) return type(n)=='string' and n:match('^lan[234]$') and n or nil end
local function mark(s) return string.format('0x%08x',s*65536) end
local function connected(r,dev,prefix,prefsrc,metric)
 return type(r)=='table' and r.dst==prefix and r.dev==dev and (r.type or 'unicast')=='unicast'
  and r.scope=='link' and not r.gateway and not r.multipath and not r.nhid and (r.metric or 0)==(metric or 0)
  and (not r.prefsrc or r.prefsrc==prefsrc) and (not r.flags or next(r.flags)==nil)
end
local function mac(s)
 if type(s)~='string' or not s:match('^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$') then return nil end
 if tonumber(s:sub(1,2),16)%2~=0 or s=='00:00:00:00:00:00' then return nil end
 return s:lower()
end
local function link(x,n)
 return type(x)=='table' and x.name==n and index(x.ifindex) and x.carrier==1
end
local function gateway_mac(entries,port,ip)
 if type(entries)~='table' then return nil end
 local found
 for _,n in ipairs(entries) do
  if type(n)~='table' then return nil end
  if n.dst==ip then
   if found or n.dev~=port or not mac(n.lladdr) or type(n.state)~='table' or #n.state~=1
    or not ({REACHABLE=true,STALE=true,DELAY=true,PROBE=true})[n.state[1]] then return nil end
   found=mac(n.lladdr)
  end
 end
 return found
end
local function exact_connected(routes,dev,prefix,ip,metric)
 local found=0
 for _,r in ipairs(routes or {}) do
  if type(r)~='table' then return false end
  if r.dst==prefix then
   if not connected(r,dev,prefix,ip,metric) then return false end
   found=found+1
  end
 end
 return found==1
end
-- Observe all data independently from netifd/route/link/board records.
-- selected is the health-evaluated controller WAN2 record; snapshot includes
-- exact UCI ownership, bridge/link snapshot, addresses, and current main FIB.
-- No shell interpolation from unvalidated names. Any unknown stays software.
function M.qualify(profile,selected,main,s)
 if type(profile)~='table' or profile.board~='nokia,xg-040g-md-ubi'
  or profile.variant~='standard' or profile.soc~='an7581' or profile.management_port~='lan1'
  or profile.wan2_max~=1 then return nil,'board' end
 if type(selected)~='table' or type(main)~='table' or main.interface~='wan'
  or not integer(main.slot,1,8) or not integer(selected.slot,1,8) or main.slot==selected.slot
  or selected.health~='up' or type(selected.interface)~='string' then return nil,'route' end
 local port=portname(selected.interface:match('^wan_(lan[234])$'))
 if not port then return nil,'source' end
 local p
 for _,x in ipairs(profile.ports or {}) do if x.device==port then p=x end end
 if not p or p.domain~='integrated-dsa' or p.mac~='GMAC1/GSW' or p.management~=false
  or p.wan2_candidate~=true or p.dsa_index~=tonumber(port:sub(4)) then return nil,'port' end
 local i=selected.identity
 if type(i)~='table' or i.interface~=selected.interface or i.proto~='dhcp' or i.device~=port
  or selected.device~=port or i.lower~=port or i.carrier~=1 or not index(i.ifindex)
  or i.ifindex~=i.lower_ifindex or i.vlan~=nil or i.session~=nil then return nil,'netifd' end
 local wan=ipv4(i.ipv4)
 if not wan or not contains(wan,i.gateway) or i.gateway==wan.address or selected.gateway~=i.gateway then return nil,'address' end
 if type(s)~='table' or s.owner~=selected.interface or s.graphite_port~=port
  or s.graphite_bridge~='br-lan' or s.proto~='dhcp' or s.uci_device~=port
  or s.wan_metric~=600+10*tonumber(port:sub(4))
  or s.wan_nat~=true or s.lan_forward~=true or s.port_conflict~=false
  or s.foreign_flowtable~=false or s.extra_hooks~=false or s.npu_attached~=false
  or s.ppe_qualified~=true then return nil,'ownership' end
 local b,l,w=s.bridge,s.lan1,s.wan2
 if type(b)~='table' or b.name~='br-lan' or not index(b.ifindex) or b.vlan_filtering~=0
  or type(b.members)~='table' or b.members.lan1~=true or b.members[port]~=nil
  or not link(l,'lan1') or l.master~=b.ifindex
  or not link(w,port) or w.master~=nil or w.ifindex~=i.ifindex or not index(w.iflink)
  or w.iflink==w.ifindex or type(w.switch_id)~='string' or #w.switch_id<1
  or type(s.conduit)~='table' or not model.name(s.conduit.name) or s.conduit.ifindex~=w.iflink or not link(s.conduit,s.conduit.name)
  or b.ifindex==l.ifindex or b.ifindex==w.ifindex or l.ifindex==w.ifindex then return nil,'physical' end
 local gwmac=gateway_mac(s.gateway_neighbours,port,i.gateway)
 if not gwmac or not mac(w.mac) or not mac(l.mac) or not mac(b.mac) then return nil,'neighbor' end
 local lan=ipv4(b.ipv4)
 if not lan or w.ipv4~=i.ipv4 or not distinct(lan,wan) then return nil,'subnet' end
 if type(s.main_routes)~='table' or not exact_connected(s.main_routes,'br-lan',lan.prefix,lan.address)
  or not exact_connected(s.main_routes,port,wan.prefix,wan.address,s.wan_metric) or not no_overlap(s.main_routes,lan,wan) then return nil,'main-connected' end
 local result={slot=selected.slot,table=18100+selected.slot,wan=port,wanidx=w.ifindex,
  lan='br-lan',lanidx=b.ifindex,lanport='lan1',lanportidx=l.ifindex,conduitidx=w.iflink,
  lan_prefix=lan.prefix,lan_ip=lan.address,wan_prefix=wan.prefix,wan_ip=wan.address,gateway=i.gateway,
  mark=mark(selected.slot),main_slot=main.slot,gateway_mac=gwmac,wan_mac=mac(w.mac),lan_mac=mac(b.mac)}
 -- Signature excludes policy weights, latency and DHCP remaining duration.
 result.signature=table.concat({result.slot,result.main_slot,result.wan,result.wanidx,result.lanidx,
  result.lanportidx,result.conduitidx,w.switch_id,result.lan_prefix,result.lan_ip,
  result.wan_prefix,result.wan_ip,result.gateway,gwmac,mac(w.mac),mac(l.mac),mac(b.mac)},':')
 return result
end
-- Reverse nft_flow_route() copies skb mark, even when looking back toward
-- the original source. Supply the LAN connected route in the marked FIB
-- before admission; never modify the main FIB or install an unscoped fallback.
function M.route_command(i,operation)
 assert(operation=='replace' or operation=='del')
 assert(type(i)=='table' and integer(i.table,18101,18108) and model.cidr(i.lan_prefix)
  and i.lan_prefix:find('/',1,true) and i.lan=='br-lan' and model.ip(i.lan_ip))
 return 'ip -4 route '..operation..' '..i.lan_prefix..' dev br-lan scope link table '..i.table
end
function M.check_slot_fib(i,routes)
 if type(i)~='table' or type(routes)~='table' or #routes~=2 then return false end
 for _,r in ipairs(routes) do
  if type(r)~='table' then return false end
  for _,f in ipairs(r.flags or {}) do if f=='linkdown' then return false end end
 end
 if not model.route_equal(routes,{type='unicast',dev=i.wan,gateway=i.gateway}) then return false end
 return exact_connected(routes,i.lan,i.lan_prefix,i.lan_ip)
end
-- Physical hook paths: existing PON path remains unchanged. Known pinned
-- nft_dev_forward_path rejects a discovered path not present in hook devices,
-- so a client behind a different LAN port remains on ordinary software NAT.
function M.devices(i,pon)
 assert(i.lanport=='lan1' and portname(i.wan))
 return pon and {'lan1','pon0',i.wan} or {'lan1',i.wan}
end
-- Exact ORIGINAL-direction TCP/UDP packet, after prior ESTABLISHED return
-- traffic. It carries the WAN2 policy mark and already has SNAT status.
-- Do not mark replies before forward or touch CT marks inside admission.
function M.admit(i,ft)
 assert(i.lan=='br-lan' and portname(i.wan) and index(i.lanidx) and index(i.wanidx)
  and integer(i.slot,1,8) and i.mark==mark(i.slot) and model.cidr(i.lan_prefix)
  and type(ft)=='string' and ft:match('^[a-z_]+$'))
 return 'meta nfproto ipv4 meta iif '..i.lanidx..' iifname "br-lan" meta oif '..i.wanidx..' oifname "'..i.wan..'" ip saddr '..i.lan_prefix
 ..' ct zone 0 ct direction original ct state established ct status seen-reply ct status snat ct status & dnat == 0 ct mark == '..i.mark..' meta mark == '..i.mark
 ..' meta l4proto { tcp, udp } flow add @'..ft
end
-- Rule-only candidate in existing r6 PON renderer style. The older table
-- uses a full-table fence; route-epoch owner must instead use admit() and
-- devices() under its own exact table API and freeze/drain ordering.
-- Historical standalone z90/z91/z92 benchmark driver is optical-down and
-- not the existing production-derived scoped fence ABI. Never use it here.
function M.render_r6_table(i,pon)
 assert(type(pon)=='table' and pon.slot==i.main_slot and pon.lan=='br-lan'
  and pon.wan=='pppoe-wan' and pon.lanport=='lan1' and pon.ponport=='pon0')
 local text=model.render_ppe(pon.lan,pon.wan,pon.lanport,pon.ponport,pon.slot)
 text=text:gsub('devices = { "lan1", "pon0" }','devices = { "lan1", "pon0", "'..i.wan..'" }',1)
 assert(text:find('"pon0", "'..i.wan..'"',1,true))
 local p=assert(text:find('\n }',1,true))
 return text:sub(1,p-1)..'\n  '..M.admit(i,'ft')..text:sub(p)
end
return M
