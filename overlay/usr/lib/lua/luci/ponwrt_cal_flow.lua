-- SPDX-License-Identifier: MIT
-- No pathname, partition number, shell option or uploaded archive is accepted.
local M={}
local SZ=262144;local CS=8192
local function hex(s)return(s:gsub(".",function(c)return string.format("%02x",c:byte())end))end
local function ck(v,e) if not v then error(e,0) end return v end
local function unhex(s)ck(type(s)=="string" and #s<=CS*2 and #s>0 and #s%2==0 and not s:find("[^0-9a-f]"),"chunk");return(s:gsub("..",function(x)return string.char(tonumber(x,16))end))end
local function target(t)ck(t=="bosa" or t=="ri","target");return t end
local function h(x)return type(x)=="string" and #x==64 and x:match("^[0-9a-f]+$")end
function M.call(S,J,method,a)
 local D=S.TMP.."/";local R=S.REG.."/original.json"
 local function reg()
  if not S.dir(S.REG,false) then return nil end
  local raw=S.get(R,1024,true); if not raw then return nil end
  local r=J.parse(raw);ck(r and r.profile==S.profile and r.v==1 and h(r.ri) and h(r.bosa),"registry");return r
 end
 if method:match("^legacy") then return require("luci.ponwrt_cal_manual").call(S,J,method,a,reg) end
 local function readstate()return J.parse(S.get(D.."session",2048))end
 local function save(s)S.put(D.."session",J.stringify(s))end
 local function session()
  local s=readstate();ck(s and type(a.token)=="string" and #a.token==32 and s.token==a.token and S.now()<s.expires and S.now()>=s.started,"expired");return s
 end
 local function signin(kind,t)
  local tm=S.now();local s={token=S.rnd(),kind=kind,t=t,started=tm,expires=tm+900,uploaded=0,verified=0};save(s);return s
 end
 -- Read-only assessment: report only coarse states from the exact allowlist.
 -- Never expose the original data, derived identity, or hashes to status callers.
 if method=="status" then
  local l=S.probe();local r=reg();local q=S.quarantine(l)
  local v={ok=true,supported=true,profile=S.profile,enrolled=r~=nil,offline=S.offline() and true or false,
   free=l.free,direct_pending=S.pending(),bosa_type=l.vol.bosa and l.vol.bosa.kind or "missing",ri_type=l.vol.ri and l.vol.ri.kind or "missing",bosa=l.vol.bosa~=nil,ri=l.vol.ri~=nil,quarantine=q,
   ready=false,format_valid=false,assessment=q and "quarantine" or "unverified"}
  if q then return v end
  local state,raw={},{}
  for _,t in ipairs({"bosa","ri"})do
   if not l.vol[t] then state[t]="missing"
   else
    local ok,s=pcall(S.live,l,t)
    if not ok or type(s)~="string" then state[t]="read-error"
    elseif s=="" or s==string.rep("\255",#s) or s==string.rep("\0",#s) then state[t]="empty"
    else
     local normalized,data=pcall(S.logical,s)
     if normalized then
      if data=="" or data==string.rep("\255",#data) or data==string.rep("\0",#data) then state[t]="empty"
      else state[t]="present";raw[t]=data end
     else state[t]="unknown-tail" end
    end
   end
  end
  v.bosa_state,v.ri_state=state.bosa,state.ri
  if state.bosa=="missing" or state.ri=="missing" then v.assessment="missing"
  elseif state.bosa=="read-error" or state.ri=="read-error" then v.assessment="read-error"
  elseif state.bosa=="empty" or state.ri=="empty" then v.assessment="empty"
  else
   if raw.bosa and raw.ri then v.format_valid=pcall(require("luci.ponwrt_cal_format").pair,raw.bosa,raw.ri) end
   if v.format_valid and require("luci.ponwrt_cal_migration").matches(S,raw,r) then
    v.migration_verified=true
   end
   local ok,online=pcall(S.ready)
   v.ready=ok and online==true and not v.offline
   v.assessment=v.ready and "online" or v.format_valid and "plausible" or "unverified"
  end
  return v
 end
 ck(S.dir(S.TMP,true),"unsafe_dir")
 if method=="backup" then
  ck(a.ack=="EXPORT-MY-PRIVATE-BACKUP","confirm")
  local l=S.probe();local b,r=S.live(l,"bosa"),S.live(l,"ri")
  local rb=string.format("PONWRT-RAW-BEFORE-V1\nprofile=%s\nbosa_bytes=%d\nri_bytes=%d\n(-1=absent,0=empty)\n\n",S.profile,b and #b or -1,r and #r or -1)..(b or "")..(r or "")
  S.put(D.."rollback",rb);local s=signin("raw","");return{ok=true,token=s.token,bytes=#rb,sha256=S.sha(D.."rollback")}
 end
 if method=="register" then
  ck(a.ack=="MY-OWN-ONLINE-ONU","confirm");local l=S.probe();ck(not S.quarantine(l),"needs_recovery");ck(S.ready(),"not_verified_online")
  local b,r=S.logical(S.live(l,"bosa")),S.logical(S.live(l,"ri"));require("luci.ponwrt_cal_format").pair(b,r);S.put(D.."original-bosa",b);S.put(D.."original-ri",r)
  local nr={profile=S.profile,v=1,bosa=S.sha(D.."original-bosa"),ri=S.sha(D.."original-ri")};local old=reg()
  ck(not old or old.bosa==nr.bosa and old.ri==nr.ri,"enrollment_mismatch")
  if not old then S.dir(S.REG,true);S.put(R,J.stringify(nr));ck(reg().ri==nr.ri and reg().bosa==nr.bosa,"registry") end
  local s=signin("export","");return{ok=true,token=s.token,bosa=nr.bosa,ri=nr.ri,size=SZ}
 end
 if method=="start" then
  local t=target(a.target);local r=ck(reg(),"not_enrolled");local o=t=="bosa" and "ri" or "bosa";local l=S.probe()
  ck(not S.quarantine(l) and l.free>=3,"needs_recovery")
  local other=ck(S.live(l,o),"companion");S.put(D.."companion",other);S.put(D.."companion-logical",S.logical(other));ck(S.sha(D.."companion-logical")==r[o],"companion")
  local before=S.live(l,t);S.put(D.."before",before or "")
  S.put(D.."before-logical",S.logical(before) or "");ck(not before or S.sha(D.."before-logical")~=r[t],"already_original")
  local rb="PONWRT-PREWRITE-V1\nprofile="..S.profile.."\ntarget="..t.."\nbefore_present="..(before and "yes" or "no").."\nbefore_bytes="..#(before or "").."\ncompanion="..o.."\ncompanion_bytes="..#other.."\n\n"..(before or "")..other
  S.put(D.."rollback",rb);S.put(D.."input","")
  local s=signin("restore",t);s.present=before~=nil;s.rb=#rb;s.rbhash=S.sha(D.."rollback");save(s)
  return{ok=true,token=s.token,target=t,expected=r[t],rollback_bytes=#rb,rollback_sha256=s.rbhash,profile=S.profile}
 end
 local s=session()
 if method=="download" then
  local k;if s.kind=="export" then k="original-"..target(a.which) elseif (s.kind=="restore" or s.kind=="raw") and a.which=="rollback" then k="rollback" else error("session_kind",0) end
  local buf=S.get(D..k,S.MAX);local pos=a.offset;ck(type(pos)=="number" and pos>=0 and pos==math.floor(pos) and pos<#buf and pos%CS==0,"offset");return{ok=true,hex=hex(buf:sub(pos+1,pos+CS)),bytes=#buf}
 end
 ck(s.kind=="restore","session_kind")
 if method=="chunk" then
  local data=unhex(a.hex);local pos=a.offset;local verify=a.which=="verify-rollback"
  ck(verify or a.which=="source","target");local total=verify and s.rb or SZ;local synced=verify and s.verified or s.uploaded
  ck(type(pos)=="number" and pos==synced and #data==math.min(CS,total-pos),"offset")
  if verify then
   ck(S.get(D.."rollback",S.MAX):sub(pos+1,pos+#data)==data,"rollback_mismatch");s.verified=s.verified+#data
  else
   local input=S.get(D.."input",SZ);ck(#input==pos,"offset");S.put(D.."input",input..data);s.uploaded=s.uploaded+#data
  end
  save(s);return{ok=true}
 end
 local r=ck(reg(),"not_enrolled");local t=target(s.t);local o=t=="bosa" and "ri" or "bosa"
 ck(s.uploaded==SZ and S.sha(D.."input")==r[t],"wrong_original")
 ck(s.verified==s.rb and S.sha(D.."rollback")==s.rbhash,"verify_backup")
 local l=S.probe();ck(l.free>=3 and not S.quarantine(l),"needs_recovery")
 local other=ck(S.live(l,o),"companion");ck(other==S.get(D.."companion",S.CAP),"companion");S.put(D.."companion-logical",S.logical(other));ck(S.sha(D.."companion-logical")==r[o],"companion")
 local before=S.live(l,t);ck((before~=nil)==s.present and (before or "")==S.get(D.."before",S.CAP),"stale")
 ck(S.offline(),"pon_online");local payload=S.get(D.."input",SZ);ck(#payload==SZ,"wrong_original")
 if method=="preview" then
  s.challenge=S.rnd():sub(1,8);s.until_t=S.now()+120;save(s)
  return{ok=true,phrase="RESTORE "..t.." "..s.challenge,profile=S.profile,target=t,sha256=r[t],prior=s.present}
 end
 ck(method=="commit" and s.challenge and S.now()<s.until_t and a.phrase=="RESTORE "..t.." "..s.challenge and a.confirmed==true,"confirm")
 s.kind="consumed";save(s) -- never replay a mutating request even on an interrupted return
 ck(S.swap(l,t,payload),"ubi_operation");return{ok=true,target=t,retained=s.present}
end
return M
