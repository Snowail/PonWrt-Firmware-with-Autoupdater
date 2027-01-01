-- SPDX-License-Identifier: Apache-2.0
local root=arg[1]
package.path=root.."/package/ponwrt-iptv-ui/root/usr/lib/lua/?.lua;"..package.path
local txn=require("luci.ponwrt_iptv_txn")
local native_state=os.getenv("IPTV_NATIVE_JSON_STATE")=="1"
local codec,json
if native_state then codec=require("luci.ponwrt_iptv_state");json=require("luci.jsonc") end
local function copy(v)
 if type(v)~="table" then return v end
 local t={} for k,x in pairs(v) do t[k]=copy(x) end return t
end
local function fixture()
 local time=1000
 local fs={network={present=true,data="original network",mode=600},firewall={present=true,data="firewall custom",mode=644},
  igmpproxy={present=true,data="default igmp",mode=600},udpxy={present=true,data="default udp",mode=600},nft={present=false}}
 local initial=copy(fs);local sv={igmpproxy={enabled=false,running=false},udpxy={enabled=false,running=false}}
 local state,log={},{};local a={fail_write=nil,fail_reload=false,fail_timer=false,other_table=false,dirty=false}
 function a.capture()return copy(fs)end
 function a.services()return copy(sv)end
 function a.load(k)return copy(state[k])end
 function a.save(k,v)state[k]=native_state and json.parse(codec.encode(v,json)) or copy(v)end
 function a.remove(k)state[k]=nil end
 function a.managed_digest()return state.managed and state.managed.request.mode or "absent"end
 function a.now()return time end
 local seq=0
 function a.random()seq=seq+1;return string.format("%064x",seq)end
 function a.clean_check()assert(not a.dirty,"dirty")end
 function a.snapshot(base,s) return {base=base,services=s,devices={{name="br-iptv"},{name="lan1"}},interfaces={},listeners={}}end
 function a.stage(base,ops)
  local o={}
  for k,v in pairs(base) do o[k]=native_state and v or copy(v) end
  for _,r in ipairs(ops) do o[r.key]=copy(o[r.key]);o[r.key].data=r.value end
  return o
 end
 function a.write(k,v)if a.fail_write==k then a.fail_write=nil;error("write error")end;fs[k]=copy(v);log[#log+1]="write:"..k end
 function a.validate_nft(s)assert(type(s)=="string")end
 function a.table_exists()return a.other_table end
 function a.tables_match(_)return not a.other_table end
 function a.reload(_,_,boot,_)if a.fail_reload then a.fail_reload=false;error("reload failed")end;log[#log+1]=boot and "boot" or "reload" end
 function a.service_set(s,v,boot)sv[s]=copy(v);log[#log+1]=s..":"..tostring(v.running)..":"..tostring(boot)end
 function a.timer(t,n)assert(state.pending and state.pending.token==t and #log==0 or state.pending);if a.fail_timer then error("timer failure")end;log[#log+1]="timer"end
 local planner={plan=function(req,snap)
  if req.mode=="invalid" then return {ok=false,errors={"invalid"}}end
  local key=req.mode=="bridge" and "network" or req.mode=="direct" and "igmpproxy" or req.mode=="http" and "udpxy"
  local service=req.mode=="direct" and "igmpproxy" or req.mode=="http" and "udpxy" or nil
  if key then assert(snap.base[key].data==initial[key].data,"baseline modified")end
  return {ok=true,state=copy(req),service=service,ops=key and {{key=key,value=req.mode}} or {},changes={"preview"},nft=req.mode=="bridge" and "table bridge" or req.mode=="http" and "table inet" or nil}
 end}
 return txn.new(a,planner),a,fs,initial,sv,state,log,function(t)time=t end
end
local count=0
local function check(name,f)local ok,e=pcall(f);assert(ok,name..": "..tostring(e));count=count+1;print("PASS "..name)end
local function rejected(f)assert(not pcall(f))end
check("default status preview off no writes or services",function()
 local m,a,fs,ini,sv,st,log=fixture();assert(m.status().state.mode=="off" and #log==0)
 local p=m.preview({mode="off"});assert(p.ok and #log==0)
 assert(m.apply(p.token).rollback_seconds==0 and #log==0 and not st.pending)
end)
check("preview invalid request produces no side effects",function()local m,a,fs,i,sv,st,l=fixture();assert(not m.preview({mode="invalid"}).ok and #l==0 and not st.pending)end)
check("dirty UCI rejects",function()local m,a=fixture();a.dirty=true;rejected(function()m.preview({mode="bridge"})end)end)
check("external nft table conflict",function()local m,a=fixture();a.other_table=true;rejected(function()m.preview({mode="bridge"})end)end)
check("preview token and change detection",function()
 local m,a,fs,i,sv,st,l=fixture();local p=m.preview({mode="bridge"})
 rejected(function()m.apply(string.rep("a",64))end);fs.network.data="manual change";rejected(function()m.apply(p.token)end);assert(#l==0)
end)
check("timer before live writes then confirm",function()
 local m,a,fs,i,sv,st,l=fixture();local p=m.preview({mode="bridge"});assert(m.apply(p.token).rollback_seconds==90 and l[1]=="timer")
 assert(st.pending and fs.network.data=="bridge" and fs.nft.present)
 assert(m.confirm(p.token).ok and st.managed and not st.pending)
end)
check("manual rollback preserves bytes",function()
 local m,a,fs,i,sv,st,l=fixture();local p=m.preview({mode="bridge"});m.apply(p.token);assert(m.rollback(p.token).ok)
 assert(fs.network.data==i.network.data and fs.firewall.data==i.firewall.data and not fs.nft.present and not st.managed)
end)
check("automatic timeout and stale token",function()
 local m,a,fs,i,sv,st,l,t=fixture();local p=m.preview({mode="direct"});m.apply(p.token);assert(sv.igmpproxy.running)
 t(1100);m.timeout(string.rep("a",64));assert(st.pending);m.timeout(p.token)
 assert(fs.igmpproxy.data==i.igmpproxy.data and not sv.igmpproxy.running and not st.pending)
end)
check("reboot pending rolls back before network",function()
 local m,a,fs,i,sv,st,l=fixture();local p=m.preview({mode="http"});m.apply(p.token);m.boot();assert(not st.pending and not fs.nft.present and fs.udpxy.data==i.udpxy.data and not sv.udpxy.enabled)
end)
check("switch managed modes, off restores original",function()
 local m,a,fs,i,sv,st,l=fixture();local p=m.preview({mode="bridge"});m.apply(p.token);m.confirm(p.token)
 p=m.preview({mode="http"});m.apply(p.token);m.confirm(p.token);assert(fs.network.data==i.network.data and sv.udpxy.running and fs.nft.data=="table inet")
 p=m.preview({mode="off"});m.apply(p.token);m.confirm(p.token);assert(not st.managed and fs.udpxy.data==i.udpxy.data and not fs.nft.present and not sv.udpxy.enabled)
end)
check("change active same service preserves original baseline",function()
 local m,a,fs,i,sv,st,l=fixture();local p=m.preview({mode="direct"});m.apply(p.token);m.confirm(p.token)
 p=m.preview({mode="direct"});assert(p.ok)
end)
check("unrelated manual edits are kept and conflicts rejected",function()
 local m,a,fs,i,sv,st,l=fixture();local p=m.preview({mode="bridge"});m.apply(p.token);m.confirm(p.token)
 fs.firewall.data="unrelated later edit";p=m.preview({mode="off"});m.apply(p.token);m.confirm(p.token)
 assert(fs.firewall.data=="unrelated later edit")
 p=m.preview({mode="bridge"});m.apply(p.token);m.confirm(p.token);fs.network.data="manual owned change"
 rejected(function()m.preview({mode="off"})end);assert(fs.network.data=="manual owned change")
end)
check("rollback never clobbers external edit",function()
 local m,a,fs,i,sv,st,l=fixture();local p=m.preview({mode="bridge"});m.apply(p.token);fs.network.data="externally changed"
 rejected(function()m.rollback(p.token)end);assert(st.pending and st.pending.error and fs.network.data=="externally changed")
end)
check("failed timer no application",function()
 local m,a,fs,i,sv,st,l=fixture();a.fail_timer=true;local p=m.preview({mode="bridge"});rejected(function()m.apply(p.token)end)
 assert(fs.network.data==i.network.data and not st.pending)
end)
check("partial write failure restores byte-exact snapshot",function()
 local m,a,fs,i,sv,st,l=fixture();a.fail_write="nft";local p=m.preview({mode="bridge"});rejected(function()m.apply(p.token)end)
 assert(fs.network.data==i.network.data and not fs.nft.present and not st.pending)
end)
check("reload failure restores config",function()
 local m,a,fs,i,sv,st,l=fixture();a.fail_reload=true;local p=m.preview({mode="bridge"});rejected(function()m.apply(p.token)end)
 assert(fs.network.data==i.network.data and not st.pending)
end)
check("confirmation expired",function()
 local m,a,fs,i,sv,st,l,t=fixture();local p=m.preview({mode="bridge"});m.apply(p.token);t(1100);rejected(function()m.confirm(p.token)end);m.timeout(p.token);assert(not st.pending)
end)
print(count.." transaction regressions passed"..(native_state and " with real luci.jsonc preview/pending/managed persistence" or ""))
