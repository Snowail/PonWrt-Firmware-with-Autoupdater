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
  if key:sub(1,1)~="." then must(defaults[key]==v,"已有自定义 "..c.." 配置") end
 end
 if c=="udpxy" then must(x.disabled=="1","已有启用的 udpxy 实例") end
 return k
end
local function device(s,n)
 must(dev(n),"无效网卡名称")
 for _,x in ipairs(s.devices or {}) do if x.name==n then return x end end
 bad("设备不存在："..n)
end
local function iface(s,n)
 must(ident(n),"无效逻辑接口")
 for _,x in ipairs(s.interfaces or {}) do
  if x.name==n then
   must(x.up==true or x.up==1 or x.up=="1","接口未上线："..n)
   must(dev(x.device),"接口没有可用设备："..n)
   local ips={}
   for _,v in ipairs(x.ipv4 or {}) do local a=type(v)=="table" and v.address or str(v):match("^([^/]+)");if ip4(a) then ips[#ips+1]=a end end
   must(#ips>0,"接口没有 IPv4 地址："..n);return x,ips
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
    must(p and decimal(p,1,32),"无法确认其他接口的 IPv4 网段；请用专业模式")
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
local function safe_existing(s,n)
 local i=must(cfgmap(s,"network")[n],"上游不是明确配置的逻辑接口")
 local ui=iface(s,n)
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
 must(zz and (zz.input=="DROP" or zz.input=="REJECT") and (zz.forward=="DROP" or zz.forward=="REJECT") and zz.masq~="1" and zz.masq6~="1","需要无 NAT、拒绝入站和转发的独立 IPTV 区")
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
local function eligible_port(s,x)
 must(physical_lan(x),"不是板载物理 LAN 成员")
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
 for _,v in ipairs(s.devices or {}) do if v.name~=x.name and physical_lan(v) and v.carrier==true and has(net[br].ports,v.name) then other=true end end
 must(other,"必须保留另一个已连接的管理 LAN 口")
 for _,v in pairs(cfgmap(s,"firewall")) do must(not ref(v,x.name) and not has(v.src_device,x.name) and not has(v.dest_device,x.name),"端口有专用规则") end
 return true
end
function M.eligibility(s)
 local out={upstream={},downstream={},ports={},pon={}}
 local lan=pcall(safe_lan,s)
 for _,x in ipairs(s.devices or {}) do
  if dev(x.name) and x.name:match("^pon%d+$") and x.physical_pon==true then out.pon[#out.pon+1]={name=x.name}
  elseif lan and dev(x.name) and pcall(eligible_port,s,x) then out.ports[#out.ports+1]={name=x.name,carrier=x.carrier} end
 end
 if lan then out.downstream[1]={name="lan",device="br-lan"} end
 if lan then for _,x in ipairs(s.interfaces or {}) do
  if pcall(safe_existing,s,x.name) then out.upstream[#out.upstream+1]={name=x.name,device=x.device} end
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
 must(s.table_busy==false,"无法确认 IPTV 独立 IPv4 路由表可用")
 for _,v in pairs(fw) do
  must(v.name~=ZONE and v.src~=ZONE and v.dest~=ZONE and not has(v.network,UP) and not ref(v,name),"现有防火墙占用新 IPTV 接口")
  -- Arbitrary user nft/forwarding policies require manual review.
  must(not(v[".type"]=="include" and v.enabled~="0" ),"存在自定义防火墙 include；请用专业模式")
 end
 local n="network.ponwrt_iptv_updev";set(n,"device");set(n..".name",name);set(n..".type","8021q");set(n..".ifname",x.pon);set(n..".vid",x.vid);set(n..".ipv6","0")
 local k="network."..UP;set(k,"interface");set(k..".device",name);set(k..".proto",x.proto);set(k..".auto","1")
 for _,key in ipairs({"defaultroute","peerdns","delegate","ipv6"}) do set(k.."."..key,"0") end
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
 set(z..".input","DROP");set(z..".output","ACCEPT");set(z..".forward","DROP");set(z..".masq","0");set(z..".masq6","0");set(z..".family","ipv4")
 if x.proto=="dhcp" then rule("ponwrt_iptv_dhcp",{name="PonWrt IPTV DHCP client",src=ZONE,family="ipv4",proto="udp",src_port="67",dest_port="68",target="ACCEPT"}) end
 local state={pon=x.pon,vid=x.vid,proto=x.proto}
 if x.proto=="static" then state.ipaddr=x.ipaddr;state.prefix=x.prefix end
 return UP,ZONE,name,state
end
local function reserve(s)
 for _,c in ipairs({"network","firewall","igmpproxy","udpxy"}) do
  for k,x in pairs(cfgmap(s,c)) do
   must(not k:match("^luci_iptv") and not k:match("^ponwrt_iptv"),"已有 IPTV 保留配置，请先手动处理："..c.."."..k)
   if c=="network" then
    local n=x.name or x.device
    must(n~="br-iptv" and n~="ct-iptv-svc" and n~="ct-iptv-mc" and n~="ct-iptv-igmp","已有 IPTV 网桥设备冲突")
   end
  end
 end
end
local function build(req,s)
 must(type(req)=="table" and type(s)=="table","无效请求")
 local allowed={mode=true,port=true,uplink=true,service_vlan=true,multicast_vlan=true,igmp_vlan=true,upstream=true,downstream=true,sources=true,listen_addr=true,guided=true,create=true,management_confirm=true,operator_confirm=true}
 for k in pairs(req) do must(allowed[k],"未知 IPTV 设置字段") end
 local mode=req.mode
 must(mode=="off" or mode=="bridge" or mode=="direct" or mode=="http","无效模式")
 must(req.guided==nil or req.guided==true,"无效普通模式标识")
 must(not req.create or req.operator_confirm==true,"请确认使用运营商授权的 VLAN/配置")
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
 if mode=="bridge" then
  local port=req.port; local up=req.uplink
  must(dev(port),"只能选择物理 LAN 端口")
  local pd=device(s,port);must(pd.lan==true and (pd.physical_lan==true or pd.physical_lan==nil and port:match("^lan%d+$")),"端口不属于物理 LAN")
  must(dev(up) and up:match("^pon%d+$") and up~=port,"请选择现有物理 PON 上联设备")
  device(s,up)
  if req.guided then must(req.management_confirm==true and req.operator_confirm==true,"请确认独立管理网口与运营商授权");must(device(s,up).physical_pon==true,"物理光口未确认");must(has((function()local a={};for _,v in ipairs(M.eligibility(s).ports) do a[#a+1]=v.name end;return a end)(),port),"必须保留另一个已连接可管理 LAN 口");state.management_confirm=true;state.operator_confirm=true end
  local svc=req.service_vlan; local mc=req.multicast_vlan or "";local igmp=req.igmp_vlan or ""
  must(decimal(svc,1,4094),"业务 VLAN 必须为 1–4094")
  must(mc=="" or decimal(mc,1,4094),"组播 VLAN 无效")
  must(igmp=="" or decimal(igmp,1,4094),"IGMP VLAN 无效")
  must(mc=="" or mc~=svc,"组播 VLAN 与业务 VLAN 相同，请留空")
  local vids={[svc]=true};if mc~="" then vids[mc]=true end;if igmp~="" then vids[igmp]=true end
  local network=cfgmap(s,"network");local br
  for k,x in pairs(network) do
   if x[".type"]=="device" and x.name=="br-lan" then
    must(not br and ident(k) and x.type=="bridge" and x.vlan_filtering~="1","br-lan 结构不支持安全自动分离")
    br=k;must(type(x.ports)=="table" and has(x.ports,port) and #x.ports>=2,"所选端口不是可安全分离的 br-lan 成员")
    local seen={};local keep=false
    for _,v in ipairs(x.ports) do
     must(dev(v) and not seen[v],"br-lan 端口列表不安全");seen[v]=true
     if v~=port then
      local other=device(s,v);if other.lan==true and (other.physical_lan==true or other.physical_lan==nil and v:match("^lan%d+$")) then keep=true end
     end
    end
    must(keep,"必须保留至少一个其他物理 LAN 端口")
   else
    must(not ref(x,port) and x.name~=port,"端口已用于其他网络配置："..k)
    must(not(x[".type"]=="bridge-vlan" and x.device=="br-lan"),"br-lan 有 VLAN 配置，不自动修改")
   end
   for vid in pairs(vids) do
    local virtual=up.."."..vid
    must(x.name~=virtual and not ref(x,virtual) and not(x.ifname==up and tostring(x.vid)==vid),"VLAN 已被现有网络使用："..vid)
   end
   must(not(x[".type"]=="device" and has(x.ports,up)),"PON 上联已是网桥端口")
  end
  must(br,"没有可安全分离的 br-lan")
  must(network.lan and network.lan[".type"]=="interface" and network.lan.device=="br-lan","现有 LAN 管理接口不使用 br-lan")
  for k,x in pairs(cfgmap(s,"firewall")) do
   must(not ref(x,port) and not has(x.src_device,port) and not has(x.dest_device,port),"端口已有专用防火墙设置："..k)
  end
  for _,x in ipairs(s.devices or {}) do
   must(x.name~="br-iptv" and x.name~="ct-iptv-svc" and x.name~="ct-iptv-mc" and x.name~="ct-iptv-igmp","存在冲突的 IPTV 运行时设备")
   for vid in pairs(vids) do must(x.name~=up.."."..vid,"VLAN 运行时设备已存在："..vid) end
  end
  local igport=igmp==svc and "ct-iptv-svc" or igmp~="" and igmp==mc and "ct-iptv-mc" or igmp~="" and "ct-iptv-igmp" or mc~="" and "ct-iptv-mc" or "ct-iptv-svc"
  local ports={port,"ct-iptv-svc"};local function vlan(id,name,v)
   local k="network.ponwrt_iptv_"..id;set(k,"device");set(k..".type","8021q");set(k..".ifname",up);set(k..".vid",v);set(k..".name",name)
  end
  op("del_list","network."..br..".ports",port)
  vlan("svc","ct-iptv-svc",svc)
  if mc~="" then vlan("mc","ct-iptv-mc",mc);ports[#ports+1]="ct-iptv-mc" end
  if igport=="ct-iptv-igmp" then vlan("igmp","ct-iptv-igmp",igmp);ports[#ports+1]=igport end
  local b="network.ponwrt_iptv_bridge";set(b,"device");set(b..".type","bridge");set(b..".name","br-iptv");set(b..".stp","0");set(b..".igmp_snooping","0")
  for _,v in ipairs(ports) do add(b..".ports",v) end
  local i="network.ponwrt_iptv";set(i,"interface");set(i..".proto","none");set(i..".device","br-iptv");set(i..".auto","1");set(i..".delegate","0")
  local n={"table bridge ponwrt_iptv","flush table bridge ponwrt_iptv","table bridge ponwrt_iptv {"," chain iptv_forward {"}
  local function line(a,b,match,target) n[#n+1]=string.format('  iifname "%s" oifname "%s" %s counter %s',a,b,match or "",target) end
  if igport~="ct-iptv-svc" then line(port,"ct-iptv-svc","ether type ip ip protocol igmp","drop") end
  line(port,"ct-iptv-svc","","accept");line("ct-iptv-svc",port,"","accept")
  if mc~="" then line("ct-iptv-mc",port,"ether type ip ip daddr 224.0.0.0/4","accept") end
  if igport~="ct-iptv-svc" then line(port,igport,"ether type ip ip protocol igmp","accept") end
  n[#n+1]="  counter drop";n[#n+1]=" }";n[#n+1]=' chain forward { type filter hook forward priority filter; policy accept; meta ibrname "br-iptv" jump iptv_forward; }';n[#n+1]="}"
  local f="firewall.ponwrt_iptv_bridge";set(f,"include");set(f..".type","nftables");set(f..".position","ruleset-append");set(f..".path","/etc/ponwrt-iptv.nft");set(f..".enabled","1")
  state.port=port;state.uplink=up;state.service_vlan=svc;state.multicast_vlan=mc;state.igmp_vlan=igmp
  changes={"将 "..port.." 从 br-lan 移出；该端口不再提供路由器管理连接","创建独立 br-iptv、指定 PON VLAN 和仅限该网桥的 nftables 转发过滤","保留其他 LAN/WAN/PON 接口及规则"}
  return result(nil,table.concat(n,"\n").."\n")
 end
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
  if req.guided then ui,uz=safe_existing(s,u) else ui=iface(s,u);uz=zone(s,u) end
  ui,ups=iface(s,u);updev=ui.device
 end
 must(updev~=di.device and uz~=dz and uz~="wan","上游与下游设备/区域冲突")
 state.upstream=u;state.downstream=d
 if created then state.create=created;state.guided=true;state.operator_confirm=true end
 local function describe_creation()
  return "新建独立 "..updev.." IPTV IPv4 上游（"..created.proto.."），不接管宽带默认路由/DNS，不修改 WAN/LAN 或校准；专用防火墙区无 NAT，禁入站/转发（仅必要规则）"
 end
 -- Scoped earlier hooks limit IPTV traffic even if a prior wildcard
 -- ACCEPT rule exists; normal fw4 still checks the explicit allow rules.
 local function routed_guard(mode,srcs,httpbind,httpport)
  if not req.guided then return nil end
  local match=srcs and "ip saddr { "..table.concat(srcs,", ").." } " or ""
  local up=string.format('iifname "%s" ',updev)
  local out=string.format('oifname "%s" ',updev)
  local lines={"table inet ponwrt_iptv","flush table inet ponwrt_iptv","table inet ponwrt_iptv {",
    " chain iptv_input { type filter hook input priority -6; policy accept;",
    "  "..up.."meta nfproto ipv4 udp sport 67 udp dport 68 accept",
    "  "..up..match.."ip protocol igmp accept"}
  if mode=="http" then lines[#lines+1]="  "..up.."ip daddr 224.0.0.0/4 meta l4proto udp accept" end
  lines[#lines+1]="  "..up.."counter drop"
  if mode=="http" then lines[#lines+1]=string.format('  ip daddr %s tcp dport %s iifname != { "%s", "lo" } counter drop',httpbind,httpport,di.device) end
  lines[#lines+1]=" }";lines[#lines+1]=" chain iptv_forward { type filter hook forward priority -6; policy accept;"
  if mode=="direct" then lines[#lines+1]=string.format('  %soifname "%s" %sip daddr 224.0.0.0/4 meta l4proto udp accept',up,di.device,match) end
  lines[#lines+1]="  "..up.."counter drop";lines[#lines+1]="  "..out.."counter drop";lines[#lines+1]=" }";lines[#lines+1]="}"
  local f="firewall.ponwrt_iptv_routed_guard";set(f,"include");set(f..".type","nftables");set(f..".position","ruleset-append");set(f..".path","/etc/ponwrt-iptv.nft");set(f..".enabled","1")
  return table.concat(lines,"\n").."\n"
 end
 if mode=="direct" then
  local old=template(s,"igmpproxy")
  must(type(req.sources)=="table" and #req.sources>=1 and #req.sources<=8,"请填写 1–8 个运营商组播源 IPv4 CIDR")
  local sources,seen={},{}
  for k,v in pairs(req.sources) do must(type(k)=="number" and k>=1 and k<=#req.sources and k%1==0,"无效来源列表");must(cidr(v) and not seen[v],"无效或重复的来源 CIDR（必须为规范非 /0 单播网段）");seen[v]=true end
  for _,v in ipairs(req.sources) do sources[#sources+1]=v end
  if not old then set("igmpproxy.ponwrt_iptv_main","igmpproxy");set("igmpproxy.ponwrt_iptv_main.quickleave","0") end
  -- Omitting zone is intentional: upstream init's zone option otherwise
  -- installs broad unscoped automatic ACCEPT rules for multicast.
  for _,p in ipairs({{"up",u,"upstream"},{"down",d,"downstream"}}) do
   local k="igmpproxy.ponwrt_iptv_"..p[1];set(k,"phyint");set(k..".network",p[2]);set(k..".direction",p[3]);if p[1]=="up" then for _,v in ipairs(sources) do add(k..".altnet",v) end end
  end
  rule("ponwrt_iptv_igmp_up",{name="PonWrt IPTV IGMP upstream",src=uz,family="ipv4",proto="igmp",target="ACCEPT"},sources)
  rule("ponwrt_iptv_igmp_down",{name="PonWrt IPTV IGMP LAN",src=dz,family="ipv4",proto="igmp",target="ACCEPT"})
  rule("ponwrt_iptv_multicast",{name="PonWrt IPTV multicast",src=uz,dest=dz,family="ipv4",proto="udp",dest_ip="224.0.0.0/4",target="ACCEPT"},sources)
  state.sources=sources;changes={"仅启动 igmpproxy；使用已有 IPTV 上联 "..u.." 和 LAN","仅接受指定运营商源 CIDR 的 IPv4 组播 UDP/IGMP；不添加 WAN 整区放行"}
  if created then table.insert(changes,1,describe_creation()) end
  return result("igmpproxy",routed_guard("direct",sources))
 end
 local old=template(s,"udpxy"); local port=req.port
 must(created or #ups==1,"IPTV 上联有多个 IPv4 地址，请先明确地址配置")
 must(decimal(port,1024,65535),"HTTP 端口必须为 1024–65535")
 local bind=req.listen_addr;must(ip4(bind) and has(downs,bind),"必须绑定现有 LAN IPv4 地址")
 must(not(s.listeners and (has(s.listeners,port) or has(s.listeners,bind..":"..port))),"端口已被占用")
 local k="udpxy."..(old or "ponwrt_iptv_http");if not old then set(k,"udpxy") end
 set(k..".disabled","0");set(k..".bind",bind);set(k..".port",port);set(k..".source",created and updev or ups[1]);set(k..".status","1");set(k..".respawn","1")
 rule("ponwrt_iptv_http_lan",{name="PonWrt IPTV HTTP LAN",src=dz,family="ipv4",proto="tcp",dest_ip=bind,dest_port=port,target="ACCEPT"})
 rule("ponwrt_iptv_http_reject",{name="PonWrt IPTV HTTP outside LAN",src="*",family="ipv4",proto="tcp",dest_ip=bind,dest_port=port,target="REJECT"})
 -- A separate early input hook enforces LAN-only HTTP even if an
 -- existing firewall4 rule ACCEPTs traffic before our appended UCI rules.
 local f="firewall.ponwrt_iptv_http_guard";if not req.guided then set(f,"include");set(f..".type","nftables");set(f..".position","ruleset-append");set(f..".path","/etc/ponwrt-iptv.nft");set(f..".enabled","1") end
 local nft=string.format('table inet ponwrt_iptv\nflush table inet ponwrt_iptv\ntable inet ponwrt_iptv {\n chain http_input { type filter hook input priority -5; policy accept; ip daddr %s tcp dport %s iifname != { "%s", "lo" } counter drop; }\n}\n',bind,port,di.device)
 state.port=port;state.listen_addr=bind;changes={"仅启动 udpxy，使用 "..u.." 的 IPv4 组播上游","HTTP 仅绑定 LAN "..bind..":"..port.."；非 LAN 接口数据包在常规防火墙前拒绝"}
 if req.guided then
  rule("ponwrt_iptv_http_mc",{name="PonWrt IPTV multicast to relay",src=uz,family="ipv4",proto="udp",dest_ip="224.0.0.0/4",target="ACCEPT"})
  rule("ponwrt_iptv_http_igmp",{name="PonWrt IPTV IGMP to relay",src=uz,family="ipv4",proto="igmp",target="ACCEPT"})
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
