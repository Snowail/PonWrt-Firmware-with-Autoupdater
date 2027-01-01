#!/usr/bin/lua5.1
-- SPDX-License-Identifier: Apache-2.0
-- Derived from the bridge/network configuration of pbs05/openwrt-pon-userspace
-- cce9d756742487b378749c606b30e13ee9b0f093.  No executable from upstream is run.
local fs,n,json,uci=require("nixio.fs"),require("nixio"),require("luci.jsonc"),require("uci")
local txn,planner=require("luci.ponwrt_iptv_txn"),require("luci.ponwrt_iptv_plan")
local statecodec=require("luci.ponwrt_iptv_state")
local path="/etc/ponwrt-iptv-manager"
local previewdir="/tmp/ponwrt-iptv-preview"
local configs={"network","firewall","igmpproxy","udpxy","omcproxy"}
local paths={network="/etc/config/network",firewall="/etc/config/firewall",igmpproxy="/etc/config/igmpproxy",udpxy="/etc/config/udpxy",omcproxy="/etc/config/ponwrt_iptv_proxy",nft="/etc/ponwrt-iptv.nft"}
local allowed_services={igmpproxy=true,udpxy=true,omcproxy=true}
local A={}
local function must(v,e) if not v then error(e,0) end return v end
local function quote(s) return "'"..tostring(s):gsub("'","'\\''").."'" end
local function command(cmd,err)
 must(os.execute(cmd.." >/dev/null 2>&1")==0,err or "Operation failed")
end
local function test(cmd) return os.execute(cmd.." >/dev/null 2>&1")==0 end
local function capture(cmd,max)
 local p=must(io.popen(cmd.." 2>/dev/null; printf '\\n__PONWRT_STATUS__%s' $?","r"),"Cannot inspect system")
 local s=p:read((max or 1048576)+64); p:close()
 local out,rc=(s or ""):match("^(.*)\n__PONWRT_STATUS__(%d+)$")
 must(out and tonumber(rc)==0 and #out<=(max or 1048576),"Cannot inspect system")
 return out
end
local function rootdir(p,priv)
 local s=fs.lstat(p)
 must(s and s.type=="dir" and s.uid==0 and (not priv or s.modedec==700) and s.modestr:sub(5,5)=="-" and s.modestr:sub(8,8)=="-","Unsafe IPTV storage directory")
end
local function state_dir(create,name)
 local dir=name=="preview" and previewdir or path
 rootdir("/");rootdir("/etc")
 local s,code=fs.lstat(dir)
 if not s then
  must(code==2,"Cannot inspect IPTV storage")
  if not create then return false end
  must(fs.mkdir(dir,"700"),"Cannot create private IPTV storage")
 end
 rootdir(dir,true);return true
end
local function read_file(p,limit,optional)
 local s,code=fs.lstat(p)
 if optional and not s and code==2 then return {present=false} end
 must(s and s.type=="reg" and s.uid==0 and s.nlink==1 and s.modestr:sub(5,5)=="-" and s.modestr:sub(8,8)=="-" and s.size<=limit,"Unsafe or oversized IPTV file")
 local f=must(io.open(p,"rb"),"Cannot read IPTV file");local data=f:read(limit+1) or "";f:close()
 local after=fs.lstat(p)
 must(#data==s.size and after and after.type=="reg" and after.uid==0 and after.nlink==1 and after.ino==s.ino and after.dev==s.dev and after.size==s.size and after.mtime==s.mtime and after.ctime==s.ctime and after.modedec==s.modedec,"IPTV file changed while reading")
 return {present=true,data=data,mode=s.modedec}
end
function A.random()
 local f=must(io.open("/dev/urandom","rb"),"Cannot initialize transaction")
 local seed=f:read(32);f:close();must(seed and #seed==32,"Cannot initialize transaction")
 return (seed:gsub(".",function(c)return string.format("%02x",c:byte()) end))
end
local function write_raw(p,data,mode)
 local f=must(io.open(p,"wb"),"Cannot write private IPTV file")
 must(f:write(data) and f:close(),"Cannot write private IPTV file")
 must(fs.chmod(p,tostring(mode)),"Cannot protect IPTV file")
end
local function atomic(p,data,mode)
 local tmp=p..".ponwrt-"..A.random()
 local ok,err=pcall(function() write_raw(tmp,data,mode);must(fs.rename(tmp,p),"Cannot atomically save IPTV file") end)
 if not ok then fs.unlink(tmp);error(err,0) end
end
local function state_file(name)
 must(name=="managed" or name=="pending" or name=="preview","Invalid state name")
 return (name=="preview" and previewdir or path).."/"..name..".json"
end
function A.load(name)
 if not state_dir(false,name) then return nil end
 local s=read_file(state_file(name),24*1024*1024,true)
 if not s.present then return nil end
 must(s.mode==600,"Unsafe IPTV state permissions")
 local v=json.parse(s.data);return must(type(v)=="table" and v,"Invalid IPTV state")
end
function A.save(name,v)
 state_dir(true,name);local data=statecodec.encode(v,json,24*1024*1024)
 atomic(state_file(name),data.."\n",600)
end
function A.remove(name)
 if state_dir(false,name) then
  local _,code=fs.unlink(state_file(name))
  must(not code or code==2,"Cannot remove IPTV state")
  if name=="preview" then fs.rmdir(previewdir) end
 end
end
function A.managed_digest()
 if not state_dir(false) then return "absent" end
 local p=state_file("managed");local v=read_file(p,24*1024*1024,true)
 if not v.present then return "absent" end
 return must(capture("sha256sum "..quote(p),1024):match("^([a-f0-9]+) "),"Cannot fingerprint managed state")
end
function A.capture()
 rootdir("/etc");rootdir("/etc/config")
 local ret={}
 for k,p in pairs(paths) do ret[k]=read_file(p,1024*1024,k=="nft") end
 return ret
end
function A.clean_check()
 must(not fs.lstat("/var/run/ponwrt-wanvlan/active"),"Another network transaction is awaiting confirmation")
 for _,k in ipairs(configs) do must(capture("uci -q changes "..(k=="omcproxy" and "ponwrt_iptv_proxy" or k),65536):match("^%s*$"),"Unsaved UCI changes; save or revert them first") end
end
function A.write(k,v,expected)
 local p=must(paths[k],"Unknown config")
 -- Refuse symlinks, hardlinks, external ownership or writable config files.
 rootdir("/etc");rootdir("/etc/config")
 local live=read_file(p,1024*1024,k=="nft")
 if expected then must(live.present==expected.present and live.data==expected.data and live.mode==expected.mode,"Live configuration changed before write") end
 if v.present then must(type(v.data)=="string" and #v.data<=1024*1024 and (v.mode==600 or v.mode==640 or v.mode==644),"Invalid configuration file");atomic(p,v.data,v.mode)
 else must(k=="nft","Refusing to remove a user config");local _,code=fs.unlink(p);must(not code or code==2,"Cannot remove IPTV rules") end
end
local function staged(base,cb)
 local dir="/tmp/ponwrt-iptv-"..A.random();must(fs.mkdir(dir,"700"),"Cannot create IPTV staging directory")
 local ok,result=pcall(function()
  rootdir(dir,true)
  must(fs.mkdir(dir.."/delta","700") and fs.mkdir(dir.."/conf2","700"),"Cannot create UCI staging directory")
  -- libuci's default delta path remains active even with a private savedir.
  -- Unpredictable package aliases prevent global /tmp/.uci/network etc from
  -- ever entering the staged package; conf2 gets a private empty directory.
  local aliases={};local prefix="iptv_"..A.random()
  for _,k in ipairs(configs) do
   must(base[k] and base[k].present,"Missing config")
   aliases[k]=prefix.."_"..k
   write_raw(dir.."/"..aliases[k],base[k].data,600)
  end
  local cur=must(uci.cursor(dir,dir.."/delta"),"Cannot open private UCI cursor")
  must(cur:set_conf2dir(dir.."/conf2"),"Cannot isolate UCI override directory")
  return cb(cur,dir,aliases)
 end)
 -- Only our randomized, atomically created private workspace is removed.
 os.execute("rm -rf "..quote(dir).." >/dev/null 2>&1")
 if not ok then error(result,0) end;return result
end
function A.stage(base,ops)
 return staged(base,function(c,dir,aliases)
  local touched={}
  for _,o in ipairs(ops) do
   local pkg,section,opt=o.key:match("^([a-z]+)%.([A-Za-z0-9_]+)%.([A-Za-z0-9_]+)$")
   if not pkg then pkg,section=o.key:match("^([a-z]+)%.([A-Za-z0-9_]+)$") end
   must(pkg and paths[pkg] and pkg~="nft" and section,"Invalid staged UCI key")
   touched[pkg]=true
   pkg=must(aliases[pkg],"Invalid staging alias")
   if o.op=="set" then
    must(type(o.value)=="string" and #o.value<=4096 and not o.value:find("[%z\1-\31\127]"),"Invalid staged UCI value")
    if opt then must(c:set(pkg,section,opt,o.value),"Cannot stage UCI option")
    else must(c:set(pkg,section,o.value),"Cannot stage UCI section") end
   elseif o.op=="delete" then
    if opt then must(c:delete(pkg,section,opt),"Cannot stage deletion") else must(c:delete(pkg,section),"Cannot stage deletion") end
   elseif o.op=="add_list" or o.op=="del_list" then
    must(opt and type(o.value)=="string" and #o.value<=4096 and not o.value:find("[%z\1-\31\127]"),"Invalid list update")
    local old=c:get(pkg,section,opt); local list=type(old)=="table" and old or (old and {old} or {})
    local out,found={},false
    for _,v in ipairs(list) do if v==o.value then found=true else out[#out+1]=v end end
    if o.op=="add_list" then must(not found,"Duplicate managed list member");out[#out+1]=o.value
    else must(found,"Missing expected list member") end
    if #out==0 then must(c:delete(pkg,section,opt),"Cannot stage list deletion") else must(c:set(pkg,section,opt,out),"Cannot stage list") end
   else error("Invalid staged UCI operation",0) end
  end
  local out={}
  for k,v in pairs(base) do out[k]=v end
  for k in pairs(touched) do
   must(c:commit(aliases[k]),"Cannot commit staged configuration")
   out[k]=read_file(dir.."/"..aliases[k],1024*1024,false);out[k].mode=base[k].mode
  end
  return out
 end)
end
local function runtime_interfaces()
 local raw=must(json.parse(capture("ubus -t 3 call network.interface dump",1048576)),"Cannot inspect live interfaces")
 local OUT={}
 for _,i in ipairs(raw.interface or {}) do
  local ipv4,ipv6={},{}
  for _,v in ipairs(i["ipv4-address"] or {}) do if type(v.address)=="string" then ipv4[#ipv4+1]={address=v.address,mask=v.mask} end end
  for _,v in ipairs(i["ipv6-address"] or {}) do if type(v.address)=="string" then ipv6[#ipv6+1]={address=v.address,mask=v.mask} end end
  -- Netifd may omit link-local addresses from ubus. Kernel address
  -- presence matters for MLD, even without a delegated global address.
  local d=i.l3_device or i.device
  if i.up==true and type(d)=="string" and #d<=15 and d:match("^[A-Za-z0-9_.:-]+$") then
   local ok,raw=pcall(capture,"ip -6 -o addr show dev "..quote(d).." scope link",32768)
   if ok then for line in raw:gmatch("[^\n]+") do if not line:find("tentative",1,true) and not line:find("dadfailed",1,true) then local a,m=line:match("inet6%s+([%x:]+)/(%d+)");if a then ipv6[#ipv6+1]={address=a,mask=tonumber(m)} end end end end
  end
  OUT[#OUT+1]={name=i.interface,device=i.l3_device or i.device,up=i.up==true,ipv4=ipv4,ipv6=ipv6}
 end
 return OUT
end
function A.snapshot(base,services)
 local out=staged(base,function(c,_,aliases)
  local ret={}
  for _,k in ipairs(configs) do ret[k]=must(c:get_all(aliases[k]),"Cannot inspect staged UCI") end
  return ret
 end)
 out.interfaces=runtime_interfaces()
 local lans={};local board_lan,board_wan={},{}
 local rawboard=fs.readfile("/etc/board.json") or ""
 local board=#rawboard>0 and #rawboard<=65536 and json.parse(rawboard) or nil
 local function board_ports(role,t)
  local cfg=type(board)=="table" and type(board.network)=="table" and board.network[role]
  local names=type(cfg)=="table" and (cfg.ports or cfg.device)
  if type(names)=="string" then local a={};for v in names:gmatch("%S+") do a[#a+1]=v end;names=a end
  if type(names)=="table" and #names<=32 then for _,v in ipairs(names) do if type(v)=="string" then t[v]=true end end end
 end
 board_ports("lan",board_lan);board_ports("wan",board_wan)
 for _,s in pairs(out.network) do if s[".type"]=="device" and s.name=="br-lan" then
  local l=type(s.ports)=="table" and s.ports or {}
  for _,p in ipairs(l) do lans[p]=true end
 end end
 out.devices={}
 for dev in fs.dir("/sys/class/net") do
  if dev~="." and dev~=".." and dev:match("^[A-Za-z0-9_.:-]+$") and #dev<=15 then
   local p="/sys/class/net/"..dev
   local link=fs.readlink(p)
   local physical=type(link)=="string" and link:find("/devices/",1,true) and not link:find("/virtual/",1,true)
     and fs.stat(p,"type")=="dir" and (fs.readfile(p.."/type") or ""):match("^1%s*$")
     and not fs.stat(p.."/wireless") and not fs.stat(p.."/phy80211")
   local pl=physical and board_lan[dev] and not board_wan[dev] and not dev:match("^pon%d+$")
     and dev:match("^[A-Za-z][A-Za-z0-9_-]*$") and not fs.stat(p.."/bridge")
   local pp=physical and dev:match("^pon%d+$") and fs.stat(p.."/xpon","type")=="dir"
   out.devices[#out.devices+1]={name=dev,kind=pp and "pon" or (pl and "lan" or "device"),lan=pl and lans[dev]==true or false,
    physical_lan=not not pl,physical_pon=not not pp,member=fs.stat("/sys/class/net/br-lan/brif/"..dev)~=nil,
    iptv_member=fs.stat("/sys/class/net/br-iptv/brif/"..dev)~=nil,carrier=(fs.readfile(p.."/carrier") or ""):match("^1%s*$")~=nil}
  end
 end
 table.sort(out.devices,function(a,b)return a.name<b.name end)
 -- Mirror ownership is recorded in RAM and may coexist with a physical
 -- br-lan port. Read exact private state while the mirror lock protects apply.
 out.mirror_ports={}
 for _,state in ipairs{"/tmp/ponwrt-mirror/state","/tmp/ponwrt-mirror-state"} do
  local f=read_file(state,1024,true)
  if f.present then
   local r=json.parse(f.data)
   must(type(r)=="table" and type(r.source)=="string" and type(r.dest)=="string" and r.source:match("^[A-Za-z0-9_.:-]+$") and r.dest:match("^[A-Za-z0-9_.:-]+$"),"端口镜像状态不可读")
   out.mirror_ports[#out.mirror_ports+1]=r.source;out.mirror_ports[#out.mirror_ports+1]=r.dest
  end
 end
 -- A routed IPTV VLAN uses a dedicated IPv4 table. Never claim an
 -- existing administrator table or alias; unknown route state fails closed.
 local routes=capture("ip -4 route show table all",262144)
 local rules=capture("ip -4 rule show",65536)
 local names=(fs.readfile("/etc/iproute2/rt_tables") or "")
 local aliasdir="/etc/iproute2/rt_tables.d"
 if fs.stat(aliasdir,"type")=="dir" then for f in fs.dir(aliasdir) do
  if f:match("^[A-Za-z0-9_.-]+%.conf$") then
   local info=fs.stat(aliasdir.."/"..f);must(info and info.size<=65536,"Cannot validate route table aliases")
   names=names.."\n"..(fs.readfile(aliasdir.."/"..f) or "")
  end
 end end
 out.table_busy=false;out.table_devices={};out.table988_busy=false;out.table988_devices={};out.native_rules={};out.native_rule_busy=false
 for line in routes:gmatch("[^\n]+") do
  if line:match("%f[%w]table%s+987%f[%W]") then
   out.table_busy=true
   out.table_devices[#out.table_devices+1]=line:match("%f[%w]dev%s+(%S+)") or "unknown"
  elseif line:match("%f[%w]table%s+988%f[%W]") then
   out.table988_busy=true;out.table988_devices[#out.table988_devices+1]=line:match("%f[%w]dev%s+(%S+)") or "unknown"
  end
 end
 out.table_rules=rules:match("%f[%w]lookup%s+987%f[%W]")~=nil
 out.table_alias=names:match("\n%s*987%s")~=nil or names:match("^%s*987%s")~=nil
 out.table_busy=out.table_busy or out.table_rules or out.table_alias
 out.table988_alias=names:match("\n%s*988%s")~=nil or names:match("^%s*988%s")~=nil
 out.table988_busy=out.table988_busy or out.table988_alias or rules:match("%f[%w]lookup%s+988%f[%W]")~=nil
 for line in rules:gmatch("[^\n]+") do
  local p=tonumber(line:match('^(%d+):'))
  if p and p>=900 and p<=915 then
   out.native_rule_busy=true
   local v=line:match('from all to (.+)')
   if out.native_rules[tostring(p)] then v='collision' end
   out.native_rules[tostring(p)]=v or 'unknown'
  end
 end
 out.dae_active=test('pidof dae') or test('/etc/init.d/dae enabled') or test("[ \"$(uci -q get dae.config.enabled)\" = 1 ]")
 local fw=capture('nft list ruleset',524288)
 out.flow_offload=fw:match('flowtable%s')~=nil
 for _,x in pairs(out.firewall) do if x['.type']=='defaults' and (x.flow_offloading=='1' or x.flow_offloading_hw=='1') then out.flow_offload=true end end
 out.services=services
 out.omcproxy_available=fs.stat("/usr/sbin/omcproxy","type")=="reg" and not test("/etc/init.d/omcproxy enabled")
 -- BusyBox netstat reports numeric local endpoint, never process arguments.
 -- Any wildcard/IPv6 listener conservatively reserves its TCP port.
 out.listeners={}
 for line in capture("netstat -lnt",131072):gmatch("[^\n]+") do
  local endpoint=line:match("^tcp%d*%s+%d+%s+%d+%s+(%S+)")
  if endpoint then
   local addr,port=endpoint:match("^(.*):(%d+)$")
   if addr and port then
    if addr=="0.0.0.0" or addr=="::" or addr=="*" or addr:find(":",1,true) then out.listeners[#out.listeners+1]=port
    else out.listeners[#out.listeners+1]=addr..":"..port end
   end
  end
 end
 return out
end
-- Both HTTP and IGMP start only once the explicitly provisioned tagged
-- netifd interface is actually up. No DHCP lease/address is guessed.
local function wait_native(request,wait)
 local x=request.native
 local expected={pwiptvb={device=x.proto=='pppoe' and 'pppoe-pwiptvb' or x.pon..'.'..x.vid,table='987',proto=x.proto,ipaddr=x.ipaddr,prefix=x.prefix}}
 if x.multicast then expected.pwiptvm={device=x.pon..'.'..x.multicast.vid,table='988',proto=x.multicast.proto,ipaddr=x.multicast.ipaddr,prefix=x.multicast.prefix} end
 for attempt=1,(wait and 20 or 1) do
  local interfaces=runtime_interfaces();local ready=true
  for name,v in pairs(expected) do
   local found;for _,i in ipairs(interfaces) do if i.name==name and i.up and i.device==v.device and #i.ipv4==1 and (not request.ipv6 or #i.ipv6>0) then found=i;break end end
   if not found then ready=false
   else
    local a=found.ipv4[1]
    if v.proto=='static' then must(a.address==v.ipaddr and tostring(a.mask)==v.prefix,'IPTV 静态地址未匹配') end
    if tonumber(a.mask) and tonumber(a.mask)<=30 then planner.assert_nonoverlap({interfaces=interfaces},a.address,tostring(a.mask),name)
    else
     must(v.proto=='pppoe' and tonumber(a.mask)==32,'IPTV IPv4 前缀无效')
     for _,i in ipairs(interfaces) do if i.name~=name then for _,ip in ipairs(i.ipv4 or {}) do must(ip.address~=a.address,'IPTV IPv4 地址冲突') end end end
    end
   end
  end
  if ready then
   local main=capture('ip -4 route show table main',262144)
   local all=capture('ip -4 route show table all',262144)
   for _,v in pairs(expected) do
    for line in main:gmatch('[^\n]+') do must(line:match('%f[%w]dev%s+(%S+)')~=v.device,'IPTV 专线进入主路由表') end
    local any,default=false,false
    for line in all:gmatch('[^\n]+') do if line:match('%f[%w]table%s+'..v.table..'%f[%W]') then
      must(line:match('%f[%w]dev%s+(%S+)')==v.device,'IPTV 路由表包含其他设备')
      any=true;if line:match('^default%s') then default=true end
    end end
    must(any and (v.table=='987' and default or v.table=='988' and not default),'IPTV 独立路由表未建立')
   end
   local rules=capture('ip -4 rule show',65536)
   for i,dst in ipairs(x.destinations) do
    local p=900+(i-1)*2
    local ip=dst:match('^([^/]+)')
    local qualified=false
    for line in rules:gmatch('[^\n]+') do
     local pref=tonumber(line:match('^(%d+):'));local tail=line:match('from all to (.+)')
     -- iproute2 may omit /32 on display.
     if pref==p and (tail==dst..' lookup 987' or tail==ip..' lookup 987' and dst:match('/32$')) then qualified=true end
    end
    must(qualified,'IPTV 目标路由规则未建立')
    qualified=false
    for line in rules:gmatch('[^\n]+') do
     local pref=tonumber(line:match('^(%d+):'));local tail=line:match('from all to (.+)')
     if pref==p+1 and (tail==dst..' unreachable' or tail==ip..' unreachable' and dst:match('/32$')) then qualified=true end
    end
    must(qualified,'IPTV 线路失效保护规则未建立')
    local route=capture('ip -4 route get '..quote(ip),4096)
    must(route:match('%f[%w]dev%s+(%S+)')==expected.pwiptvb.device,'IPTV 目标路由未使用业务接口')
   end
   -- fw4 must be rendered after netifd has created the real VLAN/PPP
   -- device, not just before reload when the L3 device does not exist.
   if wait then command('fw4 check && /etc/init.d/firewall reload','IPTV 防火墙未能更新') end
   for name,v in pairs(expected) do
    local zone=name=='pwiptvb' and 'pw_iptv_biz' or 'pw_iptv_mc'
    for _,chain in ipairs{'input','forward'} do
     local actual=capture('nft -j list chain inet fw4 '..chain,131072)
     local data=must(json.parse(actual),'IPTV 防火墙未建立');local seen=false
     for _,item in ipairs(data.nftables or {}) do
      local match,target
      for _,expr in ipairs(item.rule and item.rule.expr or {}) do
       local x=expr.match
       if x and x.left and x.left.meta and x.left.meta.key=='iifname' and (x.op=='==' or x.op=='in') then
        if x.right==v.device then match=true
        elseif type(x.right)=='table' then for _,d in ipairs(x.right.set or {}) do if d==v.device then match=true end end end
       end
       if type(expr.jump)=='table' then target=expr.jump.target end
      end
      if match and target then
       must(target==chain..'_'..zone,'IPTV 接口进入了其他防火墙区域');seen=true
      end
     end
     must(seen,'IPTV 防火墙接口未建立')
    end
   end
   must(test('nft list table inet ponwrt_iptv'),'IPTV 访问过滤未建立')
   return
  end
  if wait then n.nanosleep(1,0) end
 end
 error('IPTV 业务接口未完成地址配置，请核对运营商接入参数',0)
end
local function ipv6_routes_safe(devname)
 local routes=capture("ip -6 route show table all",262144)
 for line in routes:gmatch("[^\n]+") do
  if line:match("^default%s") and line:match("%f[%w]dev%s+(%S+)")==devname then error("IPTV IPv6 接口出现默认路由，已回滚",0) end
 end
end
local function bridge_relay_safe(request)
 local interfaces=runtime_interfaces()
 local count=0
 for _,r in ipairs(interfaces) do
  if r.name=="ponwrt_iptv" and r.up and r.device=="br-iptv" then
   for _,a in ipairs(r.ipv4) do if a.address==request.ipaddr and tostring(a.mask)==request.prefix then count=count+1 end end
   if #r.ipv4~=1 or count~=1 then return false end
   if request.ipv6 then
    local ll=false;for _,a in ipairs(r.ipv6 or {}) do if a.address:lower():match("^fe80:") then ll=true end end
    if not ll then return false end
   end
  end
 end
 if count~=1 then return false end
 planner.assert_nonoverlap({interfaces=interfaces},request.ipaddr,request.prefix,"ponwrt_iptv")
 local main=capture("ip -4 route show table main",262144)
 for line in main:gmatch("[^\n]+") do must(line:match("%f[%w]dev%s+(%S+)")~="br-iptv","IPTV 网桥路由进入主路由表") end
 local routes=capture("ip -4 route show table 987",262144);local own=false
 for line in routes:gmatch("[^\n]+") do
  must(not line:match("^default%s") and line:match("%f[%w]dev%s+(%S+)")=="br-iptv","IPTV 独立路由表含默认路由或未知设备")
  own=true
 end
 must(own,"IPTV 网桥独立路由表不存在")
 ipv6_routes_safe("br-iptv")
 return true
end
function A.wait_upstream(request,wait)
 if request and request.mode=="bridge" then
  local ports={"ct-iptv-svc"};local selected=request.ports or {request.port}
  if request.access=="trunk" then ports[#ports+1]="ct-iptv-lan" else for _,p in ipairs(selected) do ports[#ports+1]=p end end
  local mc=request.multicast_vlan or "";local igmp=request.igmp_vlan or ""
  if mc~="" then ports[#ports+1]="ct-iptv-mc" end
  if request.access~="trunk" and igmp~="" and igmp~=mc and igmp~=request.service_vlan then ports[#ports+1]="ct-iptv-igmp" end
  for i=1,(wait and 15 or 1) do
   local base="/sys/class/net/br-iptv"
   local ready=fs.stat(base.."/bridge","type")=="dir"
   for _,p in ipairs(ports) do ready=ready and fs.stat(base.."/brif/"..p)~=nil end
   if ready then
    for _,p in ipairs(selected) do must((fs.stat("/sys/class/net/br-lan/brif/"..p)~=nil)==(request.access=="trunk"),"机顶盒端口归属不匹配") end
    if mc~="" then must((fs.readfile(base.."/brif/ct-iptv-mc/learning") or ""):match("^0%s*$"),"独立组播端口 MAC 学习未关闭") end
    local snoop=request.snooping;if snoop==nil then snoop=request.access=="trunk" and mc~="" end
    must((fs.readfile(base.."/bridge/multicast_snooping") or ""):match(snoop and "^1%s*$" or "^0%s*$"),"组播侦听设置未生效")
    must((fs.readfile(base.."/bridge/multicast_querier") or ""):match(request.querier and "^1%s*$" or "^0%s*$"),"组播查询器设置未生效")
    must(test("nft list table bridge ponwrt_iptv"),"机顶盒转发规则未建立")
    if request.relay then
     ready=bridge_relay_safe(request.relay)
     if ready then must(test("nft list table inet ponwrt_iptv"),"HTTP 转播防火墙未建立");if request.relay.ipv6 then ipv6_routes_safe("br-iptv") end;return end
    else return end
   end
   if i<(wait and 15 or 1) then n.nanosleep(1,0) end
  end
  error("IPTV 网桥尚未建立",0)
 end
 if request and request.native then return wait_native(request,wait) end
 if not (request and request.create) then
  if request and request.ipv6 then
   for _,i in ipairs(runtime_interfaces()) do if i.name==request.upstream and i.up and #i.ipv6>0 then ipv6_routes_safe(i.device);return end end
   error("IPTV 上联 IPv6 地址未建立",0)
  end
  return
 end
 local x=request.create;local device=x.pon.."."..x.vid
 local attempts=wait and 15 or 1
 for attempt=1,attempts do
  local interfaces=runtime_interfaces()
  for _,i in ipairs(interfaces) do
   if i.name=="ponwrt_iptv_uplink" and i.up and i.device==device and #i.ipv4==1 and (not request.ipv6 or #i.ipv6>0) then
    local ip=i.ipv4[1]
    if x.proto=="static" then must(ip.address==x.ipaddr and tostring(ip.mask)==x.prefix,"IPTV 静态地址未匹配") end
    planner.assert_nonoverlap({interfaces=interfaces},ip.address,tostring(ip.mask),"ponwrt_iptv_uplink")
    local routes=capture("ip -4 route show table main",262144)
    for line in routes:gmatch("[^\n]+") do
     must(line:match("%f[%w]dev%s+(%S+)")~=device,"IPTV 上游路由进入主路由表；撤销变更")
    end
    local all=capture("ip -4 route show table all",262144)
    local owned=false
    for line in all:gmatch("[^\n]+") do
     if line:match("%f[%w]table%s+987%f[%W]") then
      must(not line:match("^default%s") and line:match("%f[%w]dev%s+(%S+)")==device,"IPTV 独立路由表包含默认路由或未知设备；撤销变更")
      owned=true
     end
    end
    must(owned,"IPTV 独立 IPv4 路由表未建立；撤销变更")
    if request.ipv6 then ipv6_routes_safe(device) end
    return
   end
  end
  if attempt<attempts then n.nanosleep(1,0) end
 end
 error("IPTV 新上游未取得符合条件的 IPv4 地址；已中止并回滚，请核对运营商 VLAN/认证方式",0)
end
function A.services()
 local out={}
 for s in pairs(allowed_services) do
  local daemon=s=="udpxy" and "rtp2httpd" or s
  local init=s=="omcproxy" and "ponwrt-omcproxy" or daemon
  out[s]={enabled=test("/etc/init.d/"..init.." enabled") or s=="omcproxy" and test("/etc/init.d/omcproxy enabled"),running=test("pidof "..daemon) and (s~="udpxy" or test("/usr/libexec/ponwrt-rtp2httpd-config check"))}
 end
 out.rtp2httpd={enabled=out.udpxy.enabled,running=out.udpxy.running,reconfigure=test("[ \"$(uci -q get udpxy.@udpxy[0].graphite_reconfigure)\" = 1 ]")} -- public canonical status
 return out
end
function A.service_set(s,v,boot)
 must(allowed_services[s] and type(v.enabled)=="boolean" and type(v.running)=="boolean","Invalid service state")
 s=s=="udpxy" and "rtp2httpd" or s
 local init=s=="omcproxy" and "ponwrt-omcproxy" or s
 command("/etc/init.d/"..init..(v.enabled and " enable" or " disable"),"Cannot change IPTV service startup")
 if not boot then
  if v.running then
   command("/etc/init.d/"..init.." start","Cannot start IPTV service")
   for _=1,30 do if test("pidof "..s) and (s~="rtp2httpd" or test("/usr/libexec/ponwrt-rtp2httpd-config check")) then return end;n.nanosleep(0,100000000) end
   error("IPTV service did not start",0)
  else command("/etc/init.d/"..init.." stop","Cannot stop IPTV service") end
 end
end
local function families(conf)
 local out={}
 if not conf.present then return out end
 for line in conf.data:gmatch("[^\n]+") do
  local f=line:match("^table ([a-z]+) ponwrt_iptv$")
  if f then must((f=="bridge" or f=="inet") and not out[f],"Unrecognized managed nft family");out[f]=true end
 end
 must(next(out),"Unrecognized managed nft family")
 return out
end
local function table_exists(f)
 must(f=="bridge" or f=="inet","Invalid nft family")
 return test("nft list table "..f.." ponwrt_iptv")
end
function A.table_exists() return table_exists("bridge") or table_exists("inet") end
function A.tables_match(conf)
 local f=families(conf)
 return (not table_exists("bridge") or f.bridge) and (not table_exists("inet") or f.inet)
end
function A.validate_nft(data)
 local dir="/tmp/ponwrt-iptv-"..A.random();must(fs.mkdir(dir,"700"),"Cannot create nft staging")
 local ok,why=pcall(function()rootdir(dir,true);write_raw(dir.."/rules",data,600);command("nft -c -f "..quote(dir.."/rules"),"Generated bridge rules failed validation")end)
 fs.unlink(dir.."/rules");fs.rmdir(dir);if not ok then error(why,0) end
end
function A.reload(oldconf,newconf,boot,keys)
 local oldfamily,newfamily=families(oldconf),families(newconf)
 if boot then return end
 local net,fw=false,false
 for _,k in ipairs(keys or {}) do if k=="network" then net=true elseif k=="firewall" or k=="nft" then fw=true end end
 if fw then command("fw4 check","Firewall configuration check failed") end
 if next(newfamily) and fw then command("/etc/init.d/firewall reload","Firewall reload failed") end
 if net then command("ubus -t 8 call network reload","Network reload failed") end
 for f in pairs(oldfamily) do if not newfamily[f] and table_exists(f) then command("nft delete table "..f.." ponwrt_iptv","Cannot remove managed IPTV filter") end end
 if fw and not next(newfamily) then command("/etc/init.d/firewall reload","Firewall reload failed") end
end
function A.timer(token,seconds)
 must(type(token)=="string" and #token==64 and token:match("^[a-f0-9]+$"),"Invalid timer")
 local reader,writer=n.pipe();must(reader and writer,"Cannot create rollback handshake")
 local pid=must(n.fork(),"Cannot schedule rollback")
 if pid==0 then
  reader:close();n.setsid()
  local i=n.open("/dev/null","r");local o=n.open("/dev/null","w")
  if not i or not o or not n.dup(i,n.stdin) or not n.dup(o,n.stdout) or not n.dup(o,n.stderr) then writer:close();os.exit(1) end
  i:close();o:close()
  if writer:write("R")~=1 then os.exit(1) end
  writer:close()
  n.nanosleep(seconds+1,0)
  n.exec("/usr/libexec/ponwrt-iptv-private","timeout",token);os.exit(1)
 end
 writer:close();local ready=reader:read(1);reader:close()
 must(ready=="R","Rollback timer could not start")
end
A.now=os.time
local action=arg[1]
if action=="list" then
 print('{"status":{},"preview":{"request":"str"},"apply":{"token":"str"},"confirm":{"token":"str"},"rollback":{"token":"str"}}');os.exit(0)
end
local shared,mirror
local ok,result=pcall(function()
 if action~='status' then
  shared=must(n.open('/var/lock/ponwrt-multiwan.lock','w','600'),'网络配置正在更新')
  must(shared:lock((action=='timeout' or action=='boot') and 'lock' or 'tlock',0),'网络配置正在更新，请重试')
  local dir="/tmp/ponwrt-mirror";fs.mkdir(dir,"700");rootdir(dir,true)
  local lock=dir.."/lock"
  local function lock_safe()
   local st=fs.lstat(lock);return st and st.type=="reg" and st.uid==0 and st.nlink==1 and st.modedec==600
  end
  must(not fs.lstat(lock) or lock_safe(),"端口镜像锁不可读")
  mirror=must(n.open(lock,"a","600"),"端口镜像配置正在更新")
  must(lock_safe() and mirror:lock((action=='timeout' or action=='boot') and 'lock' or 'tlock',0),"端口镜像配置正在更新，请重试")
 end
 local m=txn.new(A,planner)
 if action=="boot" then return m.boot() elseif action=="timeout" then return m.timeout(arg[2]) end
 must(action=="status" or action=="preview" or action=="apply" or action=="confirm" or action=="rollback","Unknown method")
 local raw=io.read(16385)
 local params
 if action=="status" and (not raw or raw=="") then params={}
 else must(raw and #raw<=16384,"Invalid request size");params=json.parse(raw);must(type(params)=="table","Invalid JSON request") end
 local sid=params.ubus_rpc_session;if sid~=nil then must(type(sid)=="string" and #sid==32 and sid:match("^[a-f0-9]+$"),"Invalid JSON request");params.ubus_rpc_session=nil end
 for k in pairs(params) do must(action~="status" and k==(action=="preview" and "request" or "token"),"Unexpected request field") end
 if action=="status" then return m.status() end
 if action=="preview" then
  must(type(params.request)=="string" and #params.request<=8192,"Invalid preview request")
  local req=json.parse(params.request);must(type(req)=="table","Invalid preview request")
  return m.preview(req)
 end
 return m[action](params.token)
end)
if mirror then mirror:close() end
if shared then shared:close() end
if not ok then
 -- Never echo UCI documents, secrets or command output.
 result={ok=false,errors={tostring(result):sub(1,300)},message=tostring(result):sub(1,300)}
end
local encoded,body=pcall(statecodec.encode,result,json,24*1024*1024)
print(encoded and body or '{"ok":false,"errors":["Cannot encode IPTV response"],"message":"Cannot encode IPTV response"}')
