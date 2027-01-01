-- SPDX-License-Identifier: MIT
-- Local management certificate profile and exact independent ingress guard.
local M={}
local function need(v,e)if not v then error(e,0)end return v end
local function list(v)if type(v)=='table'then return v end local a={}if type(v)=='string'then for s in v:gmatch('%S+')do a[#a+1]=s end end return a end
function M.host(v)
 if type(v)~='string' or #v<1 or #v>253 or v~=v:lower() or not v:match('^[a-z0-9]') or not v:match('[a-z0-9]$') or v:find('%.%.') or v:find('[^a-z0-9.%-]')then return nil end
 for s in v:gmatch('[^.]+')do if #s>63 or not s:match('^[a-z0-9]') or not s:match('[a-z0-9]$')then return nil end end
 return v
end
function M.ip4(v)
 if type(v)~='string'or not v:match('^%d+%.%d+%.%d+%.%d+$')then return nil end
 local ip=require('luci.ip').IPv4(v);if not ip or ip:string()~=v then return nil end
 local a,b=v:match('^(%d+)%.(%d+)%.');a,b=tonumber(a),tonumber(b)
 return (a==10 or a==172 and b>=16 and b<=31 or a==192 and b==168)and v or nil
end
function M.ip6(v)
 if type(v)~='string'or #v>45 or v:lower():sub(1,2)~='fd' or v:find('[^a-fA-F0-9:]')then return nil end
 local ip=require('luci.ip').IPv6(v);return ip and ip:string()or nil
end
-- Separate LAN from WAN even if an operator has created IPTV/transparent
-- bridges. Runtime bridge members must be board LAN Ethernet or a verified
-- netifd LAN AP; an attached PON/WAN, virtual/VLAN or unknown member is unsafe.
local function safe_dev(n)return type(n)=='string'and#n<=15 and n:match('^[A-Za-z0-9_-]+$')~=nil end
local function contains(v,n)for _,x in ipairs(list(v))do if x==n then return true end end return false end
function M.topology(o)
 need(type(o)=='table'and type(o.board)=='table'and type(o.board.network)=='table'and type(o.network)=='table'and type(o.members)=='table'and type(o.zones)=='table'and type(o.ifaces)=='table'and o.vlan=='0','topology')
 local b=o.board.network;local boardlan,boardwan={},{}
 for _,n in ipairs(list(type(b.lan)=='table'and(b.lan.ports or b.lan.device)))do if safe_dev(n)then boardlan[n]=true end end
 for _,n in ipairs(list(type(b.wan)=='table'and(b.wan.ports or b.wan.device)))do if safe_dev(n)then boardwan[n]=true end end
 boardwan.pon0=true
 local br,lan
 for _,r in ipairs(o.network)do
  if r['.type']=='device'and r.name=='br-lan'then need(not br,'topology');br=r end
  if r['.type']=='interface'and r['.name']=='lan'then need(not lan,'topology');lan=r end
 end
 need(br and br.type=='bridge'and(not br.vlan_filtering or br.vlan_filtering=='0')and lan and lan.device=='br-lan'and lan.proto=='static'and not lan.ifname,'topology')
 local configured,actual={},{};local cnt=#list(br.ports)
 need(cnt>=1 and cnt<=16 and #o.members>=1 and #o.members<=24,'topology')
 for _,n in ipairs(list(br.ports))do need(safe_dev(n)and boardlan[n]and not boardwan[n]and not configured[n],'topology');configured[n]=true end
 for _,q in ipairs(o.members)do
  local n=q.name;need(safe_dev(n)and not actual[n]and not boardwan[n],'topology')
  need((configured[n]and q.ethernet==true)or(q.ap==true and q.wifi==true),'topology');actual[n]=true
 end
 for n in pairs(configured)do need(actual[n],'topology')end
 local function risky(x)
  for _,n in ipairs(list(x))do
   need(type(n)=='string','topology')
   if n=='br-lan'or n=='@lan'or n:match('^br%-lan%.')then return true end
   for k in pairs(actual)do if n==k or n:sub(1,#k+1)==k..'.'then return true end end
  end
  return false
 end
 for _,r in ipairs(o.network)do if r~=br and r~=lan and (r['.type']=='device'or r['.type']=='interface'or r['.type']=='bridge-vlan')then
  need(not risky(r.device)and not risky(r.ifname)and not risky(r.ports),'topology')
 end end
 local lc=0
 for _,r in ipairs(o.ifaces)do
  if r.interface=='lan'then lc=lc+1;need(r.device=='br-lan'and r.l3_device=='br-lan','topology')
   for _,route in ipairs(r.route or {})do need(tonumber(route.mask)~=0 and route.target~='0.0.0.0'and route.target~='::','topology')end
  else need(not risky(r.device)and not risky(r.l3_device),'topology')end
 end
 need(lc==1,'topology')
 local zc=0
 for _,z in ipairs(o.zones)do
  if z.name=='lan'then zc=zc+1;need(#list(z.network)==1 and contains(z.network,'lan')and #list(z.device)==0 and #list(z.subnet)==0,'topology')
  else need(not contains(z.network,'lan')and not risky(z.device),'topology')
   for _,n in ipairs(list(z.device))do need(type(n)=='string'and not n:find('[*+]'),'topology')end
  end
 end
 need(zc==1,'topology');return true
end
function M.spec(lan,network,host,dns)
 need(type(lan)=='table' and lan.up==true and lan.l3_device=='br-lan'and network and network.device=='br-lan'and network.proto=='static','lan')
 local v4,v6={},{}
 local function add(dst,v,fn)if type(v)=='string'then local x=fn(v);if x then dst[x]=true end end end
 for _,a in ipairs(lan['ipv4-address']or{})do add(v4,a.address,M.ip4)end
 for _,a in ipairs(lan['ipv6-address']or{})do add(v6,a.address,M.ip6)end
 for _,a in ipairs(lan['ipv6-prefix-assignment']or{})do if type(a['local-address'])=='table'then add(v6,a['local-address'].address,M.ip6)end end
 local function keys(t)local a={}for k in pairs(t)do a[#a+1]=k end table.sort(a);return a end
 local a,b=keys(v4),keys(v6);need(#a==1 and #b<=1,'lan')
 local p={ips={a[1]},names={},listeners={a[1]..':443'}}
 if b[1]then p.ips[2]=b[1];p.listeners[2]='['..b[1]..']:443'end
 host=M.host(type(host)=='string'and host:lower()or '')
 if host and not host:find('.',1,true)and type(dns)=='table'then
  local d=M.host(type(dns.domain)=='string'and dns.domain:lower()or '')
  if d and dns.local_=='/'..d..'/' and dns.expandhosts=='1'and dns.add_local_hostname~='0' and M.host(host..'.'..d)then p.names={host..'.'..d,host}end
 end
 return p
end
function M.validate(p)
 if type(p)~='table'or type(p.ips)~='table'or #p.ips<1 or #p.ips>2 or not M.ip4(p.ips[1])or type(p.listeners)~='table'or#p.listeners~=#p.ips or p.listeners[1]~=p.ips[1]..':443' then return false end
 if #p.ips==2 and (M.ip6(p.ips[2])~=p.ips[2]or p.listeners[2]~='['..p.ips[2]..']:443')then return false end
 if type(p.names)~='table'or(#p.names~=0 and #p.names~=2)then return false end
 if #p.names==2 and (not M.host(p.names[1])or not M.host(p.names[2])or p.names[2]:find('.',1,true)or p.names[1]:sub(1,#p.names[2]+1)~=p.names[2]..'.')then return false end
 return true
end
local function eq(a,b)if #a~=#b then return false end for i,v in ipairs(a)do if v~=b[i]then return false end end return true end
function M.same(a,b)return M.validate(a)and M.validate(b)and eq(a.ips,b.ips)and eq(a.names,b.names)and eq(a.listeners,b.listeners)end
function M.listeners(config,p)return type(config)=='table'and M.validate(p)and eq(list(config.listen_https),p.listeners)end
function M.http(config,p)
 if config.home~='/www'or config.no_ubusauth and config.no_ubusauth~='0'or config.enabled=='0'or config.vrf and config.vrf~=''then return false end
 for _,v in ipairs(list(config.listen_http))do if v=='0.0.0.0:80'or v==p.listeners[1]:gsub(':443$',':80')then return true end end return false
end
function M.extension(p)
 need(M.validate(p),'profile')
 local san={}for _,s in ipairs(p.names)do san[#san+1]='DNS:'..s end for _,s in ipairs(p.ips)do san[#san+1]='IP:'..s end
 return '[server]\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\nsubjectAltName='..table.concat(san,',')..'\n'
end
local comment='ponwrt-managed-tls-v1'
function M.guard_rule(ip)
 local proto=M.ip4(ip)and 'ip'or M.ip6(ip)and 'ip6' or nil;need(proto,'profile')
 return proto..' daddr '..ip..' tcp dport 443 iifname != "br-lan" iifname != "lo" drop comment "'..comment..'"'
end
function M.guard_text(ips,replace)
 need(type(ips)=='table'and #ips>0 and #ips<=4,'guard')
 local t={replace and 'delete table inet ponwrt_mgmt_tls\n'or '', 'table inet ponwrt_mgmt_tls {\n chain ponwrt_input {\n  type filter hook input priority -10; policy accept;\n'}
 for _,ip in ipairs(ips)do t[#t+1]='  '..M.guard_rule(ip)..'\n'end
 t[#t+1]=' }\n}\n';return table.concat(t)
end
-- Deliberately fail closed on non-owned or unexpected nft formatting/rules.
-- nft -nn list table output has canonical numeric addresses and rule order.
function M.guard_parse(raw)
 if type(raw)~='string'or#raw>8192 then return nil end
 local l={};for x in raw:gmatch('[^\r\n]+')do x=x:match('^%s*(.-)%s*$'):gsub('%s+',' ');if x~=''then l[#l+1]=x end end
 if #l<6 or #l>9 or l[1]~='table inet ponwrt_mgmt_tls {'or l[2]~='chain ponwrt_input {'or(l[3]~='type filter hook input priority -10; policy accept;'and l[3]~='type filter hook input priority filter - 10; policy accept;')or l[#l-1]~='}'or l[#l]~='}'then return nil end
 local out,seen={},{}
 for i=4,#l-2 do
  local proto,ip=l[i]:match('^(ip6?) daddr ([0-9a-f:.]+) ')
  if not proto or not(ip==M.ip4(ip)or ip==M.ip6(ip))or l[i]~=M.guard_rule(ip)or seen[ip]then return nil end
  seen[ip]=true;out[#out+1]=ip
 end
 if #out<1 or #out>4 then return nil end
 table.sort(out);return out
end
function M.union(a,b)local s,out={},{};for _,l in ipairs({a or{},b or{}})do for _,v in ipairs(l)do if not s[v]then s[v]=true;out[#out+1]=v end end end table.sort(out);return out end
function M.cover(guard,ips)if not guard then return false end local s={}for _,v in ipairs(guard)do s[v]=true end for _,v in ipairs(ips)do if not s[v]then return false end end return true end
function M.time_valid(marker,now,up)
 if type(marker)~='string'or #marker>128 then return false end
 local epoch,mono,stratum=marker:match('^(%d+) (%d+) (%d+)%s*$');epoch,mono,stratum=tonumber(epoch),tonumber(mono),tonumber(stratum)
 return epoch and mono and stratum and stratum>=2 and stratum<=15 and epoch>=1796083200 and now>=1796083200 and now<4102444800 and up>=mono and up-mono<=86400 and math.abs((now-epoch)-(up-mono))<=120 or false
end
return M
