-- SPDX-License-Identifier: MIT
-- Bounded, router-local ARP/NDP refresh. Never scan an address range or
-- accept a browser-supplied address. Only a successful kernel neighbour
-- observation is subsequently displayed by the existing inventory.
local M={}
local PERIOD,MAX,PER_DEVICE=90,48,8
local function device(v)return type(v)=='string' and #v<=15 and v:match('^[%w_.:%-]+$') and v or nil end
local function mac(v)
 if type(v)~='string' then return nil end
 v=v:lower()
 if v:match('^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$') and v~='00:00:00:00:00:00' and tonumber(v:sub(1,2),16)%2==0 then return v end
end
local function ip4(v)
 if type(v)~='string' or #v>15 then return nil end
 local a,b,c,d=v:match('^(%d+)%.(%d+)%.(%d+)%.(%d+)$')
 if not a then return nil end
 a,b,c,d=tonumber(a),tonumber(b),tonumber(c),tonumber(d)
 if a<1 or a==127 or a>=224 or math.max(b,c,d)>255 then return nil end
 return a*16777216+b*65536+c*256+d,table.concat({a,b,c,d},'.')
end
local function ip6(v)
 if type(v)~='string' or #v>39 or v:find('[^%x:]') or v:find(':::',1,true) then return nil end
 local sep=v:find('::',1,true);if sep and v:find('::',sep+2,true) then return nil end
 local a,b={},{}
 local function words(s,t)
  if s:sub(1,1)==':' or s:sub(-1)==':' then return false end
  for x in s:gmatch('[^:]+') do if #x>4 then return false end;t[#t+1]=tonumber(x,16) end
  return true
 end
 if not words(sep and v:sub(1,sep-1) or v,a) or not words(sep and v:sub(sep+2) or '',b) then return nil end
 local gap=8-#a-#b;if sep then if gap<1 then return nil end;for _=1,gap do a[#a+1]=0 end elseif gap~=0 then return nil end
 for _,x in ipairs(b) do a[#a+1]=x end
 if not(a[1]>=0x2000 and a[1]<0x4000 or a[1]>=0xfc00 and a[1]<0xfe00) then return nil end
 local p,s={},{}
 for i=1,4 do p[i]=string.format('%x',a[i]);s[i]=string.format('%04x',a[i+4]) end
 return table.concat(p,':'),table.concat(s)
end
local function suffix(v)
 if type(v)~='string' then return nil end
 v=v:gsub('^::','')
 if #v<1 or #v>16 or v:find('[^%x]') then return nil end
 v=string.rep('0',16-#v)..v:lower()
 if v=='0000000000000000' then return nil end
 return v
end
local function combine(p,s)
 if not p or not s then return nil end
 return p..':'..s:sub(1,4)..':'..s:sub(5,8)..':'..s:sub(9,12)..':'..s:sub(13,16)
end
local function eui(m)
 local a,b,c,d,e,f=m:match('^(%x%x):(%x%x):(%x%x):(%x%x):(%x%x):(%x%x)$')
 if not a then return nil end
 a=tonumber(a,16);a=a%4>=2 and a-2 or a+2
 return string.format('%02x',a)..b..c..'fffe'..d..e..f
end
local function values(v) return type(v)=='table' and v or type(v)=='string' and {v} or {} end
-- Router addresses come from ip -j address show. Restrict IPv4 to the actual
-- attached subnet; construct IPv6 candidates only in the /64 of a currently
-- assigned LAN GUA/ULA. Even a /60 interface yields its real SLAAC /64.
function M.plan(devices,addresses,leases,hosts,epoch)
 local networks,local4,local6={}, {}, {}
 for _,r in ipairs(addresses or {}) do
  local d=device(r.ifname)
  if d then
   local n={v4={},v6={}};networks[d]=n
   for _,a in ipairs(r.addr_info or {}) do
    local x,mask=ip4(a['local']),tonumber(a.prefixlen)
    if x then local4[x]=true;if mask and mask>=8 and mask<=30 and mask%1==0 then local block=2^(32-mask);n.v4[#n.v4+1]={start=math.floor(x/block)*block,block=block} end end
    local p,s=ip6(a['local'])
    if p then local6[p..':'..s]=true;if mask and mask>=48 and mask<=64 and mask%1==0 then n.v6[p]=true end end
   end
  end
 end
 local known,byMac={},{}
 for _,d in ipairs(devices or {}) do
  local m,iface=mac(d.mac),device(d.device)
  if m and iface and networks[iface] and d.network=='lan' and not d.ambiguous then
   local k=iface..'/'..m
   if not known[k] then known[k]={d=d,m=m,iface=iface,n=networks[iface],rows={},seen={}};if byMac[m]~=nil then byMac[m]=false else byMac[m]=known[k] end end
  end
 end
 local function add(x,a,priority)
  if not x or type(a)~='string' then return end
  local v,canon=ip4(a);local fam
  if v then
   if local4[v] then return end
   local onlink=false;for _,b in ipairs(x.n.v4) do if v>b.start and v<b.start+b.block-1 then onlink=true;break end end
   if not onlink then return end;fam=4
  else
   local p,s=ip6(a)
   if not p or not x.n.v6[p] or local6[p..':'..s] or s=='0000000000000000' then return end
   canon=combine(p,s);fam=6
  end
  if x.seen[canon] then return end
  x.seen[canon]=true;x.rows[#x.rows+1]={ip=canon,dev=x.iface,family=fam,priority=priority}
 end
 local function candidate6(x,s,prio)
  if not x or not s then return end
  local ps={};for p in pairs(x.n.v6) do ps[#ps+1]=p end;table.sort(ps)
  for _,p in ipairs(ps) do add(x,combine(p,s),prio) end
 end
 -- Prioritize newly discoverable explicit addresses and static suffixes.
 for _,h in ipairs(hosts or {}) do
  local ms=values(h.mac);local m=#ms==1 and mac(ms[1]);local x=m and byMac[m]
  if x and (h.interface==nil or h.interface=='lan') and h.ignore~='1' and h.ignore~=true then
   add(x,h.ip,1);candidate6(x,suffix(h.hostid),1)
  end
 end
 for _,v in ipairs(leases and leases.dhcp_leases or {}) do local x=byMac[mac(v.macaddr) or ''];if x then add(x,v.ipaddr,1) end end
 for _,v in ipairs(leases and leases.dhcp6_leases or {}) do
  local x=byMac[mac(v.macaddr) or '']
  if x then for _,a in ipairs(values(v.ip6addrs or v.ip6addr or v.ipaddr)) do if type(a)=='string' then add(x,a:match('^([^/]+)'),1) end end end
 end
 local keys={}
 for k,x in pairs(known) do
  keys[#keys+1]=k
  -- Retain currently observed addresses and try the deterministic EUI-64,
  -- plus a known IID across current prefixes. No random IDs or subnet sweep.
  for _,a in ipairs(x.d.ips or {}) do add(x,a,2) end
  local e=eui(x.m);candidate6(x,e,3)
  local n=0
  for _,a in ipairs(x.d.ips or {}) do local _,s=ip6(a);if s and s~=e and n<2 then n=n+1;candidate6(x,s,4) end end
  table.sort(x.rows,function(a,b)return a.priority<b.priority or a.priority==b.priority and a.ip<b.ip end)
 end
 table.sort(keys)
 if #keys==0 then return {} end
 local first=(math.floor((tonumber(epoch) or 0)/PERIOD)%#keys)+1
 local out,seen={},{}
 -- Round-robin across devices, never monopolize the cycle with one device.
 for r=1,PER_DEVICE do
  for i=0,#keys-1 do
   local x=known[keys[(first+i-1)%#keys+1]];local a=x.rows[r]
   if a then local k=a.dev..'/'..a.ip;if not seen[k] then seen[k]=true;out[#out+1]=a;if #out>=MAX then return out end end end
  end
 end
 return out
end
local function uptime()
 local f=io.open('/proc/uptime','r');if not f then return nil end
 local t=f:read(64);f:close();return tonumber(t and t:match('^([%d.]+)'))
end
local function readjson(cmd,limit)
 local J=require('luci.jsonc')
 local f=io.popen('/usr/bin/timeout 3 '..cmd..' 2>/dev/null','r');if not f then return nil end
 local raw=f:read(limit+1);f:close()
 if raw and #raw<=limit then local ok,x=pcall(J.parse,raw);if ok and type(x)=='table' then return x end end
end
local function q(v)return "'"..v.."'" end -- only exact planner-validated numeric IP and interface name
function M.run(out,start)
 local addresses=readjson('/sbin/ip -j address show',512*1024)
 if not addresses then return end
 local leases=readjson('/bin/ubus call luci-rpc getDHCPLeases',512*1024) or {}
 local hosts={}
 pcall(function()
  local c=require('uci').cursor()
  c:foreach('dhcp','host',function(x)if #hosts<512 then hosts[#hosts+1]=x end end)
 end)
 local plan=M.plan(out.devices,addresses,leases,hosts,start)
 local stats={planned=#plan,ipv4=0,ipv6=0,replies=0}
 local nixio=require('nixio')
 local function probe(a)
  local fam=a.family==4 and '-4' or '-6'
  -- Recheck actual route immediately before sending; never gateway, WAN,
  -- VPN, broadcast, local or multicast. Ping is pinned to that interface.
  local routes=readjson('/sbin/ip '..fam..' -j route get '..q(a.ip),8192)
  local r=routes and #routes==1 and routes[1]
  if not(r and r.dev==a.dev and not r.gateway and not r.via and (not r.type or r.type=='unicast')) then return 2 end
  return os.execute('/usr/bin/timeout 0.2s /bin/ping '..fam..' -I '..q(a.dev)..' -c 1 -W 1 -w 1 '..q(a.ip)..' >/dev/null 2>&1')==0 and 0 or 1
 end
 local function count(a,code)
  if code==0 or code==1 then
   if a.family==4 then stats.ipv4=stats.ipv4+1 else stats.ipv6=stats.ipv6+1 end
   if code==0 then stats.replies=stats.replies+1 end
  end
 end
 -- Four independent one-shot children per batch. Keep the same global
 -- packet budget and cooldown, but do not multiply timeout by host count.
 stats.concurrency=4;stats.timeout_ms=200
 for i=1,#plan,4 do
  local t=uptime();if not t or t-start>=56 then break end
  local children={}
  for j=i,math.min(i+3,#plan) do
   local a=plan[j];local pid=nixio.fork()
   if pid==0 then local ok,code=pcall(probe,a);os.exit(ok and code or 2)
   elseif pid and pid>0 then children[#children+1]={pid=pid,a=a}
   else count(a,probe(a)) end
  end
  for _,c in ipairs(children) do
   local _,why,code=nixio.waitpid(c.pid)
   if why=='exited' then count(c.a,code) end
  end
 end
 stats.elapsed=math.max(0,(uptime() or start)-start);return stats
end
-- Single global cooldown, shared by simultaneous authenticated browsers.
-- The child discards inherited CGI/RPC standard I/O before doing any work.
function M.kick(out)
 if type(out)~='table' or not out.complete or #out.devices==0 then return end
 local nixio,fs=require('nixio'),require('nixio.fs')
 local dir='/tmp/ponwrt-neighbor-probe'
 fs.mkdir(dir,'700')
 local s=fs.lstat(dir)
 if not(s and s.type=='dir' and s.uid==0 and s.modedec==700) then return end
 local lock=dir..'/lock';s=fs.lstat(lock)
 if s and not(s.type=='reg' and s.uid==0 and s.nlink==1 and s.modedec==600) then return end
 local fd=nixio.open(lock,'a','600');if not fd then return end
 s=fs.lstat(lock)
 if not(s and s.type=='reg' and s.uid==0 and s.nlink==1 and s.modedec==600) or not fd:lock('tlock',0) then fd:close();return end
 local now=uptime();local stamp=dir..'/last';local f=io.open(stamp,'r');local last=f and tonumber(f:read(32));if f then f:close() end
 if not now or last and last<=now and now-last<PERIOD then fd:close();return end
 f=io.open(stamp,'w');if not f then fd:close();return end
 f:write(string.format('%.2f',now));f:close()
 local pid=nixio.fork()
 if pid==0 then
  fd:close();local null=nixio.open('/dev/null','r+')
  if null then
   local ok=nixio.dup(null,nixio.stdin) and nixio.dup(null,nixio.stdout) and nixio.dup(null,nixio.stderr)
   null:close();if ok then local good,stats=pcall(M.run,out,now);if good and stats then local f=io.open(dir..'/last-result','w');if f then f:write(require('luci.jsonc').stringify(stats));f:close() end end end
  end
  os.exit(0)
 end
 fd:close()
end
return M
