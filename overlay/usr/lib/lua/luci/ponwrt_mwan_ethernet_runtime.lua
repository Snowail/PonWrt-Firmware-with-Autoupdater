-- SPDX-License-Identifier: MIT
-- Read-only Ethernet WAN2 observation and narrow owned-route representation.
local M={}
local m=require'luci.ponwrt_multiwan'
local candidate=require'luci.ponwrt_mwan_ethernet_ppe'
local function split(v)
 if type(v)=='table' then return v end
 local out={};for x in tostring(v or ''):gmatch('%S+') do out[#out+1]=x end;return out
end
local function trim(v) return type(v)=='string' and v:match('^%s*(.-)%s*$') or nil end
local function refs(obj,token)
 for k,v in pairs(obj) do if type(k)=='string' and k:sub(1,1)~='.' then
  for _,x in ipairs(split(v)) do if type(x)=='string' then
   x=x:gsub('^@','')
   if x==token or x:sub(1,#token+1)==token..'.' or x:sub(1,#token+1)==token..':' then return true end
  end end
 end end
 return false
end
local function has(v,x) for _,n in ipairs(split(v)) do if n==x then return true end end return false end
local function purelist(v)
 if type(v)~='table' then return false end
 for k in pairs(v) do if type(k)~='number' or k%1~=0 or k<1 or k>#v then return false end end
 return true
end
-- Native wired_apply stores the CLI's @device[N] alias for anonymous
-- UCI bridges. Resolve through libuci, never use an alias as a row key:
-- foreach yields the canonical cfg... section name.
function M.resolve_bridge(c,section)
 if not m.name(section) then
  local n=type(section)=='string' and section:match('^@device%[(%d+)%]$')
  if not n or #n>6 or tostring(tonumber(n))~=n then return nil end
 end
 local row=c:get_all('network',section)
 if type(row)~='table' or row['.type']~='device' or row.name~='br-lan' or row.type~='bridge' or not m.name(row['.name']) then return nil end
 return row['.name']
end
function M.collect(profile,selected,main,io)
 local port=type(selected)=='table' and type(selected.interface)=='string' and selected.interface:match('^wan_(lan[234])$')
 if not port then return nil,'source' end
 local c=io.c;local f=io.fs;local get=function(p) return trim(f.readfile(p)) end
 local function json(cmd)
  local text=io.query(cmd);if not text or #text>262144 then return nil end
  local v=io.parse(text);return type(v)=='table' and v or nil
 end
 local section=M.resolve_bridge(c,c:get('network',selected.interface,'graphite_bridge'))
 if not section or c:get('network',section)~='device' or c:get('network',section,'name')~='br-lan'
  or c:get('network',section,'type')~='bridge' or (c:get('network',section,'vlan_filtering') or '0')~='0'
  or c:get('network','lan')~='interface' or c:get('network','lan','device')~='br-lan'
  or c:get('network','lan','proto')~='static' or c:get('network','lan','disabled')=='1'
  or (c:get('network','lan','ifname') or '')~='' or (c:get('network',selected.interface,'graphite_vlan') or '')~=''
  or not has(c:get('network',section,'ports'),'lan1') or has(c:get('network',section,'ports'),port) then
  return nil,'uci-bridge'
 end
 local conflict=false;local bridges=0
 c:foreach('network',nil,function(row)
  if row['.type']=='device' and row.name=='br-lan' then bridges=bridges+1 end
  if row['.type']=='bridge-vlan' and row.device=='br-lan' then conflict=true end
  if row['.name']~=section and row['.name']~=selected.interface then
   if refs(row,port) or refs(row,selected.interface) then conflict=true end
   if row['.type']=='interface' and row['.name']~='lan' and refs(row,'br-lan') then conflict=true end
  end
 end)
 if bridges~=1 then conflict=true end
 local wan,lan,nat,forward=0,0,false,false
 c:foreach('firewall','zone',function(row)
  if row.name=='wan' then wan=wan+1;nat=row.masq=='1' and has(row.network,selected.interface)
  elseif row.name=='lan' then lan=lan+1 end
  if refs({device=row.device},port) or has(row.device,'+') or (row.name~='wan' and refs(row,selected.interface)) then conflict=true end
 end)
 c:foreach('firewall','forwarding',function(row)
  if row.src=='lan' and row.dest=='wan' and row.enabled~='0' then forward=true end
 end)
 c:foreach('dhcp','dhcp',function(row) if row.interface==selected.interface then conflict=true end end)
 c:foreach('wireless','wifi-iface',function(row) if has(row.network,selected.interface) then conflict=true end end)
 if wan~=1 or lan~=1 or not nat or not forward or not io.native_nat(port) then return nil,'firewall-zone' end
 -- Refuse mirror transactions and foreign TC filters on every participating
 -- physical path. Missing/unsupported TC JSON is not evidence of absence.
 if f.lstat('/tmp/ponwrt-mirror/state') or f.lstat('/tmp/ponwrt-mirror-state') then conflict=true end
 for _,dev in ipairs{'lan1','pon0',port} do for _,dir in ipairs{'ingress','egress'} do
  local rules=json('/usr/bin/timeout 3 /sbin/tc -j filter show dev '..dev..' '..dir)
  if not purelist(rules) or #rules~=0 then conflict=true end
 end end
 if conflict then return nil,'port-conflict' end
 local function oneaddr(name)
  local data=json('ip -4 -j address show dev '..name)
  if not purelist(data) or #data~=1 or data[1].ifname~=name or not purelist(data[1].addr_info) then return nil end
  local result
  for _,a in ipairs(data[1].addr_info) do if a.family=='inet' then
   if result or not m.ip(a['local']) or type(a.prefixlen)~='number' then return nil end
   result=a['local']..'/'..a.prefixlen
  end end
  return result
 end
 local function link(name)
  if not m.name(name) then return nil end
  local base='/sys/class/net/'..name
  local master=f.realpath(base..'/master');local id=master and master:match('/([^/]+)$')
  return {name=name,ifindex=tonumber(get(base..'/ifindex')),iflink=tonumber(get(base..'/iflink')),
   carrier=tonumber(get(base..'/carrier')),mac=get(base..'/address'),
   master=id and tonumber(get('/sys/class/net/'..id..'/ifindex')) or nil,
   master_present=f.lstat(base..'/master')~=nil}
 end
 local b,l,w=link('br-lan'),link('lan1'),link(port)
 if not b or not l or not w or not l.master_present or w.master_present then return nil,'link' end
 b.mac=get('/sys/class/net/br-lan/address');b.ipv4=oneaddr('br-lan');w.ipv4=oneaddr(port)
 b.vlan_filtering=tonumber(get('/sys/class/net/br-lan/bridge/vlan_filtering'));b.members={}
 local ok=pcall(function()
  for n in f.dir('/sys/class/net/br-lan/brif') do if n~='.' and n~='..' then b.members[n]=true end end
 end)
 if not ok then return nil,'bridge-members' end
 -- Same native proof used by Graphite's existing mirror manager. Physical
 -- switch id is the exact OF device path, not a guessed label.
 local dev=f.realpath('/sys/class/net/'..port..'/device')
 local typ=dev and f.readfile(dev..'/of_node/compatible')
 local uevent=f.readfile('/sys/class/net/'..port..'/uevent')
 if not dev or not typ or not typ:find('airoha,en7581-switch\0',1,true)
  or not uevent or not uevent:find('DEVTYPE=dsa\n',1,true) then return nil,'dsa-proof' end
 w.switch_id=dev
 local conduit
 ok=pcall(function()
  for n in f.dir('/sys/class/net') do if m.name(n) and n~=port then
   local x=link(n)
   if x and x.ifindex and x.ifindex==w.iflink then
    if conduit then error('duplicate') end;conduit=x
   end
  end end
 end)
 if not ok or not conduit or conduit.master_present then return nil,'dsa-conduit' end
 return candidate.qualify(profile,selected,main,{
  owner=c:get('network',selected.interface)=='interface' and selected.interface,
  graphite_port=c:get('network',selected.interface,'graphite_port'),
  graphite_bridge=c:get('network',section,'name'),
  uci_device=c:get('network',selected.interface,'device'),proto=c:get('network',selected.interface,'proto'),
  wan_metric=tonumber(c:get('network',selected.interface,'metric') or ''),
  wan_nat=nat,lan_forward=forward,port_conflict=false,foreign_flowtable=not io.firewall_qualified,
  extra_hooks=not io.firewall_qualified,npu_attached=not io.kernel_qualified,ppe_qualified=io.kernel_qualified,
  bridge=b,lan1=l,wan2=w,conduit=conduit,
  -- iproute2 omits dev from JSON when a device filter is supplied.
  -- Read the unfiltered table so gateway_mac can prove exact device
  -- and reject a duplicate gateway address on any other interface.
  gateway_neighbours=json('ip -4 -j neigh show'),
  main_routes=json('ip -4 -j route show table main')})
end
-- The mark table is already owned by the controller. Route protocol 242
-- gives the one extra route an independent deletion identity; never flush.
local function proto(v) return tonumber(v)==242 end
function M.spec(i)
 return {schema='graphite-ethernet-ppe-route-v1',slot=i.slot,table=i.table,lan_prefix=i.lan_prefix,lan='br-lan',lanidx=i.lanidx}
end
function M.valid(s)
 return type(s)=='table' and s.schema=='graphite-ethernet-ppe-route-v1'
  and type(s.slot)=='number' and s.slot%1==0 and s.slot>=1 and s.slot<=8 and s.table==18100+s.slot
  and type(s.lanidx)=='number' and s.lanidx%1==0 and s.lanidx>0
  and s.lan=='br-lan' and type(s.lan_prefix)=='string' and s.lan_prefix:find('/',1,true) and m.cidr(s.lan_prefix) or false
end
function M.same(a,b)
 return M.valid(a) and M.valid(b) and a.slot==b.slot and a.lan_prefix==b.lan_prefix and a.lanidx==b.lanidx
end
function M.route(s,op)
 assert(M.valid(s) and (op=='add' or op=='del'))
 return 'ip -4 route '..op..' '..s.lan_prefix..' dev br-lan scope link proto 242 table '..s.table
end
-- Return exactly owned, absent, or conflict (includes malformed/incomplete FIB).
function M.owned(s,rows)
 if not M.valid(s) or not purelist(rows) then return nil end
 local found=false
 for _,r in ipairs(rows) do
  if type(r)~='table' then return nil end
  if r.dst==s.lan_prefix then
   if found or r.dev~='br-lan' or r.scope~='link' or not proto(r.protocol) or (r.type or 'unicast')~='unicast'
    or r.gateway or r.prefsrc or r.multipath or r.nhid or (r.metric or 0)~=0 or (r.flags and next(r.flags)) then return nil end
   found=true
  end
 end
 return found
end
function M.qualified(i,rows,s)
 return M.same(M.spec(i),s) and M.owned(s,rows)==true and candidate.check_slot_fib(i,rows)
end
return M
