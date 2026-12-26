#!/usr/bin/lua5.1
-- SPDX-License-Identifier: MIT
-- Runtime trial only: no permanent UCI or global offload changes. Private
-- dnsmasq drop-in is allowed only in an already active, private conf-dir.
local fs,n,json,G=require("nixio.fs"),require("nixio"),require("luci.jsonc"),require("luci.ponwrt_gameblock")
local state="/var/run/ponwrt-gameblock.json"
local dropin="/tmp/dnsmasq.d/ponwrt-gameblock.conf"
local function must(v,msg) if not v then error(msg,0) end return v end
local function run(cmd) return os.execute(cmd.." >/dev/null 2>&1")==0 end
local function output(cmd,max)
 local f=must(io.popen(cmd.." 2>/dev/null","r"),"Cannot inspect system")
 local s=f:read((max or 262144)+1);f:close()
 return must(s and #s<=(max or 262144) and s,"Cannot inspect system")
end
local function exists(p) return fs.lstat(p)~=nil end
local function safe_file(p)
 local s=fs.lstat(p)
 return s and s.type=="reg" and s.uid==0 and s.nlink==1 and s.modedec==600 and s.size<=32768
end
local function read_state()
 if not exists(state) then return nil end
 must(safe_file(state),"Unsafe game policy state")
 local f=must(io.open(state,"r"),"Cannot inspect policy");local s=f:read(32769);f:close()
 local r=must(json.parse(s),"Invalid policy state");return G.compile(r)
end
local function write(p,data)
 local f=must(io.open(p,"wb"),"Cannot write private policy")
 must(f:write(data) and f:close() and fs.chmod(p,"600"),"Cannot save private policy")
end
local function safety(domain,strategy)
 local lan=json.parse(output("ubus call network.interface.lan status"))
 must(lan and lan.up==true and lan.l3_device=="br-lan","仅支持实际直接连接到 br-lan 的 LAN 设备")
 local fw=output("nft list ruleset",1048576)
 must(fw:find("table inet fw4",1,true),"需要 firewall4")
 if strategy~="dns" then
 must(not fw:match("flowtable%s+[%w_]+") and not fw:match("flow%s+add%s+@"),"PPE/软件流量卸载可能绕过屏蔽；本页面不关闭全局卸载")
 local defaults=output("uci -q show firewall")
 must(not defaults:match("flow_offloading[^=]*='1'"),"全局流量卸载已启用；拒绝启动屏蔽")
 end
 must(not run("pidof dae") and not fw:find("tproxy",1,true),"DAE/透明代理可能绕过规则；拒绝宣称屏蔽有效")
 if domain then
  if strategy~="dns" then must(output("dnsmasq --version"):match("%s+nftset%s"),"dnsmasq 缺少 nftset 支持") end
  must(run("pidof dnsmasq"),"dnsmasq 未运行")
  -- Never change global dnsmasq UCI or assume a conf-dir is loaded.
  local s=fs.lstat("/tmp/dnsmasq.d")
  must(s and s.type=="dir" and s.uid==0 and s.modestr:sub(5,5)~="w" and s.modestr:sub(8,8)~="w","缺少安全的既有 dnsmasq conf-dir")
  local conf=output("grep -h '^conf-dir=' /var/etc/dnsmasq.conf.*")
  local _,count=conf:gsub("conf%-dir=/tmp/dnsmasq%.d[,\n]","")
  must(count==1,"当前 dnsmasq 未明确使用 /tmp/dnsmasq.d 或存在多个实例")
  if strategy=="dns" then
   -- Scope to locally serviced clients only. Refuse DNS exposed beyond LAN.
   local conf=output("cat /var/etc/dnsmasq.conf.*",262144)
   conf="\n"..conf.."\n"
   must(conf:find("\nlocal-service\n",1,true) or conf:find("\nlocal-service=net\n",1,true) or conf:find("\ninterface=br-lan\n",1,true),"DNS-only 仅允许已启用 local-service 或明确监听 br-lan 的本地 dnsmasq")
  end
 end
 return true
end
local function devices()
 local found={}
 local text=output("ip neigh show dev br-lan",65536)
 for line in text:gmatch("[^\n]+") do
  local addr,mac=line:match("^(%S+).-%f[%w]lladdr%s+(%S+)")
  mac=G.mac(mac)
  if mac and addr then found[mac]=addr end
 end
 return found
end
local function direct_targets(p)
 if p.strategy=="dns" then return end
 local found=devices()
 for _,m in ipairs(p.macs) do must(found[m],"MAC 未出现在当前 br-lan 邻居表；请先让该设备产生流量并核对 MAC") end
end
local function dns_data(p)
 if p.mode=="all" then return nil end
 local lines={}
 for _,d in ipairs(p.domains) do
  if p.strategy=="dns" then
   lines[#lines+1]="local=/"..d.."/"
   lines[#lines+1]="address=/"..d.."/#"
  else lines[#lines+1]="nftset=/"..d.."/4#inet#ponwrt_gameblock#gb4,6#inet#ponwrt_gameblock#gb6" end
 end
 return table.concat(lines,"\n").."\n"
end
local function owned_dropin(p)
 if not safe_file(dropin) then return false end
 local f=must(io.open(dropin,"rb"),"Cannot read DNS drop-in")
 local data=f:read(32769);f:close()
 return data==dns_data(p)
end
local function remove(p)
 must(p.strategy=="dns","Only DNS-only activation is supported")
 if exists(dropin) then
  must(owned_dropin(p),"DNS drop-in was modified externally; refusing to overwrite")
  must(fs.unlink(dropin),"Cannot remove own drop-in")
 end
 -- Also restart if a previous rollback removed the file but restart failed.
 must(run("/etc/init.d/dnsmasq restart") and run("pidof dnsmasq"),"DNS restart failed; retry rollback")
 if exists(state) then must(safe_file(state),"Unsafe game state");must(fs.unlink(state),"Cannot remove game state") end
end
local function apply(p)
 must(p.strategy=="dns","严格 MAC 规则仅预览；尚未真机验证 PPE 流量排除")
 must(not exists(state) and not exists(dropin),"已有试行规则；先撤销，不覆盖任何未知规则")
 safety(true,"dns")
 local dns=must(dns_data(p),"Missing DNS configuration")
 -- Journal the owned policy before touching anything. This allows explicit
 -- rollback after power loss/failed RPC (the policy and journal are volatile).
 write(state,json.stringify(p))
 local ok,err=pcall(function()
  must(not exists(dropin),"DNS drop-in conflict")
  write(dropin,dns)
  must(run("dnsmasq --test --conf-file="..dropin),"dnsmasq 规则校验失败")
  must(run("/etc/init.d/dnsmasq restart"),"DNS service restart failed")
  must(run("pidof dnsmasq") and owned_dropin(p),"DNS service or isolated drop-in unavailable after restart")
 end)
 if not ok then
  local restored,why=pcall(remove,p)
  error(tostring(err)..(not restored and "; rollback incomplete: "..tostring(why) or ""),0)
 end
end
local action=arg[1]
if action=="list" then print('{"status":{},"preview":{"request":"str"},"apply":{"request":"str"},"rollback":{}}');os.exit(0) end
local ok,result=pcall(function()
 if action=="status" then
  local p=read_state();local compat,reason=pcall(safety,true,"dns")
  return {ok=true,active=p~=nil and owned_dropin(p),compatible=compat,reason=not compat and tostring(reason) or nil,policy=p,devices=devices(),counters=""}
 elseif action=="rollback" then
  local p=must(read_state(),"No owned policy; refusing to delete unknown rules")
  remove(p);return {ok=true}
 end
 must(action=="preview" or action=="apply","Unknown method")
 local raw=io.read(16385);must(raw and #raw<=16384,"Request too large")
 local params=must(json.parse(raw),"Invalid request");local request=must(type(params.request)=="string" and json.parse(params.request),"Invalid policy")
 local p=G.compile(request)
 if p.strategy=="dae" then
  must(action=="preview","DAE 模式仅导出规则，不修改配置")
  return {ok=true,policy=p,readonly=true,warning="在 DAE 现有 routing{} 中置于宽泛 direct/fallback 之前。仅匹配已捕获且可识别域名/MAC 的流量；已有直连/PPE 流可能不命中。请先备份并使用 DAE 自己的配置验证；未真机验证。"}
 end
 if p.strategy=="nft" then
  if action=="apply" then error("严格 MAC 规则仅预览；尚未真机验证 PPE 流量排除",0) end
  local compatible,reason=pcall(safety,p.mode~="all","nft")
  return {ok=true,policy=p,dns=dns_data(p),readonly=true,warning="严格 MAC 双栈规则只读预览，需真机确认硬件流量排除及 DNS 兼容性"..(compatible and "" or (": "..tostring(reason)))}
 end
 safety(true,"dns")
 if action=="apply" then
  must(request.confirmed==true,"Explicit confirmation required")
  apply(p)
 end
 return {ok=true,policy=p,dns=dns_data(p),warning=p.strategy=="dns" and "DNS-only 影响所有使用本机 dnsmasq 的局域网客户端，仅阻断后续 DNS 解析；不会阻断直连 IP、缓存、DoH/DoT 或既有 PPE 连接" or "仅直接连接 br-lan 的选定 MAC；策略当前为试行版，重启后失效；不修改全局 DNS 配置、PPE 或代理"}
end)
if not ok then result={ok=false,error=tostring(result):sub(1,256)} end
print(json.stringify(result))
