-- SPDX-License-Identifier: MIT
-- Other exact native models: fixed target list, complete original files only.
local P=require("luci.ponwrt_cal_models")
local G=require("luci.ponwrt_cal_generic_storage")
local S=require("luci.ponwrt_cal_storage")
local V=require("luci.ponwrt_cal_format")
local J=require("luci.jsonc")
local M={}
local CS=8192
local D=S.TMP.."/"
local function ck(v,e)if not v then error(e,0) end;return v end
local function hex(s)return(s:gsub(".",function(c)return string.format("%02x",c:byte())end))end
local function unhex(s)ck(type(s)=="string" and #s<=CS*2 and #s>0 and #s%2==0 and not s:find("[^0-9a-f]"),"chunk");return(s:gsub("..",function(x)return string.char(tonumber(x,16))end))end
local function bytes(s)return s and #s or -1 end
local function names(p,n)for _,t in ipairs(p.targets)do if t==n then return true end end;return false end
local function save(s)S.put(D.."model-session",J.stringify(s))end
local function max(l)return 2*(l.cap or l.p.size)+2048 end
local function before(l,s)
 local b={};for _,t in ipairs(l.p.targets)do
  b[t]=G.live(l,t);ck(bytes(b[t])==s.before[t] and (b[t] or "")==S.get(D.."model-before-"..t,l.cap or l.p.size),"stale")
 end;return b
end
local function session(l,a)
 local x=J.parse(S.get(D.."model-session",4096))
 ck(x and x.profile==l.p.profile and x.token==a.token and type(a.token)=="string" and #a.token==32 and S.now()>=x.started and S.now()<x.started+1200,"expired");return x
end
function M.status()
 local l=G.probe();local p=l.p;local data={}
 for _,n in ipairs(p.targets)do local v=l.vol[n];data[#data+1]={name=n,bytes=v and v.bytes or -1,cap=l.cap or p.size,kind=v and v.kind or "missing",healthy=v and v.healthy or not v,size=p.size}end
 return {ok=true,generic=true,supported=true,profile=p.profile,model=p.model,variant=p.variant,storage=p.storage,volumes=data,free=l.free,reserve=l.reserve or 0,offline=S.offline() and true or false,ready=(function()local ok,v=pcall(S.ready);return ok and v==true end)(),quarantine=l.quarantine,readonly=l.ro,restoreAllowed=p.storage=="ubi" and not l.ro and not l.quarantine}
end
function M.call(method,a)
 local l=G.probe();local p=l.p
 ck(p.profile~=S.profile,"unsupported")
 if method=="status"then return M.status()end
 S.dir(S.TMP,true)
 if method=="modelBackup" or method=="modelStart" then
  local restore=method=="modelStart"
  ck(a.ack==(restore and "ORIGINAL-MODEL-HIGH-RISK" or "EXPORT-MY-PRIVATE-BACKUP"),"confirm")
  if restore then ck(p.storage=="ubi" and not l.ro and not l.quarantine,"needs_recovery") end
  local s={profile=p.profile,kind=restore and "restore" or "backup",token=S.rnd(),started=S.now(),before={},uploaded={},verified=0}
  local hdr={"PONWRT-MODEL-RAW-V1","profile="..p.profile,"storage="..p.storage};local body={}
  for _,t in ipairs(p.targets)do
   local v=G.live(l,t);local n=bytes(v);s.before[t]=n;s.uploaded[t]=0
   hdr[#hdr+1]=t.."_bytes="..n;body[#body+1]=v or ""
   S.put(D.."model-before-"..t,v or "");if restore then S.put(D.."model-source-"..t,"")end
  end
  local rb=table.concat(hdr,"\n").."\n\n"..table.concat(body)
  S.put(D.."model-rollback",rb);s.rb=#rb;s.rbhash=S.sha(D.."model-rollback");save(s)
  return {ok=true,token=s.token,profile=p.profile,rollback_bytes=s.rb,rollback_sha256=s.rbhash,before=s.before}
 end
 local s=session(l,a)
 if method=="modelDownload" then
  ck(s.kind=="restore" or s.kind=="backup","session_kind")
  local t=a.which;ck(t=="rollback" or names(p,t),"target")
  local file=t=="rollback" and "model-rollback" or "model-before-"..t
  local b=S.get(D..file,max(l));local n=a.offset;ck(type(n)=="number" and n>=0 and n<#b and n%CS==0,"offset")
  return{ok=true,bytes=#b,hex=hex(b:sub(n+1,n+CS))}
 end
 ck(s.kind=="restore" and p.storage=="ubi" and not l.ro and not l.quarantine,"needs_recovery")
 if method=="modelChunk" then
  ck(not s.challenge,"confirm");local w=a.which;local verify=w=="verify-rollback";local t=not verify and w:match("^source%-([a-z]+)$")
  ck(verify or names(p,t),"target")
  local n=verify and s.verified or s.uploaded[t];local total=verify and s.rb or p.size;local d=unhex(a.hex)
  ck(a.offset==n and #d==math.min(CS,total-n),"offset")
  if verify then
   ck(S.get(D.."model-rollback",max(l)):sub(n+1,n+#d)==d,"rollback_mismatch");s.verified=n+#d
  else
   local file=D.."model-source-"..t;local old=S.get(file,p.size);ck(#old==n,"offset");S.put(file,old..d);s.uploaded[t]=n+#d
  end
  save(s);return{ok=true}
 end
 ck(method=="modelPreview" or method=="modelCommit","request")
 ck(s.verified==s.rb and S.sha(D.."model-rollback")==s.rbhash,"verify_backup")
 ck(S.offline(),"pon_online");local b=before(l,s);local src,logical,hashes,changes={},{},{},{}
 for _,t in ipairs(p.targets)do
  ck(s.uploaded[t]==p.size,"full_pair");src[t]=S.get(D.."model-source-"..t,p.size);hashes[t]=S.sha(D.."model-source-"..t)
  logical[t]=G.logical(l,b[t]);if src[t]~=logical[t] then changes[#changes+1]=t end
 end
 ck(#changes>0,"already_original")
 local id=P.validate(p,src)
 local ok,current=pcall(P.identity,p,logical)
 if ok then ck(current.sn==id.sn and current.mac==id.mac,"live_identity_differs")end
 local mode=ck(G.mode(l,changes),"needs_recovery")
 local prefix=mode=="direct" and "DIRECT RESTORE " or "RESTORE "
 local targets=table.concat(changes,"+")
 if method=="modelPreview" then
  local sn,mac=V.labels(a.serial,a.mac)
  ck(a.model==p.profile and a.confirmed==true and sn==id.sn and mac==id.mac,"label_mismatch")
  if mode=="direct"then ck(a.direct==true,"direct_confirm")end
  s.challenge=S.rnd():sub(1,8);s.until_t=S.now()+120;s.targets=targets;s.mode=mode;s.hashes=hashes;save(s)
  return {ok=true,phrase=prefix..p.profile.." "..targets.." "..s.challenge,mode=mode,changes=targets,hashes=hashes}
 end
 ck(s.challenge and S.now()<s.until_t and s.mode==mode and s.targets==targets and a.confirmed==true and a.phrase==prefix..p.profile.." "..targets.." "..s.challenge and (mode~="direct" or a.direct==true),"confirm")
 for _,t in ipairs(p.targets)do ck(s.hashes[t]==hashes[t],"wrong_original")end
 s.kind="consumed";save(s)
 ck(G.restore(l,changes,src,b,mode),"ubi_operation");return{ok=true,changes=targets,direct=mode=="direct"}
end
return M
