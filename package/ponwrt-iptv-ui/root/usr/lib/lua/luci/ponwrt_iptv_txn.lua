-- SPDX-License-Identifier: Apache-2.0
-- Root-only transaction engine. The adapter implements filesystem/UCI/runtime.
local M = {}
local names = {"network","firewall","igmpproxy","udpxy","nft"}
local services = {"igmpproxy","udpxy"}
local function copy(t) local r={} for k,v in pairs(t or {}) do r[k]=v end return r end
local function same(a,b)
 return a and b and a.present==b.present and a.data==b.data and a.mode==b.mode
end
local function matches(a,b,keys)
 for _,k in ipairs(keys) do if not same(a[k],b[k]) then return false,k end end
 return true
end
local function must(v,e) if not v then error(e,0) end return v end
local function tok(v) return type(v)=="string" and #v==64 and v:match("^[a-f0-9]+$") end
local function equal_service(a,b)
 return a and b and a.enabled==b.enabled and a.running==b.running
end
local function same_services(a,b)
 for _,s in ipairs(services) do if not equal_service(a[s],b[s]) then return false end end
 return true
end
local function changed(a,b)
 local r={} for _,k in ipairs(names) do if not same(a[k],b[k]) then r[#r+1]=k end end return r
end
local function keys_union(a,b)
 local seen,r={},{} for _,list in ipairs({a,b}) do for _,k in ipairs(list or {}) do if not seen[k] then seen[k]=true;r[#r+1]=k end end end return r
end
local function sync(a,target,only,boot)
 for _,s in ipairs(services) do if only[s] then a.service_set(s,target[s],boot) end end
end
local function public_pending(p,a)
 if not p then return nil end
 return {token=p.token,expires=p.expires,rollback_seconds=math.max(0,p.expires-a.now()),error=p.error}
end
function M.new(a,planner)
 local function managed() return a.load("managed") end
 local function pending() return a.load("pending") end
 local function rollback(token,boot,force)
  local p=must(pending(),"No pending IPTV change")
  must(force or (tok(token) and p.token==token),"Transaction token mismatch")
  -- Never write over a user's independent edit during the confirmation window.
  local live=a.capture()
  for _,k in ipairs(p.keys) do
   if not same(live[k],p.before[k]) and not same(live[k],p.after[k]) then
    p.error="Configuration changed externally; automatic rollback will not overwrite it. Restore the private backup or resolve the conflict."
    a.save("pending",p);error(p.error,0)
   end
  end
  local ok,why=pcall(function()
   -- Stop only the service owned by the transaction before reverting files.
   if not boot then
    for _,s in ipairs(services) do if p.service_keys[s] then a.service_set(s,{running=false,enabled=false},false) end end
   end
   for _,k in ipairs(p.keys) do if not same(live[k],p.before[k]) then a.write(k,p.before[k],live[k]) end end
   a.reload(p.after.nft,p.before.nft,boot,p.keys)
   sync(a,p.services_before,p.service_keys,boot)
   if p.old then a.save("managed",p.old) else a.remove("managed") end
   a.remove("pending"); a.remove("preview")
  end)
  if not ok then p.error="Rollback incomplete; private backup retained: "..tostring(why);a.save("pending",p);error(p.error,0) end
  return {ok=true,message="Rolled back"}
 end
 local function status()
  local live=a.capture();local sv=a.services();local state=managed()
  local snap=a.snapshot(live,sv)
  local p=pending();local conflict=false
  if state then
   conflict=not matches(live,state.expected,state.keys)
   if state.service and not equal_service(sv[state.service],state.services[state.service]) then conflict=true end
  end
  if state and not conflict and state.request.mode=="bridge" then
   for _,d in ipairs(snap.devices or {}) do if d.name==state.request.port then d.lan=true end end
  end
  return {state=state and state.request or {mode="off"},devices=snap.devices,interfaces=snap.interfaces,services=sv,pending=public_pending(p,a),conflict=conflict,
    error=conflict and "Managed configuration or service changed outside this page; refusing to overwrite it." or nil}
 end
 local function preview(request)
  must(not pending(),"Confirm or roll back the existing change first")
  a.clean_check()
  local old=managed();local live=a.capture();local sv=a.services();local base=copy(live)
  if old then
   must(a.tables_match(live.nft),"Unexpected external IPTV nft table")
   local ok,k=matches(live,old.expected,old.keys);must(ok,"Managed configuration changed externally: "..tostring(k))
   if old.service then must(equal_service(sv[old.service],old.services[old.service]),"Managed IPTV service changed externally") end
   for _,k in ipairs(old.keys) do base[k]=old.baseline[k] end
  else
   must(not live.nft.present and not a.table_exists(),"Existing IPTV nft file/table is not owned by this manager")
  end
  local base_sv=copy(sv)
  if old and old.service then base_sv[old.service]=old.baseline_services[old.service] end
  local snap=a.snapshot(base,base_sv)
  -- Verified managed runtime devices still exist until the new transaction
  -- reloads netifd. Ignore only exact previous manager-owned bridge names.
  if old and old.request.mode=="bridge" then
   local filtered={}
   for _,d in ipairs(snap.devices or {}) do
    if not ({["br-iptv"]=true,["ct-iptv-svc"]=true,["ct-iptv-mc"]=true,["ct-iptv-igmp"]=true})[d.name] then filtered[#filtered+1]=d end
   end
   snap.devices=filtered
  end
  if old and old.request.mode=="http" then
   local filtered={}
   for _,v in ipairs(snap.listeners or {}) do
    if v~=old.request.listen_addr..":"..old.request.port then filtered[#filtered+1]=v end
   end
   snap.listeners=filtered
  end
  local result=planner.plan(request,snap)
  if not result.ok then return result end
  local normalized=result.state or result.request
  local after=a.stage(base,result.ops or {})
  after.nft=result.nft and {present=true,data=result.nft,mode=644} or base.nft
  local service=result.service
  local target_sv=copy(base_sv)
  if service then target_sv[service]={running=true,enabled=true} end
  local keys=changed(live,after);local owned=changed(base,after)
  local sk={}
  for _,s in ipairs(services) do if not equal_service(sv[s],target_sv[s]) then sk[s]=true end end
  for _,k in ipairs(keys) do
   if k=="igmpproxy" or k=="udpxy" then sk[k]=true end
  end
  if after.nft.present then a.validate_nft(after.nft.data) end
  local baseline_services=base_sv
  local next_state=nil
  if normalized.mode~="off" then
   local oldfiles,newfiles={},{}
   for _,k in ipairs(owned) do oldfiles[k]=base[k];newfiles[k]=after[k] end
   next_state={request=normalized,keys=owned,baseline=oldfiles,expected=newfiles,service=service,services=target_sv,baseline_services=baseline_services}
  end
  local token=a.random();local p={token=token,expires=a.now()+180,before=live,after=after,keys=keys,service_keys=sk,
   services_before=sv,services_after=target_sv,old=old,next=next_state,state_digest=a.managed_digest()}
  a.save("preview",p)
  local changes=result.changes or {}
  if old then table.insert(changes,1,"Replace previous managed IPTV configuration, preserving verified baseline") end
  return {ok=true,changes=changes,errors={},token=token,expires=p.expires}
 end
 local function apply(token)
  must(tok(token),"Invalid transaction token");must(not pending(),"A change is already pending")
  local p=must(a.load("preview"),"Preview again")
  must(p.token==token and p.expires>=a.now(),"Preview is expired")
  a.clean_check()
  must(a.managed_digest()==p.state_digest,"Managed state changed; preview again")
  local ok,k=matches(a.capture(),p.before,names);must(ok,"Configuration changed since preview: "..tostring(k))
  must(same_services(a.services(),p.services_before),"Service state changed since preview")
  must(a.tables_match(p.before.nft),"External IPTV table appeared since preview")
  -- Full config and validated nft file are staged before changing any live bytes.
  if p.after.nft.present then a.validate_nft(p.after.nft.data) end
  local count=0 for _ in pairs(p.service_keys) do count=count+1 end
  if #p.keys==0 and count==0 then
   a.remove("preview");return {ok=true,message="No changes needed",rollback_seconds=0}
  end
  p.expires=a.now()+90
  a.save("pending",p)
  -- Recovery must be scheduled before the first live write. A reboot also sees the
  -- persistent pending state before networking starts.
  local ok2,why=pcall(function()
   a.timer(token,90)
   a.clean_check()
   must(matches(a.capture(),p.before,names),"Live configuration changed before application")
   for _,s in ipairs(services) do if p.service_keys[s] then a.service_set(s,{running=false,enabled=false},false) end end
   for _,k in ipairs(p.keys) do a.write(k,p.after[k],p.before[k]) end
   a.reload(p.before.nft,p.after.nft,false,p.keys)
   sync(a,p.services_after,p.service_keys,false)
  end)
  if not ok2 then
   local rb,err=pcall(rollback,token,false,false)
   error("Apply failed; "..(rb and "rolled back" or ("rollback requires attention: "..tostring(err)))..": "..tostring(why),0)
  end
  return {ok=true,message="Changes applied; confirm before rollback timer expires",rollback_seconds=90,token=token}
 end
 local function confirm(token)
  local p=must(pending(),"No pending change")
  must(tok(token) and p.token==token,"Transaction token mismatch")
  must(a.now()<p.expires,"Confirmation time expired; rollback pending")
  local ok,k=matches(a.capture(),p.after,p.keys);must(ok,"Live configuration changed: "..tostring(k))
  local actual=a.services()
  for s in pairs(p.service_keys) do must(equal_service(actual[s],p.services_after[s]),"IPTV service state does not match preview") end
  if p.next then a.save("managed",p.next) else a.remove("managed") end
  a.remove("pending");a.remove("preview")
  return {ok=true,message="Confirmed"}
 end
 return {status=status,preview=preview,apply=apply,confirm=confirm,
  rollback=function(token) return rollback(token,false,false) end,
  boot=function() if pending() then return rollback(nil,true,true) end return {ok=true} end,
  timeout=function(token) local p=pending();if p and tok(token) and p.token==token then return rollback(token,false,false) end;return {ok=true} end}
end
return M
