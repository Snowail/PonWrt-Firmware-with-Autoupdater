#!/usr/bin/lua5.1
-- SPDX-License-Identifier: MIT
-- Runtime trial only: no permanent UCI or global offload changes. Private
-- dnsmasq drop-in is allowed only in an already active, private conf-dir.
local fs,n,json,G=require("nixio.fs"),require("nixio"),require("luci.jsonc"),require("luci.ponwrt_gameblock")
local D=require("luci.ponwrt_gameblock_dns")
local state="/var/run/ponwrt-gameblock.json"
local preset="/var/run/ponwrt-gameblock-preset.json"
local legacy_drop=D.legacy.."/ponwrt-gameblock.conf"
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
local function read_policy(path)
 if not exists(path) then return nil end
 must(safe_file(path),"Unsafe game policy state")
 local f=must(io.open(path,"r"),"Cannot inspect policy");local s=f:read(32769);f:close()
 local v=must(json.parse(s),"Invalid policy state");local r=G.compile(v);must(r.strategy=="dns","Invalid saved DNS policy");r.native_dir=must(D.valid_dir(v.native_dir or D.legacy),"Invalid saved DNS directory");return r
end
local function read_state() return read_policy(state) end
-- Reuse the firmware's own validated MetaCubeX generation, not arbitrary
-- DAE custom data or user-selected paths. Both payload and metadata checked.
local function nonwritable(mode)
 return type(mode)=="number" and mode%10%4<2 and math.floor(mode/10)%10%4<2
end
local function directory(path)
 local cur=""
 for part in path:gmatch("[^/]+")do
  cur=cur.."/"..part;local s=fs.lstat(cur)
  must(s and s.type=="dir" and s.uid==0 and nonwritable(s.modedec),"GeoSite 数据目录不可用")
 end
end
local function trusted_file(path,upper)
 local s=fs.lstat(path)
 return s and s.type=="reg" and s.uid==0 and s.nlink==1 and s.size>0 and s.size<=upper and nonwritable(s.modedec) and s
end
local function catalog(profile)
 local ptr="/usr/local/share/dae";local db,meta
 local link=fs.lstat(ptr)
 if link then
  directory("/usr/local/share")
  local gen=link.type=="lnk" and link.uid==0 and fs.readlink(ptr)
  must(type(gen)=="string" and gen:match("^/etc/ponwrt%-geodata/gen%-%w+$"),"GeoSite 为自定义来源")
  directory(gen)
  db=gen.."/geosite.dat";meta=gen.."/geosite.json"
 else
  directory("/usr/share/v2ray");directory("/usr/share/ponwrt/geodata")
  db="/usr/share/v2ray/geosite.dat";meta="/usr/share/ponwrt/geodata/geosite.json"
 end
 local dat=must(trusted_file(db,32*1024*1024),"GeoSite 数据不可用")
 must(trusted_file(meta,4096),"GeoSite 元数据不可用")
 local f=must(io.open(meta,"rb"),"GeoSite 元数据不可用");local raw=f:read(4097);f:close()
 local m=json.parse(raw)
 must(type(m)=="table" and m.source=="MetaCubeX" and m.size==dat.size and type(m.sha256)=="string" and #m.sha256==64 and m.sha256:match("^[0-9a-f]+$"),"GeoSite 来源未确认")
 local hash=output("/usr/bin/timeout -k 1 15 /usr/bin/sha256sum "..db,4096):match("^([a-f0-9]+)%s")
 must(hash==m.sha256,"GeoSite 文件校验失败")
 local out=G.catalog(db,profile);out.ok=true;out.source="MetaCubeX";out.date=m.date
 return out
end

local function write(p,data)
 local f=must(io.open(p,"wb"),"Cannot write private policy")
 must(f:write(data) and f:close() and fs.chmod(p,"600"),"Cannot save private policy")
end
-- A separately retained volatile preset is only written after a successful
-- explicit first application. It never activates itself at reboot.
local function save_preset(p)
 must(not exists(preset) or safe_file(preset),"Unsafe saved game policy")
 local tmp=preset..".new"
 must(not exists(tmp),"Saved policy temporary file conflict")
 local ok,err=pcall(function()
  write(tmp,json.stringify(p));must(fs.rename(tmp,preset),"Cannot commit saved policy")
 end)
 if not ok then
  if safe_file(tmp) then fs.unlink(tmp) end
  error(err,0)
 end
end
local function native_dns()return D.discover(fs,output("pidof dnsmasq",512))end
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
  local native=native_dns()
  if strategy=="dns" then
   must(native.local_only,"DNS 屏蔽需要本机局域网 DNS 服务")
  end
  return true,native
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
local function policy_drop(p)
 local dir=must(D.valid_dir(p.native_dir or D.legacy),"Invalid saved DNS directory")
 if not D.safe_dir(fs,dir,true)then return nil end
 return dir.."/ponwrt-gameblock.conf"
end
local function owned_dropin(p)
 local dropin=policy_drop(p)
 if not dropin or not safe_file(dropin) then return false end
 local f=must(io.open(dropin,"rb"),"Cannot read DNS drop-in")
 local data=f:read(32769);f:close()
 return data==dns_data(p)
end
local function remove(p)
 must(p.strategy=="dns","Only DNS-only activation is supported")
 local dropin=policy_drop(p);local native=native_dns()
 if dropin and exists(dropin) then
  must(owned_dropin(p),"DNS drop-in was modified externally; refusing to overwrite")
  must(fs.unlink(dropin),"Cannot remove own drop-in")
 end
 -- Also restart if a previous rollback removed the file but restart failed.
 if native.dir==(p.native_dir or D.legacy)then must(run("/etc/init.d/dnsmasq restart") and D.wait_same(native,native_dns,function()n.nanosleep(0,200000000)end),"DNS restart failed; retry rollback")end
 if exists(state) then must(safe_file(state),"Unsafe game state");must(fs.unlink(state),"Cannot remove game state") end
end
local function apply(p,remember)
 must(not exists("/var/run/ponwrt-fwupdate.json") and not exists("/var/run/ponwrt-fwupdate-txn.json"),"请先停用新版本游戏机规则")
 must(p.strategy=="dns","严格 MAC 规则仅预览；尚未真机验证 PPE 流量排除")
 local _,native=safety(true,"dns");p.native_dir=native.dir;local dropin=must(policy_drop(p),"DNS directory unavailable")
 must(not exists(state) and not exists(dropin) and not exists(legacy_drop),"已有试行规则；先撤销，不覆盖任何未知规则")
 if remember then must(not exists(preset) or safe_file(preset),"Unsafe saved game policy") end
 local dns=must(dns_data(p),"Missing DNS configuration")
 -- Journal the owned policy before touching anything. This allows explicit
 -- rollback after power loss/failed RPC (the policy and journal are volatile).
 write(state,json.stringify(p))
 local ok,err=pcall(function()
  must(not exists(dropin),"DNS drop-in conflict")
  write(dropin,dns)
  must(run("dnsmasq --test --conf-file="..dropin),"dnsmasq 规则校验失败")
  must(run("/etc/init.d/dnsmasq restart"),"DNS service restart failed")
  must(D.wait_same(native,native_dns,function()n.nanosleep(0,200000000)end) and owned_dropin(p),"DNS service or isolated drop-in unavailable after restart")
  if remember then save_preset(p) end
 end)
 if not ok then
  local restored,why=pcall(remove,p)
  error(tostring(err)..(not restored and "; rollback incomplete: "..tostring(why) or ""),0)
 end
end
local function legacy_present()
 if exists(state) or exists(legacy_drop)then return true end
 local ok,native=pcall(native_dns)
 return ok and exists(native.dir.."/ponwrt-gameblock.conf") or false
end
local action=arg[1]
if action=="list" then print('{"status":{},"catalog":{"profile":"str"},"matrix_status":{},"matrix_suggest":{"profile":"str","level":"str"},"matrix_preview":{"request":"str"},"matrix_apply":{"request":"str"},"matrix_recover":{},"matrix_verify":{"profile":"str"},"preview":{"request":"str"},"apply":{"request":"str"},"rollback":{},"resume":{}}');os.exit(0) end
local rpc_spec={status={},catalog={profile=""},matrix_status={},matrix_suggest={profile="",level=""},matrix_preview={request=""},matrix_apply={request=""},matrix_recover={},matrix_verify={profile=""},matrix_boot={},resume={},rollback={},preview={request=""},apply={request=""}}
local ok,result=pcall(function()
 local max=action and action:match("^matrix_") and 65536 or 16384;local raw=io.read(max+1) or "{}";must(#raw<=max,"Request too large")
 local params=must(require("luci.ponwrt_rpc").clean(json.parse(raw),rpc_spec[action]),"Invalid request")
 if action and action:match("^matrix_") then return require("luci.ponwrt_gameblock_runtime").call(action,params,{catalog=catalog,devices=devices,safety=safety,native_dns=native_dns,legacy=legacy_present}) end
 if action=="catalog" then return catalog(params.profile) end
 if action=="status" then
  local p=read_state();local compat,reason=pcall(safety,true,"dns")
  local saved,last=pcall(read_policy,preset)
  return {ok=true,active=p~=nil and owned_dropin(p),pending=p~=nil,compatible=compat,reason=not compat and tostring(reason) or nil,policy=p,preset=saved and last or nil,preset_error=not saved and tostring(last) or nil,devices=devices(),counters=""}
 elseif action=="resume" then
  local p=must(read_policy(preset),"No previously confirmed DNS-only policy")
  apply(p,false);return {ok=true}
 elseif action=="rollback" then
  local p=must(read_state(),"No owned policy; refusing to delete unknown rules")
  remove(p);return {ok=true}
 end
 must(action=="preview" or action=="apply","Unknown method")
 local request=must(type(params.request)=="string" and json.parse(params.request),"Invalid policy")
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
  apply(p,true)
 end
 return {ok=true,policy=p,dns=dns_data(p),warning=p.strategy=="dns" and "DNS-only 影响所有使用本机 dnsmasq 的局域网客户端，仅阻断后续 DNS 解析；不会阻断直连 IP、缓存、DoH/DoT 或既有 PPE 连接" or "仅直接连接 br-lan 的选定 MAC；策略当前为试行版，重启后失效；不修改全局 DNS 配置、PPE 或代理"}
end)
if not ok then result={ok=false,error=tostring(result):sub(1,256)} end
print(json.stringify(result))
