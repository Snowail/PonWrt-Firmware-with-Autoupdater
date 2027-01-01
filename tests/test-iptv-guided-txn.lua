-- Actual IPTV planner + transaction engine, using bounded in-memory
-- filesystem/clock/netifd and service fixtures, not a live router.
local root=assert(arg[1]);package.path=root.."/package/ponwrt-iptv-ui/root/usr/lib/lua/?.lua;"..package.path
local planner=require("luci.ponwrt_iptv_plan");local txn=require("luci.ponwrt_iptv_txn")
local native_state=os.getenv("IPTV_NATIVE_JSON_STATE")=="1"
local codec,json;if native_state then codec=require("luci.ponwrt_iptv_state");json=require("luci.jsonc") end
local function cp(x) if type(x)~="table" then return x end local r={} for k,v in pairs(x) do r[k]=cp(v) end return r end
local function fixture()
 local live={network={present=true,data="config interface 'wan'\n option device 'pon0.81'\n option password 'fixture-private'\n",mode=600},
 firewall={present=true,data="unchanged firewall baseline",mode=644},igmpproxy={present=true,data="disabled igmp",mode=600},udpxy={present=true,data="disabled http",mode=600},nft={present=false}}
 local original=cp(live)
 local services={igmpproxy={enabled=false,running=false},udpxy={enabled=false,running=false}}
 local snapshot={
 network={br={[".type"]="device",name="br-lan",type="bridge",ports={"lan1","port-a"}},lan={[".type"]="interface",proto="static",device="br-lan"},wan={[".type"]="interface",proto="pppoe",device="pon0.81",username="fixture-private",password="fixture-private"}},
 firewall={lan={[".type"]="zone",name="lan",network={"lan"}},wan={[".type"]="zone",name="wan",network={"wan","wan6"}}},
 igmpproxy={cfg1={[".type"]="igmpproxy",quickleave="0"}},udpxy={cfg2={[".type"]="udpxy",disabled="1",respawn="1",verbose="0",status="1",port="4022"}},
 devices={{name="lan1",lan=true,physical_lan=true,member=true,carrier=true},{name="port-a",lan=true,physical_lan=true,member=true,carrier=true},{name="pon0",physical_pon=true},{name="pon0.81"},{name="zt-other",physical_lan=false}},
 interfaces={{name="lan",device="br-lan",up=true,ipv4={{address="10.0.0.1",mask=24}}},{name="wan",device="pppoe-wan",up=true,ipv4={{address="198.51.100.23",mask=32}}}},
 table_busy=false,listeners={}
 }
 local state,log={},{};local a={lease=true};local n=0;local clock=1000
 function a.capture() return cp(live) end
 function a.services() return cp(services) end
 function a.load(k) return cp(state[k]) end
 function a.save(k,v) state[k]=native_state and json.parse(codec.encode(v,json)) or cp(v) end
 function a.remove(k) state[k]=nil end
 function a.managed_digest() return state.managed and "managed" or "absent" end
 function a.now() return clock end
 function a.random() n=n+1;return string.format("%064x",n) end
 function a.clean_check() assert(not a.dirty,"other network configuration is pending") end
 function a.snapshot(base,sv) local s=cp(snapshot);s.services=cp(sv);return s end
 function a.stage(base,ops)
  local result=cp(base)
  for _,o in ipairs(ops) do
   local pkg=o.key:match("^([a-z]+)%.")
   assert(pkg and result[pkg])
   -- All new network operations are owned IPTV-specific sections; WAN
   -- credentials, downstream LAN and known system sections never written.
   if pkg=="network" then assert(o.key:match("^network%.ponwrt_iptv_") or o.key:match("^network%.pwiptv[mb]")) end
   result[pkg].data=result[pkg].data.."\n"..o.op..":"..o.key.."="..o.value
  end
  return result
 end
 function a.write(k,v,expected) assert(live[k].data==expected.data);live[k]=cp(v);log[#log+1]="write:"..k end
 function a.validate_nft(data) assert(data:find("table inet ponwrt_iptv",1,true)) end
 function a.table_exists() return false end
 function a.tables_match(_) return true end
 function a.reload(_,_,boot,_) log[#log+1]=boot and "boot" or "reload" end
 function a.service_set(s,v,boot)
  services[s]=cp(v);log[#log+1]=s..":"..tostring(v.running)
  if v.running then assert(a.lease_checked,"service started before validated upstream") end
 end
 function a.wait_upstream(req,first)
  if req and req.native then
   assert(live.network.data:find('network.pwiptvb.ip4table=987',1,true));assert(a.lease,'native lease failure');a.lease_checked=true;return
  end
  if not(req and req.create) then return end
  assert(live.network.data:find("network.ponwrt_iptv_uplink.ip4table=987",1,true))
  assert(live.network.data:find("network.ponwrt_iptv_uplink.defaultroute=0",1,true))
  assert(live.network.data:find("network.ponwrt_iptv_uplink.peerdns=0",1,true))
  assert(live.firewall.data:find("firewall.ponwrt_iptv_zone.forward=DROP",1,true))
  log[#log+1]=first and "lease-check-before-service" or "lease-check-on-confirm"
  assert(a.lease,"DHCP lease/route conflict")
  a.lease_checked=true
 end
 function a.timer(t,n) assert(state.pending and state.pending.token==t and n==90);log[#log+1]="timer" end
 function a.time(t) clock=t end
 return txn.new(a,planner),a,live,original,state,services,snapshot,log
end
local function req()
 return {mode="http",guided=true,downstream="lan",listen_addr="10.0.0.1",port="4022",create={pon="pon0",vid="95",proto="dhcp"}}
end
local function rejected(f) assert(not pcall(f)) end
local function same(a,b)
 for k,v in pairs(a) do assert(v.present==b[k].present and v.data==b[k].data and v.mode==b[k].mode,k) end
end
do
 local m,a,l,o,st,sv,s,log=fixture();local p=m.preview(req());assert(p.ok and #log==0);same(l,o)
 assert(not table.concat(p.changes," "):find("fixture-private",1,true))
 s.table_busy=true;rejected(function()m.apply(p.token)end);same(l,o);assert(#log==0 and not st.pending)
 print("PASS guided runtime collision introduced after preview causes no live writes")
end
do
 local m,a,l,o,st,sv,s,log=fixture();local p=m.preview(req());a.lease=false
 rejected(function()m.apply(p.token)end);same(l,o);assert(not st.pending and not sv.udpxy.running and log[1]=="timer")
 for _,v in ipairs(log) do assert(v~="udpxy:true") end
 print("PASS DHCP missing/conflicting route rolls back all owned sections byte-for-byte before service starts")
end
do
 local m,a,l,o,st,sv,s,log=fixture();local p=m.preview(req());m.apply(p.token)
 assert(log[1]=="timer" and sv.udpxy.running and st.pending)
 a.lease=false;rejected(function()m.confirm(p.token)end)
 a.time(1100);m.timeout(p.token);same(l,o);assert(not st.managed and not st.pending and not sv.udpxy.running)
 print("PASS confirm rechecks lease, timeout reverts WAN credentials and all files unchanged")
end
do
 local m,a,l,o,st,sv,s,log=fixture();local p=m.preview(req());m.apply(p.token);m.confirm(p.token)
 assert(st.managed and st.managed.request.create.vid=="95")
 assert(l.network.data:find(o.network.data,1,true))
 p=m.preview({mode="off",guided=true});assert(p.ok);m.apply(p.token);m.confirm(p.token)
 same(l,o);assert(not st.managed and not sv.udpxy.enabled)
 print("PASS disabling confirmed managed VLAN/service restores original configs and prior service state")
end

local function native(proto)
 local r={mode='native',guided=true,downstream='lan',native={pon='pon0',vid='43',proto=proto,destinations={'198.18.0.0/16'}}}
 if proto=='dhcp' then r.native.dhcp_options={{code=60,format='text',value='fixture-auth-secret'}}
 else r.native.username='fixture-user';r.native.password='fixture-password' end
 return r
end
do
 local m,a,l,o,st,sv,s,log=fixture()
 local r=native('dhcp');local p=m.preview(r);assert(p.ok)
 assert(not table.concat(p.changes,' '):find('fixture-auth-secret',1,true))
 m.apply(p.token);m.confirm(p.token)
 local visible=m.status().state.native
 assert(visible.dhcp_options[1].configured and visible.dhcp_options[1].value=='')
 r.native.dhcp_options[1].value='';p=m.preview(r);assert(p.ok);local applied=m.apply(p.token);if applied.rollback_seconds>0 then m.confirm(p.token) end
 assert(st.managed.request.native.dhcp_options[1].value=='fixture-auth-secret')
 r.native.dhcp_options={};p=m.preview(r);assert(p.ok);m.apply(p.token);m.confirm(p.token);assert(#st.managed.request.native.dhcp_options==0)
 print('PASS native DHCP credential redaction, blank preservation and explicit removal')
end
do
 local m,a,l,o,st,sv,s,log=fixture()
 local r=native('pppoe');local p=m.preview(r);assert(p.ok)
 m.apply(p.token);m.confirm(p.token)
 local visible=m.status().state.native
 assert(visible.username==nil and visible.password==nil and visible.username_configured and visible.password_configured)
 r.native.username='';r.native.password='';p=m.preview(r);assert(p.ok);local applied=m.apply(p.token);if applied.rollback_seconds>0 then m.confirm(p.token) end
 assert(st.managed.request.native.password=='fixture-password')
 p=m.preview({mode='off',guided=true});assert(p.ok);m.apply(p.token);m.confirm(p.token);same(l,o)
 print('PASS native PPPoE credential redaction, blank preservation and OFF byte restoration')
end
do
 local m,a,l,o,st,sv,s,log=fixture()
 local p=m.preview(native('dhcp'));assert(p.ok);a.lease=false
 rejected(function()m.apply(p.token)end);same(l,o);assert(not st.pending)
 print('PASS native lease validation failure rolls back baseline')
end
