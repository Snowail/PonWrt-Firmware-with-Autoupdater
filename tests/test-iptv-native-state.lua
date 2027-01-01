-- Native ARM64 Lua + actual luci.jsonc; no device access.
local repo=assert(arg[1])
package.path=repo.."/package/ponwrt-iptv-ui/root/usr/lib/lua/?.lua;"..package.path
local codec=require("luci.ponwrt_iptv_state")
local json=require("luci.jsonc")
local entry={present=true,mode=600,data="config interface 'lan'\n\toption name '中文\"\\测试'\n"}
local after={present=true,mode=600,data=entry.data.."\n"}
local service={enabled=false,running=false}
local sv={igmpproxy=service,omcproxy=service,udpxy=service}
local old={request={mode="bridge",ports={"lan1","lan2"}},baseline={network=entry},expected={network=after},services=sv,baseline_services=sv,keys={"network"}}
-- Model actual txn alias graph. Native serializer historically erases
-- repeated refs, including the whole p.before table in the worst case.
local baseline={network=entry,firewall=entry,nft={present=false}}
local state={before=baseline,after={network=after,firewall=entry,nft=baseline.nft},old=old,next=old,
 services_before=sv,services_after=sv,request=old.request,expires=1800000000,token=string.rep("a",64),service_keys={},keys={"network"}}
local unsafe=json.parse(json.stringify(state))
local function good(v)
 return v.before and v.before.network and v.before.firewall and v.before.nft and
  v.before.network.data==entry.data and v.before.firewall.data==entry.data and v.before.nft.present==false and
  v.after and v.after.network and v.after.firewall and v.after.network.data==after.data and
  v.old and v.old.baseline and v.old.baseline.network and v.old.expected and v.old.expected.network and
  v.next and v.next.baseline and v.next.baseline.network and v.next.expected and v.next.expected.network and
  v.services_before and v.services_before.igmpproxy and v.services_before.omcproxy and v.services_before.udpxy and
  v.services_after and v.services_after.igmpproxy and v.services_after.omcproxy and v.services_after.udpxy and
  v.request and v.request.ports and #v.request.ports==2 and v.token==state.token
end
assert(not good(unsafe),"expected native serialization alias reproduction")
for i=1,20 do
 local v=json.parse(codec.encode(state,json));assert(good(v),"lost persisted state")
 assert(v.before.network.mode==600 and v.services_before.igmpproxy.enabled==false and v.next.request.mode=="bridge")
end
local cyclic={};cyclic.self=cyclic
assert(not pcall(codec.encode,cyclic,json))
assert(not pcall(codec.encode,state,json,64))
print("PASS native luci.jsonc alias regression reproduced; detached preview/pending/managed snapshots, UTF-8/UCI bytes, booleans and arrays preserved")
