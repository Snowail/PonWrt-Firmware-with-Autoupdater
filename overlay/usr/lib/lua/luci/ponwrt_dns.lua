-- Managed DNS policy: no shell commands, only validated numeric IPs and domain names.
local M={}
M.path='/tmp/ponwrt-dns'
M.endpoint='127.0.0.1#6053'
local function list(v) return type(v)=='table' and v or type(v)=='string' and #v>0 and {v} or {} end
M.list=list
function M.address(v, ip)
 if type(v)~='string' or #v>45 or v:find('[^%x%.:]') then return nil end
 local x=v:find(':',1,true) and ip.IPv6(v) or ip.IPv4(v)
 if not x then return nil end
 local s=x:string()
 -- compare canonical form, IPv4 dotted decimal strictly; reject CIDR, IPv6 zones/mapped/special IPs.
 if not v:find(':',1,true) and s~=v then return nil end
 return s,x
end
function M.upstream(v,ip,blocked)
 local s,x=M.address(v,ip)
 if not s or blocked[s] then return nil end
 if s:find(':',1,true) then
  if s=='::' or s=='::1' or s:match('^::') or s:match('^ff') or s:match('^fe[89ab]') then return nil end
 else
  local a,b=s:match('^(%d+)%.(%d+)%.')
  a,b=tonumber(a),tonumber(b)
  if not a or a==0 or a==127 or a>=224 or (a==169 and b==254) then return nil end
 end
 return s
end
function M.target(v,ip,blocked)
 if type(v)~='string' then return nil end
 local a,p=v:match('^(.-)#(%d+)$');if not a then a,p=v,'53' end
 p=tonumber(p);if not p or p<1 or p>65535 then return nil end
 local s=M.upstream(a,ip,blocked);if not s then return nil end
 return s,p
end
function M.domain(v)
 if type(v)~='string' or #v>253 or #v<1 or v:find('[^%w.%-]') or v:match('^%.') or v:match('%.$') or v:find('..',1,true) then return nil end
 for label in v:gmatch('[^.]+') do if #label>63 or not label:match('^[%w].*[%w]$') and not label:match('^[%w]$') then return nil end end
 return v:lower()
end
-- dnsmasq server=/domain/ is a local-only directive, not an upstream.
-- Accept only an explicit single valid domain; wildcard/multi-scope/global
-- or nonempty targets remain professional configuration.
function M.localScope(v)
 if type(v)~='string' then return nil end
 local d=v:match('^/([^/]+)/$')
 return d and M.domain(d) or nil
end
function M.scopedForward(v,ip,blocked)
 if type(v)~='string' then return nil end
 local d,t=v:match('^/([^/]+)/(.+)$')
 local n=d and M.domain(d)
 local a,p=n and M.target(t,ip,blocked or {})
 if not a then return nil end
 return n,a,p
end
function M.forwardText(r) return '/'..r.domain..'/'..r.target end
function M.managedServerList(values,ip)
 local count=0
 for _,v in ipairs(list(values)) do
  if v==M.endpoint then count=count+1
  elseif not M.localScope(v) and not (ip and M.scopedForward(v,ip,{})) and not (type(v)=='string' and M.domain(v:match('^/([^/]+)/.+$'))) then return false end
 end
 return count==1
end
local function domainsOverlap(a,b)
 if not a or not b then return false end
 a,b=a:lower(),b:lower()
 return a==b or a:sub(-#b-1)=='.'..b or b:sub(-#a-1)=='.'..a
end
-- Preserve only an unambiguously compatible native configuration on automatic
-- upgrade; advanced DNS and scoped forwarding remain explicit UI opt-in.
function M.planLegacy(smart,dns,ip,blocked)
 local main,servers=nil,{}
 local allowed={enabled=true,port=true,auto_set_dnsmasq=true,old_auto_set_dnsmasq=true,old_port=true,old_enabled=true,bind_device=true,bind_device_name=true,ipv6_server=true,tcp_server=true,tls_server=true,doh_server=true,seconddns_server=true,ui=true,enable_auto_update=true,cache_persist=true,force_aaaa_soa=true,force_https_soa=true,dualstack_ip_selection=true}
 local function keys(r,allow) for k,v in pairs(r) do if k:sub(1,1)~='.' and not allow[k] then return false end end return true end
 for _,r in ipairs(smart) do local typ=r['.type']
  if typ=='smartdns' then if main or not keys(r,allowed) then return nil end;main=r
  elseif typ=='server' then
   if not keys(r,{enabled=true,name=true,ip=true,type=true,port=true}) or r.enabled=='0' or (r.type and r.type~='udp' and r.type~='tcp') then return nil end
   servers[#servers+1]=r
  elseif typ=='client-rule' or typ=='domain-rule' or typ=='ip-rule' then if not keys(r,{}) then return nil end
  else return nil end
 end
 local d=dns[1]
 if not main or #dns~=1 or (main.enabled~='0' and main.enabled~='1') or main.port~='6053' or main.auto_set_dnsmasq~='0' or main.old_auto_set_dnsmasq=='1' or (main.old_port and main.old_port~='0' and main.old_port~='6053') or main.bind_device~='1' or main.bind_device_name~='br-lan' or main.ipv6_server~='1' or main.tcp_server~='1' then return nil end
 for _,k in ipairs({'tls_server','doh_server','seconddns_server','ui','enable_auto_update','cache_persist'}) do if main[k] and main[k]~='0' then return nil end end
 if d.serversfile or #list(d.rev_server)>0 or d.port and d.port~='53' or d.resolvfile and d.resolvfile~='/tmp/resolv.conf.d/resolv.conf.auto' then return nil end
 local manual,seen,scopes={}, {}, {}
 local function add(addr,proto,port,name)
  local a,p=M.target(addr,ip,blocked);if not a then return false end
  if not addr:find('#',1,true) then p=tonumber(port or 53) end
  if not p or p<1 or p>65535 or p%1~=0 then return false end
  proto=proto or 'udp';local key=proto..':'..a..'#'..p
  if not seen[key] then seen[key]=true;manual[#manual+1]={ip=a,proto=proto,port=tostring(p),name=name} end
  return true
 end
 for _,r in ipairs(servers) do if not add(r.ip,r.type,r.port,r.name) then return nil end end
 local endpointCount,direct,forward=0,0,{}
 for _,v in ipairs(list(d.server)) do
  if v==M.endpoint then endpointCount=endpointCount+1
  elseif M.localScope(v) then scopes[#scopes+1]=v
  elseif add(v,'udp') then direct=direct+1
  else
   local raw,target=v:match('^/([^/]+)/(.+)$');local n=raw and M.domain(raw)
   if not n or not M.target(target,ip,blocked) then return nil end
   forward[#forward+1]={kind='forward',domain=raw,target=target,enabled='1'}
  end
 end
 if endpointCount>1 or d.noresolv=='1' and (endpointCount~=1 or direct>0) then return nil end
 local rules,addresses,claimed={},list(d.address),{}
 for i,v in ipairs(addresses) do
  local domainName,target=v:match('^/([^/]+)/([^/]+)$')
  local name=domainName and M.domain(domainName)
  if name and M.address(target,ip) then
   local unique=true
   for j,other in ipairs(addresses) do if i~=j and domainsOverlap(name,other:match('^/([^/]+)')) then unique=false end end
   local paired,count=nil,0
   for _,scope in ipairs(scopes) do local sn=M.localScope(scope);if domainsOverlap(name,sn) then count=count+1;if name==sn then paired=scope else unique=false end end end
   if unique and count<=1 then rules[#rules+1]={kind='address',domain=domainName,target=target,enabled='1',local_scope=paired};if paired then claimed[paired]=true end end
  end
 end
 for _,scope in ipairs(scopes) do if not claimed[scope] then
  local n=M.localScope(scope);local unique=not domainsOverlap(n,M.localScope(d['local']))
  for _,v in ipairs(addresses) do if domainsOverlap(n,v:match('^/([^/]+)')) then unique=false end end
  local count=0;for _,other in ipairs(scopes) do if domainsOverlap(n,M.localScope(other)) then count=count+1 end end
  if unique and count==1 then rules[#rules+1]={kind='local',domain=scope:sub(2,-2),target='',enabled='1',local_scope=scope} end
 end end
 for i,r in ipairs(forward) do
  for j,v in ipairs(forward) do if i~=j and domainsOverlap(r.domain,v.domain) then return nil end end
  for _,v in ipairs(scopes) do if domainsOverlap(r.domain,M.localScope(v)) then return nil end end
  for _,v in ipairs(addresses) do if domainsOverlap(r.domain,v:match('^/([^/]+)')) then return nil end end
  if domainsOverlap(r.domain,M.localScope(d['local'])) then return nil end
  rules[#rules+1]=r
 end
 if #manual>14 or #rules>63 then return nil end
 -- New managed profile has not seeded defaults yet; preserve existing
 -- native resolvers and add only missing default endpoint values.
 for _,v in ipairs({'119.29.29.29','114.114.114.114'}) do add(v,'udp') end
 local conflict=false
 for _,r in ipairs(rules) do if domainsOverlap(r.domain,'taobao.com') then conflict=true end end
 for _,v in ipairs(scopes) do if domainsOverlap(M.localScope(v),'taobao.com') then conflict=true end end
 for _,v in ipairs(addresses) do local n=v:match('^/([^/]+)');if not n or domainsOverlap(n,'taobao.com') or v:find('*',1,true) or v:find('/#/',1,true) then conflict=true end end
 if d['local'] and domainsOverlap(M.localScope(d['local']),'taobao.com') then conflict=true end
 if not conflict and M.upstream('223.5.5.5',ip,blocked) then rules[#rules+1]={kind='forward',domain='taobao.com',target='223.5.5.5',enabled='1'} end
 if #manual==0 then return nil end
 scopes[#scopes+1]=M.endpoint
 return {main=main['.name'],dns=d['.name'],dual=main.dualstack_ip_selection or '1',native=servers,upstreams=manual,rules=rules,server=scopes}
end
-- Professional dnsmasq edits added after first adoption: migrate only
-- compatible scoped numeric forwards into the existing SmartDNS rule store.
-- Local fixed answers and paired local scopes remain dnsmasq-owned and are
-- imported into the unified metadata list. A conflict is never overwritten.
function M.planReconcile(smart,dns,ip,blocked)
 local main,profile,rules=nil,nil,{}
 for _,r in ipairs(smart) do
  local t=r['.type']
  if t=='smartdns' then if main then return nil end;main=r
  elseif t=='ponwrt-policy' then if profile then return nil end;profile=r
  elseif t=='ponwrt-rule' then rules[#rules+1]=r
  elseif t=='ponwrt-upstream' then
  elseif t=='client-rule' or t=='domain-rule' or t=='ip-rule' then for k in pairs(r) do if k:sub(1,1)~='.' then return nil end end
  else return nil end
 end
 local d=dns[1]
 if not main or not profile or #dns~=1 or profile.enabled~='1' or main.enabled~='1' or main.port~='6053' or main.auto_set_dnsmasq~='0' or d.noresolv~='1' or d.resolvfile~='/etc/ponwrt-smartdns-empty.resolv' or d.serversfile or #list(d.rev_server)>0 or not M.managedServerList(d.server,ip) then return nil end
 local files=list(main.conf_files);if #files~=2 then return nil end;table.sort(files)
 if files[1]~='/etc/ponwrt-smartdns-failclosed.conf' or files[2]~='/tmp/ponwrt-dns/managed.conf' then return nil end
 local out,adds,updates,scopes,addresses={}, {}, {}, {},list(d.address)
 local function overlap(n)
  for _,r in ipairs(rules) do if domainsOverlap(n,r.domain) then return r end end
  for _,r in ipairs(adds) do if domainsOverlap(n,r.domain) then return r end end
 end
 for _,v in ipairs(list(d.server)) do if M.localScope(v) then scopes[#scopes+1]=v end end
 -- Existing managed local metadata must track intentional native removal;
 -- disabling it here cannot resurrect the rule on the next GUI Save.
 local function contains(a,v) for _,x in ipairs(a) do if x==v then return true end end;return false end
 for _,r in ipairs(rules) do
  if r.kind=='address' or r.kind=='local' then
   if not M.domain(r.domain) or type(r.target)~='string' then return nil end
   local addressPresent=r.kind=='local' or contains(addresses,'/'..r.domain..'/'..r.target)
   local scopePresent=not r.local_scope or contains(scopes,r.local_scope)
   if r.kind=='local' then addressPresent=scopePresent and r.local_scope~=nil end
   if r.enabled=='1' and not addressPresent then updates[#updates+1]={sid=r['.name'],enabled='0'}
   elseif r.enabled=='0' and addressPresent and scopePresent then updates[#updates+1]={sid=r['.name'],enabled='1'}
   elseif r.kind=='address' and r.enabled=='1' and addressPresent and not scopePresent then updates[#updates+1]={sid=r['.name'],remove_scope=true} end
  end
 end
 local claimed={}
 for i,v in ipairs(addresses) do
  local raw,target=v:match('^/([^/]+)/([^/]+)$');local n=raw and M.domain(raw)
  if n and M.address(target,ip) then
   local unique=true
   for j,x in ipairs(addresses) do if j~=i and domainsOverlap(n,x:match('^/([^/]+)')) then unique=false end end
   local paired,count=nil,0
   for _,x in ipairs(scopes) do local sn=M.localScope(x);if domainsOverlap(n,sn) then count=count+1;if n==sn then paired=x else unique=false end end end
   if paired then claimed[paired]=true end
   if unique and count<=1 and not overlap(n) then adds[#adds+1]={kind='address',domain=raw,target=target,enabled='1',local_scope=paired} end
  end
 end
 for _,v in ipairs(scopes) do if not claimed[v] then
  local n=M.localScope(v);local unique=not domainsOverlap(n,M.localScope(d['local']))
  for _,x in ipairs(addresses) do if domainsOverlap(n,x:match('^/([^/]+)')) then unique=false end end
  local count=0;for _,x in ipairs(scopes) do if domainsOverlap(n,M.localScope(x)) then count=count+1 end end
  if unique and count==1 and not overlap(n) then adds[#adds+1]={kind='local',domain=v:sub(2,-2),target='',enabled='1',local_scope=v} end
 end end
 for _,v in ipairs(list(d.server)) do
  local raw,target=v:match('^/([^/]+)/(.+)$');local n=raw and M.domain(raw)
  if n and M.target(target,ip,blocked) then
   local conflict=domainsOverlap(n,M.localScope(d['local']))
   for _,x in ipairs(addresses) do if domainsOverlap(n,x:match('^/([^/]+)')) then conflict=true end end
   for _,x in ipairs(scopes) do if domainsOverlap(n,M.localScope(x)) then conflict=true end end
   local prior=overlap(n)
   if prior and (prior.kind~='forward' or M.domain(prior.domain)~=n or prior.target~=target) then conflict=true end
   if not conflict and #rules+#adds<64 then
    if prior then if prior['.name'] and prior.enabled~='1' then updates[#updates+1]={sid=prior['.name'],enabled='1'} end
    else adds[#adds+1]={kind='forward',domain=raw,target=target,enabled='1'} end
    -- Do not retain a duplicate dnsmasq native conditional once represented.
   else out[#out+1]=v end
  else out[#out+1]=v end
 end
 if #adds==0 and #updates==0 and #out==#list(d.server) then return nil end
 if #rules+#adds>64 then return nil end
 return {dns=d['.name'],server=out,adds=adds,updates=updates,reconcile=true}
end
-- Strict encrypted URI grammar accepted by native SmartDNS. No credentials,
-- query tokens, fragments, arbitrary flags or plaintext HTTP. Hostnames are
-- bootstrapped only through an explicitly configured numeric general server.
function M.resolver(v,ip,blocked,proto,port)
 if type(v)~='string' or #v>512 then return nil end
 local scheme,rest=v:match('^(tls)://(.+)$')
 if not scheme then scheme,rest=v:match('^(https)://(.+)$') end
 if scheme then
  local authority,path=rest:match('^([^/]+)(/.*)$');if not authority then authority=rest;path='' end
  if scheme=='tls' and path~='' or scheme=='https' and (path=='' or not path:match('^/[%w_%.%/%-]+$')) then return nil end
  local host,p=authority:match('^%[([^%]]+)%]:?(%d*)$')
  if not host then host,p=authority:match('^([^:]+):?(%d*)$') end
  if not host then return nil end
  p=tonumber(p~='' and p or (scheme=='tls' and 853 or 443));if not p or p<1 or p>65535 then return nil end
  local n=M.upstream(host,ip,blocked)
  local hostname=false
  if not n then
   if M.address(host,ip) then return nil end
   n=M.domain(host);if not n or n:match('^[%d%.]+$') or not n:find('.',1,true) or n:match('%.lan$') or n:match('%.local$') or n:match('%.home%.arpa$') then return nil end
   hostname=true
  end
  local a=n:find(':',1,true) and '['..n..']' or n
  local uri=scheme..'://'..a..':'..p..path
  return {ip=uri,proto=scheme,port=p,hostname=hostname,host=n}
 end
 local prefix,body=v:match('^(tcp)://(.+)$');if not prefix then prefix,body=v:match('^(udp)://(.+)$') end
 if prefix then proto=prefix;v=body end
 local a,p=M.target(v,ip,blocked);if not a then return nil end
 if not v:find('#',1,true) then p=tonumber(port or 53) end
 if not p or p<1 or p>65535 or p%1~=0 then return nil end
 return {ip=a,proto=proto=='tcp' and 'tcp' or 'udp',port=p,hostname=false}
end
local function iface_name(n)
 return n=='wan' or n=='wan6' or n=='wan_6' or (type(n)=='string' and n:match('^wan[%w_]*$'))
end
function M.learn(dump,ip,localaddrs)
 local blocked={}
 for _,a in ipairs(localaddrs or {}) do local s=M.address(a,ip);if s then blocked[s]=true end end
 -- All local interface addresses are excluded, regardless of source zone.
 local interfaces=dump and dump.interface or {}
 local devices={}
 local function usb_primary(i)
  if i.interface~='ponwrt_cellular' then return false end
  for _,r in ipairs(i.route or {}) do
   if r.target=='0.0.0.0' and tonumber(r.mask)==0 then return true end
  end
  return false
 end
 for _,i in ipairs(interfaces) do
  if iface_name(i.interface) or usb_primary(i) then
   for _,k in ipairs({'device','l3_device'}) do if i[k] and #i[k]>0 then devices[i[k]]=true end end
  end
  for _,k in ipairs({'ipv4-address','ipv6-address'}) do for _,a in ipairs(i[k] or {}) do local s=M.address(a.address,ip);if s then blocked[s]=true end end end
  for _,r in ipairs(i.route or {}) do
   if r.target=='0.0.0.0' or r.target=='::' then local s=M.address(r.nexthop,ip);if s then blocked[s]=true end end
  end
 end
 local seen,out={},{}
 for _,i in ipairs(interfaces) do
  -- Dynamic PPPoE/DHCPv6 aliases tied to the WAN L3 device are accepted.
  if i.up==true and (iface_name(i.interface) or usb_primary(i) or (i.dynamic==true and devices[i.l3_device])) then
   for _,v in ipairs(i['dns-server'] or {}) do local s=M.upstream(v,ip,blocked);if s and not seen[s] then seen[s]=true;out[#out+1]=s end end
  end
 end
 table.sort(out)
 return out,blocked
end
function M.build(profile,rows,dump,ip,localaddrs,multiwan)
 local learned,blocked=M.learn(dump,ip,localaddrs)
 local servers,excluded,seen={}, {},{}
 for _,v in ipairs(list(profile.exclude)) do local a=M.address(v,ip);if a then excluded[a]=true end end
 local function add(v,source,proto,port)
  local r=M.resolver(v,ip,blocked,proto,port)
  if not r then return end
  local key=r.proto..':'..r.ip..'#'..r.port
  if not seen[key] and #servers<32 then seen[key]=true;r.source=source;servers[#servers+1]=r end
 end
 for _,r in ipairs(rows) do if r['.type']=='ponwrt-upstream' then add(r.ip,'manual',r.proto,r.port) end end
 local dedicated={}
 for _,r in ipairs(rows) do
  if r['.type']=='ponwrt-rule' and r.enabled=='1' and r.kind=='forward' and M.domain(r.domain) then local a,p=M.target(r.target,ip,blocked);if a and p==53 then dedicated[a]=true end end
 end
 if profile.learned~='0' then for _,v in ipairs(learned) do if not excluded[v] and not dedicated[v] then add(v,'wan') end end end
 local bootstrap=false
 for _,r in ipairs(servers) do if r.proto=='udp' or r.proto=='tcp' then bootstrap=true end end
 local usable={}
 for _,r in ipairs(servers) do if not r.hostname or bootstrap then usable[#usable+1]=r end end
 servers=usable
 local encryptedHost=false
 for _,r in ipairs(servers) do if r.hostname then encryptedHost=true end end
 for _,r in ipairs(rows) do if r.kind=='forward' and r.enabled=='1' then local a=M.resolver(r.target,ip,blocked);if a and a.hostname then encryptedHost=true end end end
 local conf={}
 local function emit(v) conf[#conf+1]=v end
 local function server(r,flags)
  local a=r.ip
  if multiwan and not (r.host or r.ip):find(':',1,true) then flags=(flags or '')..' -set-mark 4194304' end
  if r.proto=='tls' or r.proto=='https' then emit('server-'..r.proto..' '..a..(flags or ''));return end
  if (r.proto=='tcp' or r.port and r.port~=53) and a:find(':',1,true) then a='['..a..']' end
  if r.port and r.port~=53 then a=a..':'..r.port end
  emit((r.proto=='tcp' and 'server-tcp ' or 'server ')..a..(flags or ''))
 end
 for _,r in ipairs(servers) do server(r,encryptedHost and (r.proto=='udp' or r.proto=='tcp') and ' -bootstrap-dns' or '') end
 -- With no general upstream, do not emit groups alone: native resolver
 -- must never promote a dedicated group or consult an implicit public resolver.
 if #servers==0 then return '# No usable general upstream; policy intentionally unchanged.\n',{servers=servers,learned=learned,blocked=blocked,no_upstream=true} end
 -- Per-domain forwarding never adds the dedicated server to the default group.
 local domains,groups={},0
 for _,r in ipairs(rows) do
  if r['.type']=='ponwrt-rule' and r.enabled=='1' and r.kind=='forward' and groups<64 then
   local d=M.domain(r.domain);local a=M.resolver(r.target,ip,blocked)
   if d and a and (not a.hostname or bootstrap) and not (a.hostname and domainsOverlap(d,a.host)) and not domains[d] then
    domains[d]=true;groups=groups+1
    local g='ponwrt_'..groups
    server(a,' -group '..g..' -exclude-default-group')
    emit('nameserver /'..d..'/'..g)
   end
  end
 end
 return table.concat(conf,'\n')..'\n',{servers=servers,learned=learned,blocked=blocked}
end
return M
