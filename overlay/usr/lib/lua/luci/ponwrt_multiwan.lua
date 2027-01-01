-- SPDX-License-Identifier: MIT
-- Graphite's conservative IPv4 strategy controller. Algorithms and isolated
-- mark allocation inspired by GPL-2.0-or-later Airoha Multi-WAN 2.4.0,
-- commit 703dbb3e5db1424d5c8fa4bf25d6745cc8e9d143; independent implementation.
local M={}
local function int(v,a,b) return type(v)=='number' and v%1==0 and v>=a and v<=b end
function M.name(v) return type(v)=='string' and #v<=32 and v:match('^[A-Za-z0-9_][A-Za-z0-9_.%-]*$')~=nil end
function M.ip(v)
 if type(v)~='string' then return false end
 local a,b,c,d=v:match('^(%d+)%.(%d+)%.(%d+)%.(%d+)$')
 if not a then return false end
 for _,n in ipairs{a,b,c,d} do if #n>3 or tonumber(n)>255 or tostring(tonumber(n))~=n then return false end end
 return true
end
function M.cidr(s)
 if s=='' then return true end
 if M.ip(s) then return true end
 if type(s)~='string' then return false end
 local ip,p=s:match('^([^/]+)/(%d+)$')
 return ip and M.ip(ip) and int(tonumber(p),0,32) and tostring(tonumber(p))==p
end
local function array(t,max)
 if type(t)~='table' or #t>max then return false end
 for k in pairs(t) do if not int(k,1,#t) then return false end end
 return true
end
function M.validate(q)
 if type(q)~='table' or type(q.enabled)~='boolean' or not ({weighted=true,failover=true,latency=true})[q.mode] or not array(q.links,5) or not array(q.rules,0) then return false end
 if q.carrier_preference~=nil and type(q.carrier_preference)~='boolean' then return false end
 if q.enabled and #q.links<1 then return false end
 local seen,slots={},{}
 for _,l in ipairs(q.links) do
  if type(l)~='table' or not M.name(l.interface) or seen[l.interface] or not int(l.weight,1,100) or not int(l.priority,1,100) then return false end
  if l.carrier~=nil and not ({mobile=true,unicom=true,telecom=true,other=true})[l.carrier] then return false end
  if l.slot~=nil then if not int(l.slot,1,8) or slots[l.slot] then return false end;slots[l.slot]=true end
  seen[l.interface]=true
 end
 for _,r in ipairs(q.rules) do
  if type(r)~='table' or not seen[r.interface] or not M.cidr(r.source) or not M.cidr(r.destination) or not ({all=true,tcp=true,udp=true})[r.protocol] or not int(r.port,0,65535) or (r.port~=0 and r.protocol=='all') then return false end
 end
 return true
end
-- Preserve legacy drafts for recovery; enforce the current release's physical
-- policy separately when activating. Slot identities are intentionally stable.
function M.uplink(v)
 return v=='wan' or v=='ponwrt_cellular' or (type(v)=='string' and v:match('^wan_lan[2-9]$')~=nil)
end
function M.dual(q)
 if #q.links~=2 then return false end
 local main,second=false,false
 for _,l in ipairs(q.links) do
  if l.interface=='wan' then main=true
  elseif M.uplink(l.interface) then second=true
  else return false end
 end
 return main and second
end
function M.pool(links,mode,carrier)
 local active={}
 for i,l in ipairs(links) do if l.health=='up' and (not carrier or l.carrier==carrier) then active[#active+1]={i=l.slot or i,weight=l.weight,priority=l.priority,latency=l.latency or math.huge} end end
 if mode~='weighted' then
  table.sort(active,function(a,b)
   if mode=='latency' and a.latency~=b.latency then return a.latency<b.latency end
   if a.priority~=b.priority then return a.priority<b.priority end
   return a.i<b.i
  end)
  if #active>0 then return {active[1]} end
 end
 return active
end
-- Compare observed kernel FIB, not merely the previously generated command.
-- Policy weights, operator and latency never form a forwarding identity.
function M.route_intent(l)
 if not l or l.health~='up' or not M.name(l.device) then return {type='blackhole'} end
 local gateway=l.gateway
 if gateway=='0.0.0.0' or gateway=='' then gateway=nil end
 return {type='unicast',dev=l.device,gateway=gateway}
end
function M.route_equal(routes,want)
 if type(routes)~='table' then return false end
 local default
 for _,r in ipairs(routes) do
  if r.dst=='default' or r.dst=='0.0.0.0/0' then
   if default then return false end
   default=r
  end
 end
 if not default then return false end
 local r=default
 if (r.type or 'unicast')~=want.type or (r.metric or 0)~=0 or r.multipath or r.nhid or r.prefsrc then return false end
 if want.type=='blackhole' then return r.dev==nil and r.gateway==nil end
 if r.dev~=want.dev or r.gateway~=want.gateway then return false end
 local onlink=false
 for _,f in ipairs(r.flags or {}) do if f=='onlink' then onlink=true elseif f~='linkdown' then return false end end
 return onlink==(want.gateway~=nil)
end
-- Known data-plane identity fields are canonicalized by the caller. No
-- session ID is invented when netifd has not exposed it.
function M.identity_equal(a,b)
 if not a or not b then return false end
 for _,k in ipairs{'interface','device','ifindex','lower','lower_ifindex','proto','ipv4','gateway','carrier','session','vlan'} do
  if a[k]~=b[k] then return false end
 end
 return true
end
local function mark(i) return string.format('0x%08x',i*65536) end
function M.render(q,lan,bypass,carriers)
 local out={'add table ip ponwrt_mwan','delete table ip ponwrt_mwan','table ip ponwrt_mwan {',
 }
 for _,name in ipairs{'mobile','unicom','telecom'} do
  if q.carrier_preference and carriers and carriers[name] and #carriers[name]>0 then out[#out+1]=' set isp_'..name..' { type ipv4_addr; flags interval; auto-merge; elements = { '..table.concat(carriers[name],', ')..' } }' end
 end
 out[#out+1]=' chain pre { type filter hook prerouting priority mangle + 5; policy accept;'
 local function push(v) out[#out+1]=v end
 -- Preserve unrelated bits. Inbound flows are marked for reply continuity,
 -- never reroute the inbound packet itself.
 for i,l in ipairs(q.links) do if l.device and l.health=='up' then
  push(' iifname "'..l.device..'" ct direction original ct state new ct mark & 0x00ff0000 == 0 ct mark set ct mark & 0xff00ffff | '..mark(l.slot or i))
 end end
 push(' iifname != "'..lan..'" return')
 push(' fib daddr type local return')
 for _,s in ipairs(bypass) do push(' ip daddr '..s..' return') end
 push(' meta mark & 0x0000ffff != 0 return')
 for i=1,8 do push(' ct mark & 0x00ff0000 == '..mark(i)..' meta mark set meta mark & 0xff00ffff | '..mark(i)..' return') end
 push(' ct mark & 0x00ff0000 == '..mark(255)..' meta mark set meta mark & 0xff00ffff | '..mark(255)..' return')
 push(' ct state != new return')
 local function action(i)
  return 'ct mark set ct mark & 0xff00ffff | '..mark(i)..' meta mark set meta mark & 0xff00ffff | '..mark(i)..' return'
 end
 for _,r in ipairs(q.rules) do
  for i,l in ipairs(q.links) do if l.interface==r.interface and l.health=='up' then
   local a={}
   if r.source~='' then a[#a+1]='ip saddr '..r.source end
   if r.destination~='' then a[#a+1]='ip daddr '..r.destination end
   if r.protocol~='all' then a[#a+1]='meta l4proto '..r.protocol end
   if r.port>0 then a[#a+1]=r.protocol..' dport '..r.port end
   push(' '..table.concat(a,' ')..' '..action(l.slot or i))
  end end
 end
 local function dispatch(pool)
  local total=0;for _,p in ipairs(pool) do total=total+p.weight end
  if #pool==1 then push(' '..action(pool[1].i))
  elseif total>0 then
   local bins={};local n=0
   for _,p in ipairs(pool) do bins[#bins+1]=string.format('%d-%d : jump pick%d',n,n+p.weight-1,p.i);if p.weight==1 then bins[#bins]=string.format('%d : jump pick%d',n,p.i) end;n=n+p.weight end
   push(' numgen random mod '..total..' vmap { '..table.concat(bins,', ')..' }')
  else push(' meta mark set meta mark & 0xff00ffff | '..mark(255)..' return') end
 end
 local groups={}
 if q.carrier_preference and carriers then
  for _,name in ipairs{'mobile','unicom','telecom'} do
   local pool=M.pool(q.links,q.mode,name)
   if #pool>0 and carriers[name] and #carriers[name]>0 then
    groups[name]=pool;push(' ip daddr @isp_'..name..' goto route_'..name)
   end
  end
 end
 dispatch(M.pool(q.links,q.mode))
 push(' }')
 for _,name in ipairs{'mobile','unicom','telecom'} do
  if groups[name] then push(' chain route_'..name..' {');dispatch(groups[name]);push(' }') end
 end
 for i,l in ipairs(q.links) do if l.health=='up' then local slot=l.slot or i;push(' chain pick'..slot..' { '..action(slot)..'; }') end end
 push(' chain output { type route hook output priority mangle + 10; policy accept;')
 push(' meta mark & 0x0000ffff != 0 return')
 push(' fib daddr type local return')
 for _,s in ipairs(bypass) do push(' ip daddr '..s..' return') end
 for i=1,8 do push(' ct mark & 0x00ff0000 == '..mark(i)..' meta mark set meta mark & 0xff00ffff | '..mark(i)..' return') end
 -- Only SmartDNS explicitly marks its own upstream sockets. Management, VPN,
 -- unrelated local TCP/UDP, and interface-bound ICMP probes retain native routing.
 push(' meta mark & 0x00ff0000 != 0x00400000 return')
 push(' meta l4proto != { tcp, udp } return')
 push(' ct state != new return')
 for _,name in ipairs{'mobile','unicom','telecom'} do
  if groups[name] then push(' ip daddr @isp_'..name..' goto route_'..name) end
 end
 dispatch(M.pool(q.links,q.mode))
 push(' }');push('}');return table.concat(out,'\n')..'\n'
end

-- Isolated IPv4 PON-only experimental flowtable. Admit *reply* packets
-- after fw4 (forward priority 0): their skb mark is zero, so native
-- nft_flow_route() reverse lookup uses main, while CT retains WAN1 slot.
-- Never add outbound marked packets: the policy table has no LAN route.
function M.render_ppe(lan,wan,lanport,ponport,slot)
 assert(M.name(lan) and M.name(wan) and M.name(lanport) and M.name(ponport) and int(slot,1,8))
 return table.concat({
  'table inet ponwrt_mwan_ppe {',
  ' flowtable ft { hook ingress priority 0; devices = { "'..lanport..'", "'..ponport..'" }; flags offload; }',
  ' chain forward { type filter hook forward priority 20; policy accept;',
  '  meta nfproto ipv4 iifname "'..wan..'" oifname "'..lan..'" ct direction reply ct state established ct status snat ct status & dnat == 0 ct mark == '..mark(slot)..' meta mark == 0 meta l4proto { tcp, udp } flow add @ft',
  ' }',
  '}',''
 },'\n')
end
-- Exactly one live PPPoE session on the qualified lower PON VLAN.
function M.pppoe_session(raw,lower)
 if not M.name(lower) or type(raw)~='string' then return nil end
 local key
 for line in raw:gmatch('[^\n]+') do
  local sid,mac,dev=line:match('^%s*([%x]+)%s+([%x:]+)%s+(%S+)%s*$')
  if dev==lower then
   if #sid~=8 or not tonumber(sid,16) or tonumber(sid,16)==0 or #mac~=17 or not mac:match('^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$') or key then return nil end
   key=sid:lower()..':'..mac:lower()
  end
 end
 return key
end
function M.primary_main_default(routes,wan)
 local best,metric
 if type(routes)~='table' then return false end
 for _,r in ipairs(routes) do
  if r.dst=='default' or r.dst=='0.0.0.0/0' then
   local n=r.metric or 0
   if type(n)~='number' or r.multipath or r.nhid or (r.type and r.type~='unicast') then return false end
   if not metric or n<metric then best=r;metric=n
   elseif n==metric then return false end
  end
 end
 return best~=nil and best.dev==wan
end
-- Only the fw4 native IPv4/IPv6 TCP SYN MSS clamp is harmless when
-- offloading starts after an established SNAT reply. Do not trust a chain
-- name: reject any other match, verdict, operation or unexpected expression.
local function same_shape(a,b)
 if type(a)~=type(b) then return false end
 if type(a)~='table' then return a==b end
 for k,v in pairs(a) do if not same_shape(v,b[k]) then return false end end
 for k in pairs(b) do if a[k]==nil then return false end end
 return true
end
local function native_mss(expr)
 if type(expr)~='table' or #expr~=3 then return false end
 local m=expr[1] and expr[1].match
 if type(m)~='table' or m.op~='==' or type(m.left)~='table' then return false end
 local key=m.left.meta and m.left.meta.key
 if key~='iifname' and key~='oifname' then return false end
 local right=m.right
 if type(right)=='string' then
  if not M.name(right) then return false end
 elseif type(right)=='table' and type(right.set)=='table' and #right.set>0 then
  for _,dev in ipairs(right.set) do if not M.name(dev) then return false end end
  local set_count=0;for _ in pairs(right.set) do set_count=set_count+1 end
  if set_count~=#right.set then return false end
  if not same_shape(right,{set=right.set}) then return false end
 else return false end
 if not same_shape(expr[1],{match={op='==',left={meta={key=key}},right=right}}) then return false end
 return same_shape(expr[2],{match={op='==',left={['&']={{payload={protocol='tcp',field='flags'}},{['|']={'fin','syn','rst'}}}},right='syn'}}) and
        same_shape(expr[3],{mangle={key={['tcp option']={name='maxseg',field='size'}},value={rt={key='mtu'}}}})
end
-- Refuse foreign forwarding/ingress hooks or any other flowtable.
-- OpenWrt also creates native mangle_forward (-150 MSS clamp) and bridge
-- forward (-200). Accept only the exact standard semantics: MSS on SYN;
-- empty bridge hook. Otherwise continue software-only.
function M.ppe_ruleset(data,owned)
 if type(data)~='table' or type(data.nftables)~='table' then return false end
 local fw,mss,br=false,false,false
 for _,x in ipairs(data.nftables) do
  local t=x.flowtable
  if t and (not owned or t.family~='inet' or t.table~='ponwrt_mwan_ppe' or t.name~='ft') then return false end
  local c=x.chain
  if c and (c.hook=='ingress' or c.hook=='forward') then
   if c.family=='inet' and c.table=='fw4' and c.name=='forward' and c.hook=='forward' and tonumber(c.prio)==0 and c.type=='filter' then
    if fw then return false end;fw=true
   elseif c.family=='inet' and c.table=='fw4' and c.name=='mangle_forward' and c.hook=='forward' and tonumber(c.prio)==-150 and c.type=='filter' and c.policy=='accept' then
    if mss then return false end;mss=true
   elseif c.family=='bridge' and c.table=='fw4' and c.name=='forward' and c.hook=='forward' and tonumber(c.prio)==-200 and c.type=='filter' and c.policy=='accept' then
    if br then return false end;br=true
   elseif not (owned and c.family=='inet' and c.table=='ponwrt_mwan_ppe' and c.name=='forward' and c.hook=='forward' and tonumber(c.prio)==20 and c.type=='filter' and c.policy=='accept') then return false end
  end
 end
 for _,x in ipairs(data.nftables) do
  local r=x.rule
  if r and r.family=='inet' and r.table=='fw4' and r.chain=='mangle_forward' and (not mss or not native_mss(r.expr)) then return false end
  if r and r.family=='bridge' and r.table=='fw4' and r.chain=='forward' then return false end
 end
 return fw
end

return M
