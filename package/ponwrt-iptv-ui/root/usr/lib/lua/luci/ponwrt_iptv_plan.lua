-- SPDX-License-Identifier: Apache-2.0
-- Bridge topology and bridge nftables design adapted from pbs05/openwrt-pon-userspace
-- luci-app-iptv 0.1.0-r1, commit cce9d756742487b378749c606b30e13ee9b0f093.
-- Pure planner: no filesystem, commands, UCI commits, or service side effects.
local M = {}
local function bad(s) error(s, 0) end
local function must(v,s) if not v then bad(s) end return v end
local function str(x) return type(x)=="string" and x or "" end
local function list(x)
 if type(x)=="table" then return x end
 local a={}; for v in str(x):gmatch("%S+") do a[#a+1]=v end; return a
end
local function has(x,v) for _,a in ipairs(list(x)) do if a==v then return true end end return false end
local function ident(x) return type(x)=="string" and #x<=80 and x:match("^[A-Za-z0-9_]+$") end
local function dev(x) return type(x)=="string" and #x<=15 and x:match("^[A-Za-z0-9_.:-]+$") end
local function decimal(x,a,b)
 if type(x)~="string" or not x:match("^[1-9]%d*$") or #x>5 then return nil end
 local n=tonumber(x); if n<a or n>b then return nil end; return n
end
local function ip4(x)
 if type(x)~="string" then return end
 local a,b,c,d=x:match("^(%d+)%.(%d+)%.(%d+)%.(%d+)$"); if not a then return end
 local n=0
 for _,v in ipairs({a,b,c,d}) do
  if #v>3 or (#v>1 and v:sub(1,1)=="0") or tonumber(v)>255 then return end
  n=n*256+tonumber(v)
 end
 if tonumber(a)==0 or tonumber(a)==127 or tonumber(a)>=224 or tonumber(a)==169 and tonumber(b)==254 then return end
 return n
end
local function cidr(x)
 if type(x)~="string" or #x>18 then return end
 local ip,p=x:match("^([^/]+)/([1-9]%d*)$"); p=tonumber(p)
 local n=ip4(ip); if not n or not p or p>32 then return end
 local size=2^(32-p); if n%size~=0 or n+size-1>=224*2^24 then return end
 return n,size
end
-- Pure IPv6 subnet validation (no host bits, zones, mapped IPv4 or /0).
local function cidr6(x)
 if type(x)~="string" or #x>44 then return end
 local a,p=x:match("^([%x:]+)/([1-9]%d*)$");p=tonumber(p)
 if not a or not p or p>128 or a:find(":::",1,true) then return end
 local function group(v)
  local t={};if v=="" then return t end
  if v:sub(1,1)==":" or v:sub(-1)==":" then return end
  for w in v:gmatch("[^:]+") do if #w>4 then return end;t[#t+1]=tonumber(w,16) end
  return t
 end
 local c=a:find("::",1,true);local l,r
 if c then
  if a:find("::",c+2,true) then return end
  l,r=group(a:sub(1,c-1)),group(a:sub(c+2));if not l or not r or #l+#r>=8 then return end
  while #l+#r<8 do l[#l+1]=0 end;for _,w in ipairs(r) do l[#l+1]=w end
 else l=group(a);if not l or #l~=8 then return end end
 -- Provider global unicast and ULA only; link-local membership is separately allowed.
 if not (l[1]>=8192 and l[1]<16384 or l[1]>=64512 and l[1]<65024) then return end
 for i,w in ipairs(l) do local bits=math.max(0,math.min(16,p-(i-1)*16));if w%2^(16-bits)~=0 then return end end
 local v={};for _,w in ipairs(l) do v[#v+1]=string.format("%x",w) end
 return table.concat(v,":").."/"..p
end
local function ipv6_address(i)
 for _,a in ipairs(i.ipv6 or {}) do local v=type(a)=="table" and a.address or str(a):match("^([^/]+)");if type(v)=="string" and v:match("^[%x:]+$") and v:find(":",1,true) then return true end end
 return false
end
local function sorted(t) local k={} for n in pairs(t) do k[#k+1]=n end table.sort(k);return k end
local function section(t,n) return t and t[n] end
local function cfgmap(s,n)
 must(type(s[n])=="table","无法读取 "..n.." 配置")
 return s[n]
end
local function ref(s,p)
 for _,key in ipairs({"device","ifname","ports"}) do
  for _,v in ipairs(list(s[key])) do
   if v==p or v:sub(1,#p+1)==p.."." or v:sub(1,#p+1)==p..":" then return true end
  end
 end
 return false
end
local function isactive(x)
 if type(x)=="table" then return x.running==true or x.enabled==true or x.running=="1" or x.enabled=="1" or x.running==1 or x.enabled==1 end
 return x==true or x==1 or x=="1"
end
local function template(s,c)
 local t=cfgmap(s,c)
 must(s.services and s.services[c]~=nil,"无法确定 "..c.." 服务状态")
 must(not isactive(s.services[c]),"已有 "..c.." 服务运行/开机启用，请先手动处理")
 local keys=sorted(t); must(#keys<=1,"已有自定义 "..c.." 配置")
 if #keys==0 then return nil end
 local k=keys[1]; local x=t[k]
 must(ident(k) and x[".type"]==c,"已有自定义 "..c.." 配置")
 local defaults=c=="igmpproxy" and {quickleave="0"} or {disabled="1",respawn="1",verbose="0",status="1",port="4022"}
 for key,v in pairs(x) do
  if key:sub(1,1)~="." then
   local migrated=c=="udpxy" and x.graphite_reconfigure=="1" and (key=="graphite_reconfigure" or key=="bind" and ip4(v) or key=="source" and (ip4(v) or dev(v)) or key=="port" and decimal(v,1024,65535))
   must(defaults[key]==v or migrated,"已有自定义 "..c.." 配置")
  end
 end
 if c=="udpxy" then must(x.disabled=="1","已有未迁移的 HTTP 转播配置，请在 IPTV 中重新配置") end
 return k
end
local function device(s,n)
 must(dev(n),"无效网卡名称")
 for _,x in ipairs(s.devices or {}) do if x.name==n then return x end end
 bad("设备不存在："..n)
end
local function iface(s,n,allow6)
 must(ident(n),"无效逻辑接口")
 for _,x in ipairs(s.interfaces or {}) do
  if x.name==n then
   must(x.up==true or x.up==1 or x.up=="1","接口未上线："..n)
   must(dev(x.device),"接口没有可用设备："..n)
   local ips={}
   for _,v in ipairs(x.ipv4 or {}) do local a=type(v)=="table" and v.address or str(v):match("^([^/]+)");if ip4(a) then ips[#ips+1]=a end end
   must(#ips>0 or allow6 and ipv6_address(x),"接口没有可用地址："..n);return x,ips
  end
 end
 bad("接口不存在："..n)
end
local function zone(s,n)
 local z
 for _,x in pairs(cfgmap(s,"firewall")) do
  if x[".type"]=="zone" and has(x.network,n) then
   must(not z and ident(x.name),"防火墙区域缺失或重复")
   must(#list(x.network)==1 and #list(x.device)==0 and #list(x.subnet)==0,"请选择仅包含该接口的独立防火墙区域")
   z=x.name
  end
 end
 must(z,"接口未加入独立防火墙区域："..n);return z
end
-- Guided mode deliberately accepts only the ordinary routed LAN and an
-- independently provisioned tagged PON IPv4 interface. Native professional
-- requests keep the pre-existing contract; no guessing operator parameters.
local UP="ponwrt_iptv_uplink"
local ZONE="pw_iptv_up"
local TABLE_ID="987"
local function tagged(x)
 if not dev(x) then return end
 local pon,vid=x:match("^(pon%d+)%.([1-9]%d*)$")
 if pon and decimal(vid,1,4094) then return pon,vid end
end
local function v4host(a,p)
 local n=ip4(a);local bits=decimal(p,1,30)
 if not n or not bits then return end
 local size=2^(32-bits)
 if n%size==0 or n%size==size-1 then return end
 return n,size
end
local function assert_nonoverlap(s,addr,prefix,ignore)
 local n,size=must(v4host(addr,prefix),"静态 IPv4 地址或前缀无效（不能为网络/广播地址）")
 -- Lua must only returns its first argument.
 size=2^(32-tonumber(prefix));local lo=n-n%size
 for _,i in ipairs(s.interfaces or {}) do if i.name~=ignore then
  for _,v in ipairs(i.ipv4 or {}) do
   local a,p
   if type(v)=="table" then a,p=v.address,tostring(v.mask or "") else a,p=str(v):match("^([^/]+)/(%d+)$") end
   if a and ip4(a) then
    must(p and decimal(p,1,32),"请在专业模式检查其他接口的 IPv4 网段。")
    local o=ip4(a);local z=2^(32-tonumber(p));local start=o-o%z
    must(not(start<lo+size and lo<start+z),"IPTV IPv4 网段与当前接口重叠")
   end
  end
 end end
end
M.assert_nonoverlap=assert_nonoverlap
local function safe_lan(s)
 local n=cfgmap(s,"network")
 local i=must(n.lan,"没有 LAN 管理网络")
 must(i[".type"]=="interface" and i.device=="br-lan" and i.proto=="static","普通模式需要标准 LAN 网桥")
 local d=iface(s,"lan")
 must(d.device=="br-lan","LAN 设备不匹配")
 local z=zone(s,"lan")
 must(z=="lan","普通模式需要标准 LAN 区域")
 return d
end
local function safe_existing(s,n,allow6)
 local i=must(cfgmap(s,"network")[n],"上游不是明确配置的逻辑接口")
 local ui=iface(s,n,allow6)
 local pon,vid=tagged(i.device)
 must(i[".type"]=="interface" and pon and i.device==ui.device and (i.proto=="dhcp" or i.proto=="static"),"上游必须是独立的 DHCP/静态 PON VLAN IPv4 接口")
 must(n~="wan" and n~="wan6" and n~="lan" and n~=UP and i.defaultroute=="0" and i.peerdns=="0" and i.delegate=="0","上游必须关闭默认路由、运营商 DNS 和 IPv6 委派")
 must(device(s,pon).physical_pon==true,"实际 PON 光口未确认")
 for k,x in pairs(s.network) do
  if k~=n and x[".type"]=="interface" then must(not ref(x,i.device) and x.device~="@"..n and x.ifname~="@"..n,"上游与其他接口共用") end
  if x[".type"]=="device" and x.type=="bridge" then must(not has(x.ports,i.device),"上游是现有网桥成员") end
 end
 local z=zone(s,n);must(z~="wan" and z~="lan","上游区不得为 LAN/WAN")
 local zz
 for _,x in pairs(s.firewall) do
  if x[".type"]=="zone" and x.name==z then zz=x end
 end
 must(zz and (zz.input=="DROP" or zz.input=="REJECT") and (zz.forward=="DROP" or zz.forward=="REJECT") and zz.masq~="1" and zz.masq6~="1" and (not allow6 or not zz.family or zz.family=="any"),"需要无 NAT、拒绝入站和转发的独立 IPTV 区")
 for _,x in pairs(s.firewall) do
  if x[".type"]~="zone" and (x.src==z or x.dest==z) then
   -- Only allow the exact common DHCP client rule on an existing IPTV upstream.
   must(x[".type"]=="rule" and x.src==z and not x.dest and x.family=="ipv4" and x.proto=="udp" and x.src_port=="67" and x.dest_port=="68" and x.target=="ACCEPT","上游已有自定义防火墙规则，请用专业模式")
  end
 end
 return ui,z
end
local function physical_lan(x)
 -- Pure legacy fixtures have no board metadata; the real runtime always
 -- supplies physical_lan. Guided requests never accept an unknown port.
 return x and x.physical_lan==true and x.lan==true and x.member==true
end
local function port_free(s,p)
 for _,v in pairs(cfgmap(s,"network")) do must(v.graphite_port~=p,"端口已用于 WAN2") end
 must(not has(s.mirror_ports or {},p),"端口已用于镜像")
 return true
end
local function eligible_port(s,x,trunk)
 must(physical_lan(x),"不是板载物理 LAN 成员");port_free(s,x.name)
 local net=cfgmap(s,"network");local br
 for k,v in pairs(net) do
  if v[".type"]=="device" and v.name=="br-lan" then
   must(not br and v.type=="bridge" and v.vlan_filtering~="1" and type(v.ports)=="table" and has(v.ports,x.name),"LAN 网桥不可自动分离")
   br=k
  else
   must(not ref(v,x.name) and v.name~=x.name and not(v[".type"]=="bridge-vlan" and v.device=="br-lan"),"端口已有其他用途")
  end
 end
 must(br,"没有 LAN 网桥")
 local other=false
 for _,v in ipairs(s.devices or {}) do if (trunk or v.name~=x.name) and physical_lan(v) and v.carrier==true and has(net[br].ports,v.name) then other=true end end
 must(other,"必须保留另一个已连接的管理 LAN 口")
 for _,v in pairs(cfgmap(s,"firewall")) do must(not ref(v,x.name) and not has(v.src_device,x.name) and not has(v.dest_device,x.name),"端口有专用规则") end
 return true
end
function M.eligibility(s)
 local out={upstream={},downstream={},ports={},trunks={},pon={}}
 local lan=pcall(safe_lan,s)
 for _,x in ipairs(s.devices or {}) do
  if dev(x.name) and x.name:match("^pon%d+$") and x.physical_pon==true then out.pon[#out.pon+1]={name=x.name}
  elseif lan and dev(x.name) then
   if pcall(eligible_port,s,x) then out.ports[#out.ports+1]={name=x.name,carrier=x.carrier} end
   if pcall(eligible_port,s,x,true) then out.trunks[#out.trunks+1]={name=x.name,carrier=x.carrier} end
  end
 end
 if lan then out.downstream[1]={name="lan",device="br-lan"} end
 if lan then for _,x in ipairs(s.interfaces or {}) do
  if pcall(safe_existing,s,x.name) or pcall(safe_existing,s,x.name,true) then out.upstream[#out.upstream+1]={name=x.name,device=x.device,ipv6=ipv6_address(x) and pcall(safe_existing,s,x.name,true)} end
 end end
 return out
end
local function new_upstream(req,s,set,add,rule)
 local x=must(type(req.create)=="table" and req.create,"缺少新 IPTV 上游配置")
 local valid={pon=true,vid=true,proto=true,ipaddr=true,prefix=true}
 for k in pairs(x) do must(valid[k],"未知上游配置字段") end
 must(dev(x.pon) and x.pon:match("^pon%d+$"),"请选择实际 PON 上联")
 must(device(s,x.pon).physical_pon==true,"物理光口未确认");must(decimal(x.vid,1,4094),"请填写运营商提供的 1–4094 VLAN")
 must(x.proto=="dhcp" or x.proto=="static","仅支持普通 DHCP 或静态 IPv4；专用认证请用专业模式")
 local name=x.pon.."."..x.vid;must(dev(name),"VLAN 设备名称过长")
 local net=cfgmap(s,"network");local fw=cfgmap(s,"firewall")
 for k,v in pairs(net) do
  must(v.name~=name and not ref(v,name) and not(v.ifname==x.pon and tostring(v.vid)==x.vid),"VLAN 已由现有网络使用："..k)
  must(not(v[".type"]=="device" and has(v.ports,x.pon)),"PON 已用于其他网桥")
  must(tostring(v.ip4table or "")~=TABLE_ID and tostring(v.table or "")~=TABLE_ID and tostring(v.lookup or "")~=TABLE_ID,"IPTV 独立 IPv4 路由表已被配置占用")
 end
 for _,v in ipairs(s.devices or {}) do must(v.name~=name,"该 VLAN 已有运行时网卡") end
 must(s.table_busy==false,"IPTV 独立 IPv4 路由表待核对")
 for _,v in pairs(fw) do
  must(v.name~=ZONE and v.src~=ZONE and v.dest~=ZONE and not has(v.network,UP) and not ref(v,name),"现有防火墙占用新 IPTV 接口")
  -- Arbitrary user nft/forwarding policies require manual review.
  must(not(v[".type"]=="include" and v.enabled~="0" ),"存在自定义防火墙 include；请用专业模式")
 end
 local n="network.ponwrt_iptv_updev";set(n,"device");set(n..".name",name);set(n..".type","8021q");set(n..".ifname",x.pon);set(n..".vid",x.vid);set(n..".ipv6",req.ipv6 and "1" or "0")
 local k="network."..UP;set(k,"interface");set(k..".device",name);set(k..".proto",x.proto);set(k..".auto","1")
 for _,key in ipairs({"defaultroute","peerdns","delegate"}) do set(k.."."..key,"0") end
 set(k..".ipv6",req.ipv6 and "1" or "0")
 set(k..".ip4table",TABLE_ID)
 if x.proto=="dhcp" then
  must(not x.ipaddr or x.ipaddr=="","DHCP 不需要静态地址")
  must(not x.prefix or x.prefix=="","DHCP 不需要静态前缀")
  set(k..".classlessroute","0");set(k..".defaultreqopts","0");set(k..".reqopts","1");set(k..".iface6rd","0")
 else
  assert_nonoverlap(s,x.ipaddr,x.prefix)
  add(k..".ipaddr",x.ipaddr.."/"..x.prefix)
 end
 local z="firewall.ponwrt_iptv_zone";set(z,"zone");set(z..".name",ZONE);add(z..".network",UP)
 set(z..".input","DROP");set(z..".output","ACCEPT");set(z..".forward","DROP");set(z..".masq","0");set(z..".masq6","0");if not req.ipv6 then set(z..".family","ipv4") end
 if x.proto=="dhcp" then rule("ponwrt_iptv_dhcp",{name="PonWrt IPTV DHCP client",src=ZONE,family="ipv4",proto="udp",src_port="67",dest_port="68",target="ACCEPT"}) end
 local state={pon=x.pon,vid=x.vid,proto=x.proto}
 if x.proto=="static" then state.ipaddr=x.ipaddr;state.prefix=x.prefix end
 return UP,ZONE,name,state
end
local function reserve(s)
 for _,c in ipairs(s.omcproxy and {"network","firewall","igmpproxy","udpxy","omcproxy"} or {"network","firewall","igmpproxy","udpxy"}) do
  for k,x in pairs(cfgmap(s,c)) do
   must(not k:match("^luci_iptv") and not k:match("^ponwrt_iptv") and k~='pwiptvb' and k~='pwiptvm',"已有 IPTV 保留配置，请先手动处理："..c.."."..k)
   if c=="network" then
    local n=x.name or x.device
    must(n~="br-iptv" and n~="ct-iptv-svc" and n~="ct-iptv-mc" and n~="ct-iptv-igmp" and n~="ct-iptv-lan","已有 IPTV 网桥设备冲突")
   end
  end
 end
end
-- Operator-provided routed service credentials only; never infer or copy
-- another subscriber's identity. Authentication data stays in private state.
local function native_plan(req,s,set,add,rule)
 local x=must(type(req.native)=='table' and req.native,'请配置 IPTV 业务接口')
 local keys={pon=true,vid=true,proto=true,dhcp_options=true,mac=true,ipaddr=true,prefix=true,gateway=true,username=true,password=true,destinations=true,multicast=true}
 for k in pairs(x) do must(keys[k],'未知 IPTV 业务配置字段') end
 safe_lan(s)
 must(s.dae_active~=true,'请先停止 DAE，再配置运营商 IPTV 专线')
 must(s.flow_offload~=true,'请先关闭流量卸载，再配置运营商 IPTV 专线')
 must(s.table_busy==false and not s.table988_busy and not s.native_rule_busy,'IPTV 路由表或规则编号已占用')
 must(dev(x.pon) and x.pon:match('^pon%d+$') and device(s,x.pon).physical_pon==true,'请选择实际 PON 光口')
 local function optarray(a,n)
  must(type(a)=='table' and #a<=n,'配置列表过长')
  for k in pairs(a) do must(type(k)=='number' and k%1==0 and k>=1 and k<=#a,'列表格式无效') end
 end
 local function routes(a)
  optarray(a,8);must(#a>0,'请填写运营商提供的目标 IPv4 网段')
  local ret,seen={},{}
  for _,v in ipairs(a) do
   local n,size=cidr(v);must(n and size<=2^24 and not seen[v],'目标网段无效、过宽或重复')
   for _,w in ipairs(ret) do local m,z=cidr(w);must(not(m<n+size and n<m+z),'目标网段有重叠') end
   for _,i in ipairs(s.interfaces or {}) do
    for _,a in ipairs(i.ipv4 or {}) do
     local addr,p
     if type(a)=='table' then addr,p=a.address,tonumber(a.mask) else addr,p=str(a):match('^([^/]+)/(%d+)$');p=tonumber(p) end
     local m=ip4(addr);if m and p and p>=1 and p<=32 then local z=2^(32-p);m=m-m%z;must(not(m<n+size and n<m+z),'IPTV 目标网段与现有接口重叠') end
    end
   end
   seen[v]=true;ret[#ret+1]=v
  end
  return ret
 end
 local function srcs(a)
  optarray(a,8);must(#a>0,'请填写组播源 IPv4 网段')
  local ret,seen={},{}
  for _,v in ipairs(a) do must(cidr(v) and not seen[v],'组播源网段无效或重复');seen[v]=true;ret[#ret+1]=v end
  return ret
 end
 local function text(v,max)
  return type(v)=='string' and #v>=1 and #v<=max and not v:find('[%z\1-\31\127]')
 end
 local function auth(k,a)
  optarray(a or {},3);local out,seen={},{}
  set(k..'.hostname','*');set(k..'.sendclientid','none')
  for _,v in ipairs(a or {}) do
   must(type(v)=='table' and (v.code==12 or v.code==60 or v.code==61) and not seen[v.code],'DHCP 选项重复或无效')
   for key in pairs(v) do must(key=='code' or key=='format' or key=='value','未知 DHCP 选项字段') end
   local raw
   if v.format=='hex' then must(type(v.value)=='string' and #v.value>=2 and #v.value<=510 and #v.value%2==0 and v.value:match('^[a-fA-F0-9]+$'),'DHCP 十六进制值无效');raw=v.value:lower()
   elseif v.format=='text' then must(text(v.value,255),'DHCP 文本值无效');raw=v.value:gsub('.',function(c)return string.format('%02x',c:byte())end)
   else bad('请选择 DHCP 选项编码') end
   if v.code==61 then
    set(k..'.sendclientid','auto');set(k..'.clientid',raw)
   else add(k..'.sendopts',string.format('0x%02x:%s',v.code,raw)) end
   seen[v.code]=true;out[#out+1]={code=v.code,format=v.format,value=v.value}
  end
  return out
 end
 local function segment(a,typ,tid,zoneName)
  must(type(a)=='table' and decimal(a.vid,1,4094),'请填写运营商提供的 VLAN')
  must(a.proto=='dhcp' or a.proto=='static' or (typ=='biz' and a.proto=='pppoe'),'IPTV 接入协议无效')
  local name=x.pon..'.'..a.vid;must(dev(name),'VLAN 设备名称过长')
  for k,v in pairs(s.network) do
   must(v.name~=name and not ref(v,name) and not(v.ifname==x.pon and tostring(v.vid)==a.vid),'VLAN 已被使用：'..k)
   must(not(v['.type']=='device' and has(v.ports,x.pon)),'PON 已用于网桥')
   for _,field in ipairs{'ip4table','table','lookup'} do must(tostring(v[field] or '')~=tid,'IPTV 路由表已被使用') end
   local p=tonumber(v.priority);must(not p or p<900 or p>915,'IPTV 规则优先级已被使用')
  end
  for _,v in ipairs(s.devices or {}) do must(v.name~=name,'VLAN 已有运行时设备') end
  for _,v in pairs(s.firewall) do
   must(v.name~=zoneName and v.src~=zoneName and v.dest~=zoneName and not has(v.network,typ=='biz' and 'pwiptvb' or 'pwiptvm') and not ref(v,name),'IPTV 防火墙区域已被使用')
   must(not(v['.type']=='include' and v.enabled~='0'),'请先核对自定义防火墙 include')
  end
  local dn='network.ponwrt_iptv_'..typ..'_dev';set(dn,'device');set(dn..'.name',name);set(dn..'.type','8021q');set(dn..'.ifname',x.pon);set(dn..'.vid',a.vid);set(dn..'.ipv6','0')
  local iface=typ=='biz' and 'pwiptvb' or 'pwiptvm'
  -- PPPoE netifd L3 device uses the interface name (15 byte kernel limit).
  local k='network.'..iface;set(k,'interface');set(k..'.device',name);set(k..'.proto',a.proto);set(k..'.auto','1');set(k..'.ip4table',tid)
  for _,f in ipairs{'peerdns','delegate','ipv6'} do set(k..'.'..f,'0') end
  set(k..'.defaultroute',typ=='biz' and '1' or '0')
  local state={vid=a.vid,proto=a.proto}
  if a.proto=='dhcp' then
   must(not a.ipaddr or a.ipaddr=='','DHCP 不需要静态地址')
   must(not a.prefix or a.prefix=='','DHCP 不需要静态前缀')
   must(not a.gateway or a.gateway=='','DHCP 不需要静态网关')
   set(k..'.classlessroute','0');set(k..'.defaultreqopts','0');set(k..'.reqopts',typ=='biz' and '1 3' or '1');set(k..'.iface6rd','0')
   if typ=='biz' then state.dhcp_options=auth(k,a.dhcp_options) end
  elseif a.proto=='static' then
   must(not a.dhcp_options or #a.dhcp_options==0,'静态接入不发送 DHCP 选项')
   assert_nonoverlap(s,a.ipaddr,a.prefix);add(k..'.ipaddr',a.ipaddr..'/'..a.prefix);state.ipaddr=a.ipaddr;state.prefix=a.prefix
   if typ=='biz' then
    local ip,size=v4host(a.ipaddr,a.prefix);local gw=ip4(a.gateway)
    must(gw and gw~=ip and gw-gw%size==ip-ip%size and gw%size~=0 and gw%size~=size-1,'请输入同一网段的有效 IPTV 网关')
    set(k..'.gateway',a.gateway);state.gateway=a.gateway
   end
  else
   must(not a.dhcp_options or #a.dhcp_options==0,'PPPoE 不发送 DHCP 选项')
   must(text(a.username,128) and text(a.password,128),'请输入运营商 IPTV 拨号凭据')
   set(k..'.username',a.username);set(k..'.password',a.password);state.username=a.username;state.password=a.password
  end
  if typ=='biz' and a.mac and a.mac~='' then
   must(type(a.mac)=='string' and a.mac:match('^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$') and tonumber(a.mac:sub(1,2),16)%2==0 and a.mac~='00:00:00:00:00:00','MAC 地址无效')
   set(dn..'.macaddr',a.mac:lower());state.mac=a.mac:lower()
  end
  local z='firewall.ponwrt_iptv_'..typ..'_zone';set(z,'zone');set(z..'.name',zoneName);add(z..'.network',iface)
  set(z..'.input','DROP');set(z..'.output','ACCEPT');set(z..'.forward','DROP');set(z..'.family','ipv4')
  set(z..'.masq',typ=='biz' and '1' or '0');set(z..'.masq6','0')
  if a.proto=='dhcp' then rule('ponwrt_iptv_'..typ..'_dhcp',{name='PonWrt IPTV DHCP',src=zoneName,family='ipv4',proto='udp',src_port='67',dest_port='68',target='ACCEPT'}) end
  local l3=a.proto=='pppoe' and ('pppoe-'..iface) or name
  return iface,l3,state,z
 end
 local dst=routes(x.destinations)
 local b,bdev,bs,z=segment(x,'biz','987','pw_iptv_biz')
 bs.pon=x.pon;bs.destinations=dst
 for i,v in ipairs(dst) do
  add(z..'.masq_dest',v)
  local k='network.ponwrt_iptv_rule'..i;set(k,'rule');set(k..'.dest',v);set(k..'.lookup','987');set(k..'.priority',tostring(900+(i-1)*2))
  local f='network.ponwrt_iptv_reject'..i;set(f,'rule');set(f..'.dest',v);set(f..'.action','unreachable');set(f..'.priority',tostring(901+(i-1)*2))
 end
 local fw='firewall.ponwrt_iptv_biz_out';set(fw,'rule');set(fw..'.name','PonWrt IPTV destination access');set(fw..'.src','lan');set(fw..'.dest','pw_iptv_biz');set(fw..'.family','ipv4');set(fw..'.proto','all');set(fw..'.target','ACCEPT');for _,v in ipairs(dst) do add(fw..'.dest_ip',v) end
 local service,mcdev,mcsources
 if x.multicast then
  local mc=x.multicast;must(type(mc)=='table','组播配置无效')
  for k in pairs(mc) do must(k=='vid' or k=='proto' or k=='ipaddr' or k=='prefix' or k=='sources','未知组播配置字段') end
  must(mc.vid~=x.vid,'业务 VLAN 与组播 VLAN 必须不同')
  mcsources=srcs(mc.sources)
  local m,devname,ms=segment(mc,'mc','988','pw_iptv_mc');mcdev=devname;ms.sources=mcsources;bs.multicast=ms
  local old=template(s,'igmpproxy')
  if not old then set('igmpproxy.ponwrt_iptv_main','igmpproxy');set('igmpproxy.ponwrt_iptv_main.quickleave','0') end
  for _,p in ipairs{{'up',m,'upstream'},{'down','lan','downstream'}} do
   local k='igmpproxy.ponwrt_iptv_'..p[1];set(k,'phyint');set(k..'.network',p[2]);set(k..'.direction',p[3]);if p[1]=='up' then for _,v in ipairs(mcsources) do add(k..'.altnet',v) end end
  end
  rule('ponwrt_iptv_igmp_up',{name='IPTV IGMP',src='pw_iptv_mc',family='ipv4',proto='igmp',target='ACCEPT'},mcsources)
  rule('ponwrt_iptv_igmp_down',{name='IPTV IGMP LAN',src='lan',family='ipv4',proto='igmp',target='ACCEPT'})
  rule('ponwrt_iptv_multicast',{name='IPTV multicast',src='pw_iptv_mc',dest='lan',family='ipv4',proto='udp',dest_ip='224.0.0.0/4',target='ACCEPT'},mcsources)
  service='igmpproxy'
 end
 local targets='{ '..table.concat(dst,', ')..' }'
 -- Fallback guard also covers local source policy generated by netifd and
 -- ordinary WAN loss. No IPTV traffic escapes via arbitrary internet WAN.
 local lines={'table inet ponwrt_iptv','flush table inet ponwrt_iptv','table inet ponwrt_iptv {',
  ' chain native_input { type filter hook input priority -6; policy accept;',
  '  iifname "'..bdev..'" udp sport 67 udp dport 68 accept',
  '  iifname "'..bdev..'" ct state established,related accept',
  '  iifname "'..bdev..'" counter drop'}
 if mcdev then lines[#lines+1]='  iifname "'..mcdev..'" udp sport 67 udp dport 68 accept';lines[#lines+1]='  iifname "'..mcdev..'" ip saddr { '..table.concat(mcsources,', ')..' } ip protocol igmp accept';lines[#lines+1]='  iifname "'..mcdev..'" counter drop' end
 lines[#lines+1]=' }';lines[#lines+1]=' chain native_forward { type filter hook forward priority -6; policy accept;'
 lines[#lines+1]='  iifname "br-lan" ip daddr '..targets..' oifname "'..bdev..'" accept'
 lines[#lines+1]='  iifname "'..bdev..'" oifname "br-lan" ct state established,related accept'
 lines[#lines+1]='  ip daddr '..targets..' counter drop'
 lines[#lines+1]='  iifname "'..bdev..'" counter drop';lines[#lines+1]='  oifname "'..bdev..'" counter drop'
 if mcdev then lines[#lines+1]='  iifname "'..mcdev..'" oifname "br-lan" ip saddr { '..table.concat(mcsources,', ')..' } ip daddr 224.0.0.0/4 meta l4proto udp accept';lines[#lines+1]='  iifname "'..mcdev..'" counter drop';lines[#lines+1]='  oifname "'..mcdev..'" counter drop' end
 lines[#lines+1]=' }';lines[#lines+1]=' chain native_output { type filter hook output priority -6; policy accept;'
 lines[#lines+1]='  oifname "'..bdev..'" udp sport 68 udp dport 67 accept'
 lines[#lines+1]='  oifname "'..bdev..'" ip daddr '..targets..' accept';lines[#lines+1]='  ip daddr '..targets..' counter drop';lines[#lines+1]='  oifname "'..bdev..'" counter drop'
 if mcdev then lines[#lines+1]='  oifname "'..mcdev..'" udp sport 68 udp dport 67 accept';lines[#lines+1]='  oifname "'..mcdev..'" ip protocol igmp accept';lines[#lines+1]='  oifname "'..mcdev..'" counter drop' end
 lines[#lines+1]=' }';lines[#lines+1]='}'
 local g='firewall.ponwrt_iptv_native_guard';set(g,'include');set(g..'.type','nftables');set(g..'.position','ruleset-append');set(g..'.path','/etc/ponwrt-iptv.nft');set(g..'.enabled','1')
 return bs,service,table.concat(lines,'\n')..'\n'
end
local function build(req,s)
 must(type(req)=="table" and type(s)=="table","无效请求")
 -- operator_confirm is ignored for legacy saved requests and in-flight previews.
 local allowed={mode=true,port=true,ports=true,access=true,snooping=true,querier=true,uplink=true,service_vlan=true,multicast_vlan=true,igmp_vlan=true,upstream=true,downstream=true,sources=true,listen_addr=true,guided=true,create=true,management_confirm=true,operator_confirm=true,native=true,ipv6=true,sources6=true,relay=true}
 for k in pairs(req) do must(allowed[k],"未知 IPTV 设置字段") end
 local mode=req.mode
 must(req.ipv6==nil or type(req.ipv6)=="boolean","无效 IPv6 组播设置")
 must(not req.ipv6 or mode=="direct" or mode=="http","IPv6 组播开关仅用于原生或 HTTP 转播")
 must(req.relay==nil or mode=="bridge","机顶盒专口才可同时启用转播")
 must(mode=="off" or mode=="bridge" or mode=="direct" or mode=="http" or mode=="native","无效模式")
 must(req.guided==nil or req.guided==true,"无效普通模式标识")
 must(not req.create or req.guided==true and (mode=="direct" or mode=="http"),"新上游仅用于普通组播/HTTP")
 local state={mode=mode};if req.guided then state.guided=true end;local ops,changes={},{}
 local function op(t,k,v) ops[#ops+1]={op=t,key=k,value=v} end
 local function set(k,v) op("set",k,v) end
 local function add(k,v) op("add_list",k,v) end
 local function rule(id,options,srcs)
  set("firewall."..id,"rule")
  for _,k in ipairs(sorted(options)) do set("firewall."..id.."."..k,options[k]) end
  for _,v in ipairs(srcs or {}) do add("firewall."..id..".src_ip",v) end
 end
 local function result(service,nft)
  return {ok=true,ops=ops,changes=changes,state=state,request=state,service=service,nft=nft}
 end
 if mode=="off" then changes[1]="关闭 IPTV：仅恢复本管理器拥有的设置；已有手动配置保持原样";return result() end
 reserve(s)
 for _,service in ipairs({"igmpproxy","udpxy"}) do
  must(s.services and s.services[service]~=nil and not isactive(s.services[service]),"已有手动 IPTV 服务运行或开机启用，请先手动处理")
 end
 must(not s.services or not isactive(s.services.omcproxy),"已有组播代理运行或开机启用，请先停止")
 if mode=="bridge" then
  local up=req.uplink
  local access=req.access or "dedicated"
  must(access=="dedicated" or access=="trunk","无效的机顶盒接入方式")
  local trunk=access=="trunk"
  must(req.ports==nil or req.port==nil,"端口选择重复")
  local asked=req.ports or {req.port}
  must(type(asked)=="table" and #asked>=1 and #asked<=16 and (not trunk or #asked==1),"请选择机顶盒端口；单线复用仅需一个端口")
  local down,selected={},{}
  for k,port in pairs(asked) do
   must(type(k)=="number" and k>=1 and k<=#asked and k%1==0 and dev(port) and not selected[port],"无效或重复的机顶盒端口")
   local pd=device(s,port);must(pd.lan==true and (pd.physical_lan==true or pd.physical_lan==nil and port:match("^lan%d+$")),"端口不属于物理 LAN")
   port_free(s,port);selected[port]=true;down[#down+1]=port
  end
  table.sort(down)
  must(dev(up) and up:match("^pon%d+$") and not selected[up],"请选择现有物理 PON 上联设备")
  device(s,up)
  if req.guided then
   must(req.management_confirm==true,"请确认独立管理网口");must(device(s,up).physical_pon==true,"物理光口未确认")
   local es={};local eligible=M.eligibility(s);for _,v in ipairs(trunk and eligible.trunks or eligible.ports) do es[v.name]=true end
   -- In trunk mode the selected LAN retains its untagged management path.
   for _,port in ipairs(down) do
    must(es[port],"必须保留已连接可管理 LAN 口，并选择可用物理端口")
   end
   state.management_confirm=true
  end
  local svc=req.service_vlan; local mc=req.multicast_vlan or "";local igmp=req.igmp_vlan or ""
  must(decimal(svc,1,4094),"业务 VLAN 必须为 1–4094")
  must(mc=="" or decimal(mc,1,4094),"组播 VLAN 无效")
  must(igmp=="" or decimal(igmp,1,4094),"IGMP VLAN 无效")
  must(mc=="" or mc~=svc,"组播 VLAN 与业务 VLAN 相同，请留空")
  must(not trunk or igmp=="" or igmp==svc,"单线复用的组成员报告经业务 VLAN 发送")
  must(req.snooping==nil or type(req.snooping)=="boolean","无效的组播侦听设置")
  must(req.querier==nil or type(req.querier)=="boolean","无效的组播查询器设置")
  local snooping=req.snooping
  if snooping==nil then snooping=trunk and mc~="" end
  must(not req.querier or snooping,"先开启组播侦听，再启用查询器")
  must(not (trunk and mc~="") or snooping,"独立组播 VLAN 的单线复用需要组播侦听")
  local vids={[svc]=true};if mc~="" then vids[mc]=true end;if igmp~="" then vids[igmp]=true end
  local network=cfgmap(s,"network");local br
  local function vlan_collision(x,lower,vid)
   local virtual=lower.."."..vid
   return x.name==virtual or ref(x,virtual) or x.ifname==lower and tostring(x.vid)==vid
  end
  for k,x in pairs(network) do
   if x[".type"]=="device" and x.name=="br-lan" then
    must(not br and ident(k) and x.type=="bridge" and x.vlan_filtering~="1","当前 LAN 网桥使用高级配置，请在专业模式设置。")
    br=k;must(type(x.ports)=="table","请选择可用物理 LAN 端口。")
    for _,port in ipairs(down) do must(has(x.ports,port),"选择的端口不在家庭 LAN") end
    local seen={};local keep=false
    for _,v in ipairs(x.ports) do
     must(dev(v) and not seen[v],"br-lan 端口列表无效");seen[v]=true
     if not selected[v] or trunk then
      local other=device(s,v)
      if other.lan==true and (other.physical_lan==true or other.physical_lan==nil and v:match("^lan%d+$")) and (not req.guided or other.carrier==true) then keep=true end
     end
    end
    must(keep,"必须保留至少一个可管理的物理 LAN 端口")
   else
    for _,port in ipairs(down) do must(not ref(x,port) and x.name~=port,"端口已用于其他网络配置："..k) end
    must(not(x[".type"]=="bridge-vlan" and x.device=="br-lan"),"当前 LAN 网桥有 VLAN 配置，请在专业模式调整。")
   end
   for vid in pairs(vids) do must(not vlan_collision(x,up,vid),"VLAN 已被现有网络使用："..vid) end
   if trunk then must(not vlan_collision(x,down[1],svc),"LAN 已配置该业务 VLAN") end
   must(not(x[".type"]=="device" and has(x.ports,up)),"PON 上联已是网桥端口")
  end
  must(br,"没有可用的 br-lan")
  must(network.lan and network.lan[".type"]=="interface" and network.lan.device=="br-lan","现有 LAN 管理接口不使用 br-lan")
  for k,x in pairs(cfgmap(s,"firewall")) do
   for _,port in ipairs(down) do must(not ref(x,port) and not has(x.src_device,port) and not has(x.dest_device,port),"端口已有专用防火墙设置："..k) end
  end
  for _,x in ipairs(s.devices or {}) do
   must(x.name~="br-iptv" and x.name~="ct-iptv-svc" and x.name~="ct-iptv-mc" and x.name~="ct-iptv-igmp" and x.name~="ct-iptv-lan","存在冲突的 IPTV 运行时设备")
   for vid in pairs(vids) do must(x.name~=up.."."..vid,"VLAN 运行时设备已存在："..vid) end
   if trunk then must(x.name~=down[1].."."..svc,"LAN VLAN 运行时设备已存在") end
  end
  local igport=trunk and "ct-iptv-svc" or igmp==svc and "ct-iptv-svc" or igmp~="" and igmp==mc and "ct-iptv-mc" or igmp~="" and "ct-iptv-igmp" or mc~="" and "ct-iptv-mc" or "ct-iptv-svc"
  local ports={"ct-iptv-svc"}
  local function vlan(id,name,v,lower)
   local k="network.ponwrt_iptv_"..id;set(k,"device");set(k..".type","8021q");set(k..".ifname",lower or up);set(k..".vid",v);set(k..".name",name)
   return k
  end
  local wireports={}
  if trunk then
   vlan("lan","ct-iptv-lan",svc,down[1]);ports[#ports+1]="ct-iptv-lan";wireports[1]="ct-iptv-lan"
  else
   for _,port in ipairs(down) do op("del_list","network."..br..".ports",port);ports[#ports+1]=port;wireports[#wireports+1]=port end
  end
  vlan("svc","ct-iptv-svc",svc)
  if mc~="" then local k=vlan("mc","ct-iptv-mc",mc);set(k..".learning","0");ports[#ports+1]="ct-iptv-mc" end
  if igport=="ct-iptv-igmp" then vlan("igmp","ct-iptv-igmp",igmp);ports[#ports+1]=igport end
  local b="network.ponwrt_iptv_bridge";set(b,"device");set(b..".type","bridge");set(b..".name","br-iptv");set(b..".stp","0");set(b..".igmp_snooping",snooping and "1" or "0");set(b..".multicast_querier",req.querier and "1" or "0")
  for _,v in ipairs(ports) do add(b..".ports",v) end
  local i="network.ponwrt_iptv";set(i,"interface");set(i..".proto",req.relay and "static" or "none");set(i..".device","br-iptv");set(i..".auto","1");set(i..".delegate","0")
  local n={"table bridge ponwrt_iptv","flush table bridge ponwrt_iptv","table bridge ponwrt_iptv {"," chain iptv_forward {"}
  local function line(a,b,match,target) n[#n+1]=string.format('  iifname "%s" oifname "%s" %s counter %s',a,b,match or "",target) end
  local membership={"ether type ip ip protocol igmp","ether type ip6 meta l4proto ipv6-icmp icmpv6 type { 130, 131, 132, 143 }"}
  for _,port in ipairs(wireports) do
   if igport~="ct-iptv-svc" then for _,m in ipairs(membership) do line(port,"ct-iptv-svc",m,"drop") end end
   line(port,"ct-iptv-svc","","accept");line("ct-iptv-svc",port,"","accept")
   if mc~="" then
    line("ct-iptv-mc",port,"ether type ip ip daddr 224.0.0.0/4 ip protocol udp","accept")
    line("ct-iptv-mc",port,"ether type ip6 ip6 daddr ff00::/8 meta l4proto udp","accept")
    if igport=="ct-iptv-mc" then for _,m in ipairs(membership) do line("ct-iptv-mc",port,m,"accept") end end
   end
   if igport~="ct-iptv-svc" then
    for _,m in ipairs(membership) do
     line(port,igport,m,"accept")
     if igport~="ct-iptv-mc" then line(igport,port,m,"accept") end
    end
   end
  end
  n[#n+1]="  counter drop";n[#n+1]=" }";n[#n+1]=' chain forward { type filter hook forward priority filter; policy accept; meta ibrname "br-iptv" jump iptv_forward; }'
  if trunk and mc~="" then
   n[#n+1]=' chain multicast_ingress { type filter hook prerouting priority -200; policy accept; iifname "ct-iptv-mc" ether type ip ip daddr 224.0.0.0/4 ip protocol udp accept; iifname "ct-iptv-mc" ether type ip6 ip6 daddr ff00::/8 meta l4proto udp accept; iifname "ct-iptv-mc" counter drop; }'
   n[#n+1]=' chain multicast_output { type filter hook output priority filter; policy accept; oifname "ct-iptv-mc" counter drop; }'
  end
  local relay=req.relay
  local inet={}
  if relay then
   must(type(relay)=="table","无效转播配置")
   local fields={ipaddr=true,prefix=true,listen_addr=true,port=true,ipv6=true}
   for k in pairs(relay) do must(fields[k],"未知转播设置") end
   must(relay.ipv6==nil or type(relay.ipv6)=="boolean","无效 IPv6 组播设置")
   assert_nonoverlap(s,relay.ipaddr,relay.prefix)
   must(s.table_busy==false,"IPTV 独立 IPv4 路由表待核对")
   for _,v in pairs(network) do must(tostring(v.ip4table or "")~=TABLE_ID and tostring(v.table or "")~=TABLE_ID and tostring(v.lookup or "")~=TABLE_ID,"IPTV 路由表已占用") end
   local zoneName="pw_iptv_relay"
   for _,v in pairs(cfgmap(s,"firewall")) do
    must(v.name~=zoneName and v.src~=zoneName and v.dest~=zoneName and not has(v.network,"ponwrt_iptv") and not ref(v,"br-iptv"),"IPTV 防火墙区域已占用")
   end
   local di,downs=iface(s,"lan");local dz=zone(s,"lan")
   must(di.device=="br-lan" and dz=="lan","转播使用标准家庭 LAN")
   local bind,port=relay.listen_addr,relay.port
   must(ip4(bind) and has(downs,bind),"必须绑定现有 LAN IPv4 地址")
   must(decimal(port,1024,65535),"HTTP 端口必须为 1024–65535")
   must(not(s.listeners and (has(s.listeners,port) or has(s.listeners,bind..":"..port))),"端口已被占用")
   local old=template(s,"udpxy")
   local k="udpxy."..(old or "ponwrt_iptv_http");if not old then set(k,"udpxy") end
   if old and s.udpxy[old].graphite_reconfigure=="1" then op("delete",k..".graphite_reconfigure") end
   for _,v in ipairs({{"disabled","0"},{"bind",bind},{"port",port},{"source","br-iptv"},{"status","1"},{"respawn","1"},{"ipv6",relay.ipv6 and "1" or "0"}}) do set(k.."."..v[1],v[2]) end
   add(i..".ipaddr",relay.ipaddr.."/"..relay.prefix)
   for _,key in ipairs({"defaultroute","peerdns"}) do set(i.."."..key,"0") end
   set(i..".ip4table",TABLE_ID);set(i..".ipv6",relay.ipv6 and "1" or "0");set(b..".ipv6",relay.ipv6 and "1" or "0")
   local z="firewall.ponwrt_iptv_relay_zone";set(z,"zone");set(z..".name",zoneName);add(z..".network","ponwrt_iptv")
   for _,key in ipairs({"input","output","forward"}) do set(z.."."..key,"DROP") end
   set(z..".masq","0");set(z..".masq6","0")
   rule("ponwrt_iptv_http_lan",{name="PonWrt IPTV HTTP LAN",src=dz,family="ipv4",proto="tcp",dest_ip=bind,dest_port=port,target="ACCEPT"})
   rule("ponwrt_iptv_http_reject",{name="PonWrt IPTV HTTP outside LAN",src="*",family="ipv4",proto="tcp",dest_ip=bind,dest_port=port,target="REJECT"})
   rule("ponwrt_iptv_relay_udp",{name="PonWrt IPTV multicast to relay",src=zoneName,family="ipv4",proto="udp",dest_ip="224.0.0.0/4",target="ACCEPT"})
   rule("ponwrt_iptv_relay_igmpin",{name="PonWrt IPTV IGMP input",src=zoneName,family="ipv4",proto="igmp",target="ACCEPT"})
   rule("ponwrt_iptv_relay_igmpout",{name="PonWrt IPTV IGMP output",dest=zoneName,family="ipv4",proto="igmp",target="ACCEPT"})
   local function v6rule(id,opts)
    rule(id,opts)
    for _,t in ipairs({"130","131","132","143","135","136"}) do add("firewall."..id..".icmp_type",t) end
   end
   if relay.ipv6 then
    rule("ponwrt_iptv_relay_udp6",{name="PonWrt IPTV IPv6 multicast to relay",src=zoneName,family="ipv6",proto="udp",dest_ip="ff00::/8",target="ACCEPT"})
    v6rule("ponwrt_iptv_relay_mldin",{name="PonWrt IPTV MLD input",src=zoneName,family="ipv6",proto="icmp",target="ACCEPT"})
    v6rule("ponwrt_iptv_relay_mldout",{name="PonWrt IPTV MLD output",dest=zoneName,family="ipv6",proto="icmp",target="ACCEPT"})
   end
   -- The forwarding chain continues to govern the STB bridge unchanged.
   -- Local bridge delivery is distinct; only the carrier multicast VLAN(s)
   -- and designated membership VLAN reach the local relay.
   n[#n+1]=' chain relay_local_input { type filter hook input priority filter; policy accept;'
   local ingress={"ct-iptv-svc"};if mc~="" then ingress[#ingress+1]="ct-iptv-mc" end
   for _,v in ipairs(ingress) do
    n[#n+1]='  iifname "'..v..'" ether type ip ip daddr 224.0.0.0/4 ip protocol udp accept'
    if relay.ipv6 then n[#n+1]='  iifname "'..v..'" ether type ip6 ip6 daddr ff00::/8 meta l4proto udp accept' end
   end
   n[#n+1]='  iifname "'..igport..'" ether type ip ip protocol igmp accept'
   if relay.ipv6 then n[#n+1]='  iifname "'..igport..'" ether type ip6 meta l4proto ipv6-icmp icmpv6 type { 130, 131, 132, 143, 135, 136 } accept' end
   n[#n+1]='  meta ibrname "br-iptv" counter drop;'
   n[#n+1]=' }'
   n[#n+1]=' chain relay_local_output { type filter hook output priority filter; policy accept;'
   n[#n+1]='  oifname "'..igport..'" ether type ip ip protocol igmp accept'
   if relay.ipv6 then n[#n+1]='  oifname "'..igport..'" ether type ip6 meta l4proto ipv6-icmp icmpv6 type { 130, 131, 132, 143, 135, 136 } accept' end
   if req.querier then for _,v in ipairs(wireports) do
    n[#n+1]='  oifname "'..v..'" ether type ip ip protocol igmp igmp type 0x11 accept'
    if relay.ipv6 then n[#n+1]='  oifname "'..v..'" ether type ip6 meta l4proto ipv6-icmp icmpv6 type 130 accept' end
   end end
   n[#n+1]='  meta obrname "br-iptv" counter drop;'
   n[#n+1]=' }'
   local up='iifname "br-iptv" ';local out='oifname "br-iptv" '
   inet={"table inet ponwrt_iptv","flush table inet ponwrt_iptv","table inet ponwrt_iptv {"," chain iptv_input { type filter hook input priority -6; policy accept;",
    "  "..up.."ip daddr 224.0.0.0/4 meta l4proto udp accept","  "..up.."ip protocol igmp accept"}
   if relay.ipv6 then
    inet[#inet+1]="  "..up.."ip6 daddr ff00::/8 meta l4proto udp accept"
    inet[#inet+1]="  "..up.."meta l4proto ipv6-icmp icmpv6 type { 130, 131, 132, 143, 135, 136 } accept"
   end
   inet[#inet+1]="  "..up.."counter drop"
   inet[#inet+1]=string.format('  ip daddr %s tcp dport %s iifname != { "br-lan", "lo" } counter drop',bind,port)
   inet[#inet+1]=" }";inet[#inet+1]=" chain iptv_forward { type filter hook forward priority -6; policy accept;"
   inet[#inet+1]="  "..up.."counter drop";inet[#inet+1]="  "..out.."counter drop";inet[#inet+1]=" }"
   inet[#inet+1]=" chain iptv_output { type filter hook output priority -6; policy accept;"
   inet[#inet+1]="  "..out.."ip protocol igmp accept"
   if relay.ipv6 then inet[#inet+1]="  "..out.."meta l4proto ipv6-icmp icmpv6 type { 130, 131, 132, 143, 135, 136 } accept" end
   inet[#inet+1]="  "..out.."counter drop";inet[#inet+1]=" }";inet[#inet+1]="}"
   state.relay={ipaddr=relay.ipaddr,prefix=relay.prefix,listen_addr=bind,port=port,ipv6=relay.ipv6==true}
  end
  n[#n+1]="}"
  for _,v in ipairs(inet) do n[#n+1]=v end
  local f="firewall.ponwrt_iptv_bridge";set(f,"include");set(f..".type","nftables");set(f..".position","ruleset-append");set(f..".path","/etc/ponwrt-iptv.nft");set(f..".enabled","1")
  if req.ports~=nil then state.ports=down else state.port=down[1] end
  if req.access~=nil then state.access=access end
  if req.snooping~=nil then state.snooping=snooping end
  if req.querier~=nil then state.querier=req.querier end
  state.uplink=up;state.service_vlan=svc;state.multicast_vlan=mc;state.igmp_vlan=igmp
  changes={trunk and ("在 "..down[1].." 保留原 LAN，并交接带标签的 IPTV 业务 VLAN "..svc) or ("将 "..table.concat(down,"、").." 用于机顶盒专口；其他 LAN 保持正常连接"),"建立独立 IPTV 网桥及定向组播转发；其他上网配置保持原样"}
  if state.relay then changes[#changes+1]="同时启动 HTTP 转播，家庭 LAN 地址 "..state.relay.listen_addr..":"..state.relay.port end
  return result(state.relay and "udpxy" or nil,table.concat(n,"\n").."\n")
 end
 if mode=='native' then
  must(req.guided==true and req.downstream=='lan' and not req.create,'运营商 IPTV 接入需要普通模式 LAN')
  local service,nft
  state.native,service,nft=native_plan(req,s,set,add,rule)
  state.downstream='lan';changes={'创建独立 IPTV 业务 VLAN','仅将指定目标网段经 IPTV 专线访问；保留日常上网线路'}
  if state.native.multicast then changes[#changes+1]='创建独立组播 VLAN 并启用 IGMP 代理' end
  return result(service,nft)
 end
 local dual=req.ipv6==true
 if dual then state.ipv6=true;must(req.guided==true,"请在普通模式开启独立 IPv6 组播上游");must(s.dae_active~=true,"请先停止 DAE，再配置 IPv6 IPTV") end
 local u,d=req.upstream,req.downstream
 must(d=="lan" and u~="lan" and u~="wan" and u~="wan6" and u~=d,"需选择独立 IPTV 上联和 LAN 下联（非互联网 WAN）")
 local di,downs=iface(s,d);local dz=zone(s,d)
 local uz,ups,updev,created
 if req.guided then safe_lan(s) end
 if req.create then
  must(not u or u=="" or u==UP,"上游选择冲突")
  u,uz,updev,created=new_upstream(req,s,set,add,rule)
 else
  local ui
  if req.guided then ui,uz=safe_existing(s,u,dual) else ui=iface(s,u);uz=zone(s,u) end
  ui,ups=iface(s,u,dual);updev=ui.device
  must(not dual or ipv6_address(ui),"独立 IPTV 上游尚无 IPv6 地址")
 end
 must(updev~=di.device and uz~=dz and uz~="wan","上游与下游设备/区域冲突")
 state.upstream=u;state.downstream=d
 if created then state.create=created;state.guided=true end
 local function describe_creation()
  return "新建独立 "..updev.." IPTV IPv4 上游（"..created.proto.."），并建立独立 IPTV 防火墙区域及必要规则。"
 end
 -- Scoped earlier hooks limit IPTV traffic even if a prior wildcard
 -- ACCEPT rule exists; normal fw4 still checks the explicit allow rules.
 local function routed_guard(mode,srcs,httpbind,httpport,srcs6)
  if not req.guided then return nil end
  local match=srcs and "ip saddr { "..table.concat(srcs,", ").." } " or ""
  local up=string.format('iifname "%s" ',updev)
  local out=string.format('oifname "%s" ',updev)
  local lines={"table inet ponwrt_iptv","flush table inet ponwrt_iptv","table inet ponwrt_iptv {",
    " chain iptv_input { type filter hook input priority -6; policy accept;",
    "  "..up.."meta nfproto ipv4 udp sport 67 udp dport 68 accept",
    "  "..up..(dual and "" or match).."ip protocol igmp accept"}
  if mode=="http" then lines[#lines+1]="  "..up.."ip daddr 224.0.0.0/4 meta l4proto udp accept" end
  local match6=srcs6 and "ip6 saddr { "..table.concat(srcs6,", ").." } " or ""
  if dual then
   lines[#lines+1]="  "..up.."ip6 saddr fe80::/10 meta l4proto ipv6-icmp icmpv6 type { 130, 131, 132, 143 } accept"
   lines[#lines+1]="  "..up.."meta l4proto ipv6-icmp icmpv6 type { 135, 136 } ip6 hoplimit 255 accept"
   if mode=="http" then lines[#lines+1]="  "..up.."ip6 daddr ff00::/8 meta l4proto udp accept" end
  end
  lines[#lines+1]="  "..up.."counter drop"
  if mode=="http" then lines[#lines+1]=string.format('  ip daddr %s tcp dport %s iifname != { "%s", "lo" } counter drop',httpbind,httpport,di.device) end
  lines[#lines+1]=" }";lines[#lines+1]=" chain iptv_forward { type filter hook forward priority -6; policy accept;"
  if mode=="direct" then
   lines[#lines+1]=string.format('  %soifname "%s" %sip daddr 224.0.0.0/4 meta l4proto udp accept',up,di.device,match)
   if dual then lines[#lines+1]=string.format('  %soifname "%s" %sip6 daddr ff00::/8 meta l4proto udp accept',up,di.device,match6) end
  end
  lines[#lines+1]="  "..up.."counter drop";lines[#lines+1]="  "..out.."counter drop";lines[#lines+1]=" }"
  if dual then
   lines[#lines+1]=" chain iptv_output { type filter hook output priority -6; policy accept;"
   lines[#lines+1]="  "..out.."meta nfproto ipv4 udp sport 68 udp dport 67 accept"
   lines[#lines+1]="  "..out.."ip protocol igmp accept"
   lines[#lines+1]="  "..out.."meta l4proto ipv6-icmp icmpv6 type { 130, 131, 132, 143, 135, 136 } accept"
   lines[#lines+1]="  "..out.."counter drop"
   lines[#lines+1]=" }"
  end
  lines[#lines+1]="}"
  local f="firewall.ponwrt_iptv_routed_guard";set(f,"include");set(f..".type","nftables");set(f..".position","ruleset-append");set(f..".path","/etc/ponwrt-iptv.nft");set(f..".enabled","1")
  return table.concat(lines,"\n").."\n"
 end
 if mode=="direct" then
  local old=template(s,"igmpproxy")
  must(type(req.sources)=="table" and #req.sources>=1 and #req.sources<=8,"请填写 1–8 个运营商组播源 IPv4 CIDR")
  local sources,seen={},{}
  for k,v in pairs(req.sources) do must(type(k)=="number" and k>=1 and k<=#req.sources and k%1==0,"无效来源列表");must(cidr(v) and not seen[v],"无效或重复的来源 CIDR（必须为规范非 /0 单播网段）");seen[v]=true end
  for _,v in ipairs(req.sources) do sources[#sources+1]=v end
  local sources6
  if dual then
   must(type(s.omcproxy)=="table" and s.services and s.services.omcproxy~=nil and s.omcproxy_available==true,"缺少 IPv6 原生组播代理")
   -- Stock UCI package has WAN/WAN6 example profiles; never start those.
   -- Graphite has its own empty config and init, stock service stays disabled.
   must(next(s.omcproxy)==nil,"已有自定义原生组播代理配置")
   must(type(req.sources6)=="table" and #req.sources6>=1 and #req.sources6<=8,"请填写 1–8 个运营商组播源 IPv6 CIDR")
   sources6={};local used={}
   for k,v in pairs(req.sources6) do must(type(k)=="number" and k>=1 and k<=#req.sources6 and k%1==0,"无效 IPv6 来源列表");local q=cidr6(v);must(q and not used[q],"无效或重复的 IPv6 来源网络");used[q]=true end
   for _,v in ipairs(req.sources6) do sources6[#sources6+1]=cidr6(v) end
   local k="omcproxy.ponwrt_iptv_proxy";set(k,"proxy");set(k..".uplink",u);set(k..".downlink",d);set(k..".scope","realm")
   for _,v in ipairs(sources) do add(k..".altnet",v) end
   for _,v in ipairs(sources6) do add(k..".altnet",v) end
  else
  if not old then set("igmpproxy.ponwrt_iptv_main","igmpproxy");set("igmpproxy.ponwrt_iptv_main.quickleave","0") end
  -- Omitting zone is intentional: upstream init's zone option otherwise
  -- installs broad unscoped automatic ACCEPT rules for multicast.
  for _,p in ipairs({{"up",u,"upstream"},{"down",d,"downstream"}}) do
   local k="igmpproxy.ponwrt_iptv_"..p[1];set(k,"phyint");set(k..".network",p[2]);set(k..".direction",p[3]);if p[1]=="up" then for _,v in ipairs(sources) do add(k..".altnet",v) end end
  end
  end
  rule("ponwrt_iptv_igmp_up",{name="PonWrt IPTV IGMP upstream",src=uz,family="ipv4",proto="igmp",target="ACCEPT"},dual and {} or sources)
  rule("ponwrt_iptv_igmp_down",{name="PonWrt IPTV IGMP LAN",src=dz,family="ipv4",proto="igmp",target="ACCEPT"})
  rule("ponwrt_iptv_multicast",{name="PonWrt IPTV multicast",src=uz,dest=dz,family="ipv4",proto="udp",dest_ip="224.0.0.0/4",target="ACCEPT"},sources)
  if dual then
   for _,v in ipairs({"up","down"}) do
    local k="firewall.ponwrt_iptv_mld_"..v;set(k,"rule");set(k..".name","PonWrt IPTV MLD "..v);set(k..".src",v=="up" and uz or dz);set(k..".family","ipv6");set(k..".proto","icmp");set(k..".src_ip","fe80::/10");set(k..".target","ACCEPT")
    for _,t in ipairs({"130","131","132","143"}) do add(k..".icmp_type",t.."/0") end
   end
   local nd="firewall.ponwrt_iptv_nd";set(nd,"rule");set(nd..".name","PonWrt IPTV ND");set(nd..".src",uz);set(nd..".family","ipv6");set(nd..".proto","icmp");set(nd..".target","ACCEPT");add(nd..".icmp_type","135/0");add(nd..".icmp_type","136/0")
   rule("ponwrt_iptv_multicast6",{name="PonWrt IPTV IPv6 multicast",src=uz,dest=dz,family="ipv6",proto="udp",dest_ip="ff00::/8",target="ACCEPT"},sources6)
   state.sources6=sources6
  end
  state.sources=sources;changes={dual and "启用 IGMPv3 / MLDv2 原生组播代理（omcproxy）" or ("启动 igmpproxy，使用 IPTV 上联 "..u.." 和 LAN"),dual and "允许指定运营商 IPv4 / IPv6 源网段的组播。" or "允许指定运营商源网段的 IPv4 组播 UDP/IGMP。"}
  if created then table.insert(changes,1,describe_creation()) end
  return result(dual and "omcproxy" or "igmpproxy",routed_guard("direct",sources,nil,nil,sources6))
 end
 local old=template(s,"udpxy"); local port=req.port
 must(created or dual or #ups==1,"IPTV 上联有多个 IPv4 地址，请先明确地址配置")
 must(decimal(port,1024,65535),"HTTP 端口必须为 1024–65535")
 local bind=req.listen_addr;must(ip4(bind) and has(downs,bind),"必须绑定现有 LAN IPv4 地址")
 must(not(s.listeners and (has(s.listeners,port) or has(s.listeners,bind..":"..port))),"端口已被占用")
 local k="udpxy."..(old or "ponwrt_iptv_http");if not old then set(k,"udpxy") end
 if old and s.udpxy[old].graphite_reconfigure=="1" then op("delete",k..".graphite_reconfigure") end
 set(k..".disabled","0");set(k..".bind",bind);set(k..".port",port);set(k..".source",(created or dual) and updev or ups[1]);if dual then set(k..".ipv6","1") end;set(k..".status","1");set(k..".respawn","1")
 rule("ponwrt_iptv_http_lan",{name="PonWrt IPTV HTTP LAN",src=dz,family="ipv4",proto="tcp",dest_ip=bind,dest_port=port,target="ACCEPT"})
 rule("ponwrt_iptv_http_reject",{name="PonWrt IPTV HTTP outside LAN",src="*",family="ipv4",proto="tcp",dest_ip=bind,dest_port=port,target="REJECT"})
 -- A separate early input hook enforces LAN-only HTTP even if an
 -- existing firewall4 rule ACCEPTs traffic before our appended UCI rules.
 local f="firewall.ponwrt_iptv_http_guard";if not req.guided then set(f,"include");set(f..".type","nftables");set(f..".position","ruleset-append");set(f..".path","/etc/ponwrt-iptv.nft");set(f..".enabled","1") end
 local nft=string.format('table inet ponwrt_iptv\nflush table inet ponwrt_iptv\ntable inet ponwrt_iptv {\n chain http_input { type filter hook input priority -5; policy accept; ip daddr %s tcp dport %s iifname != { "%s", "lo" } counter drop; }\n}\n',bind,port,di.device)
 state.port=port;state.listen_addr=bind;changes={"启动 rtp2httpd，使用 "..u.." 的 IPv4 组播上游","HTTP 仅绑定 LAN "..bind..":"..port.."；非 LAN 接口数据包在常规防火墙前拒绝"}
 if req.guided then
  rule("ponwrt_iptv_http_mc",{name="PonWrt IPTV multicast to relay",src=uz,family="ipv4",proto="udp",dest_ip="224.0.0.0/4",target="ACCEPT"})
  rule("ponwrt_iptv_http_igmp",{name="PonWrt IPTV IGMP to relay",src=uz,family="ipv4",proto="igmp",target="ACCEPT"})
  if dual then
   rule("ponwrt_iptv_http_mc6",{name="PonWrt IPTV IPv6 multicast to relay",src=uz,family="ipv6",proto="udp",dest_ip="ff00::/8",target="ACCEPT"})
   for _,r in ipairs({{"mld","130/0 131/0 132/0 143/0","fe80::/10"},{"nd","135/0 136/0",nil}}) do
    local k="firewall.ponwrt_iptv_http_"..r[1];set(k,"rule");set(k..".name","PonWrt IPTV "..r[1]);set(k..".src",uz);set(k..".family","ipv6");set(k..".proto","icmp");set(k..".target","ACCEPT");if r[3] then set(k..".src_ip",r[3]) end;for t in r[2]:gmatch("%S+") do add(k..".icmp_type",t) end
   end
  end
  nft=routed_guard("http",nil,bind,port)
 end
 if created then table.insert(changes,1,describe_creation()) end
 return result("udpxy",nft)
end
function M.plan(req,s)
 local ok,r=pcall(build,req,s);if ok then return r end
 return {ok=false,errors={type(r)=="string" and r or "无效设置"},ops={},changes={}}
end
return M
