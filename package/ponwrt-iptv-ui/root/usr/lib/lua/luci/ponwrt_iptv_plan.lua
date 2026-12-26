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
 local allowed={mode=true,port=true,uplink=true,service_vlan=true,multicast_vlan=true,igmp_vlan=true,upstream=true,downstream=true,sources=true,listen_addr=true}
 for k in pairs(req) do must(allowed[k],"未知 IPTV 设置字段") end
 local mode=req.mode
 must(mode=="off" or mode=="bridge" or mode=="direct" or mode=="http","无效模式")
 local state={mode=mode};local ops,changes={},{}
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
  must(dev(port) and port:match("^lan%d+$"),"只能选择物理 LAN 端口")
  local pd=device(s,port);must(pd.lan==true or pd.lan==1 or pd.lan=="1","端口不属于 LAN")
  must(dev(up) and up:match("^pon%d+$") and up~=port,"请选择现有物理 PON 上联设备")
  device(s,up)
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
     if v~=port and v:match("^lan%d+$") then
      local other=device(s,v);if other.lan==true or other.lan==1 or other.lan=="1" then keep=true end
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
 must(d=="lan" and u~="lan" and u~="wan" and u~="wan6" and u~=d,"需选择已配置的独立 IPTV 上联和 LAN 下联（非互联网 WAN）")
 local ui,ups=iface(s,u);local di,downs=iface(s,d);must(ui.device~=di.device,"上联与下联设备冲突")
 local uz,dz=zone(s,u),zone(s,d);must(uz~=dz and uz~="wan","必须使用独立 IPTV 防火墙区域，不使用 WAN 区域")
 state.upstream=u;state.downstream=d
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
  return result("igmpproxy")
 end
 local old=template(s,"udpxy"); local port=req.port
 must(#ups==1,"IPTV 上联有多个 IPv4 地址，请先明确地址配置")
 must(decimal(port,1024,65535),"HTTP 端口必须为 1024–65535")
 local bind=req.listen_addr;must(ip4(bind) and has(downs,bind),"必须绑定现有 LAN IPv4 地址")
 must(not(s.listeners and (has(s.listeners,port) or has(s.listeners,bind..":"..port))),"端口已被占用")
 local k="udpxy."..(old or "ponwrt_iptv_http");if not old then set(k,"udpxy") end
 set(k..".disabled","0");set(k..".bind",bind);set(k..".port",port);set(k..".source",ups[1]);set(k..".status","1");set(k..".respawn","1")
 rule("ponwrt_iptv_http_lan",{name="PonWrt IPTV HTTP LAN",src=dz,family="ipv4",proto="tcp",dest_ip=bind,dest_port=port,target="ACCEPT"})
 rule("ponwrt_iptv_http_reject",{name="PonWrt IPTV HTTP outside LAN",src="*",family="ipv4",proto="tcp",dest_ip=bind,dest_port=port,target="REJECT"})
 -- A separate early input hook enforces LAN-only HTTP even if an
 -- existing firewall4 rule ACCEPTs traffic before our appended UCI rules.
 local f="firewall.ponwrt_iptv_http_guard";set(f,"include");set(f..".type","nftables");set(f..".position","ruleset-append");set(f..".path","/etc/ponwrt-iptv.nft");set(f..".enabled","1")
 local nft=string.format('table inet ponwrt_iptv\nflush table inet ponwrt_iptv\ntable inet ponwrt_iptv {\n chain http_input { type filter hook input priority -5; policy accept; ip daddr %s tcp dport %s iifname != { "%s", "lo" } counter drop; }\n}\n',bind,port,di.device)
 state.port=port;state.listen_addr=bind;changes={"仅启动 udpxy，使用 "..u.." 的 IPv4 组播源地址","HTTP 仅绑定 LAN "..bind..":"..port.."；非 LAN 接口数据包在常规防火墙前拒绝"}
 return result("udpxy",nft)
end
function M.plan(req,s)
 local ok,r=pcall(build,req,s);if ok then return r end
 return {ok=false,errors={type(r)=="string" and r or "无效设置"},ops={},changes={}}
end
return M
