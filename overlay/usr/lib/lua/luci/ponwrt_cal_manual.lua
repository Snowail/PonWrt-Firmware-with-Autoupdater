-- SPDX-License-Identifier: MIT
-- Explicit advanced recovery of ORIGINAL full raw backups from an older backup
-- workflow. No archive extraction, caller-controlled destination, field edits,
-- arbitrary-volume writes, imported trust records or counterfeit identity support.
local V=require("luci.ponwrt_cal_format");local M={};local SZ,CS=262144,8192
local function ck(v,e)if not v then error(e,0) end;return v end
local function hex(s)return(s:gsub(".",function(c)return string.format("%02x",c:byte())end))end
local function unhex(s)ck(type(s)=="string" and #s<=CS*2 and #s>0 and #s%2==0 and not s:find("[^0-9a-f]"),"chunk");return(s:gsub("..",function(x)return string.char(tonumber(x,16))end))end
function M.call(S,J,m,a,reg)
 local D=S.TMP.."/";S.dir(S.TMP,true)
 local function save(s)S.put(D.."session",J.stringify(s))end
 local function live(l)
  local cur={};for _,t in ipairs({"bosa","ri"}) do cur[t]=S.live(l,t) end;return cur
 end
 local function bytes(s)return s and #s or -1 end
 if m=="legacyStart" then
  ck(a.ack=="ORIGINAL-RAW-HIGH-RISK" and (a.target=="bosa" or a.target=="ri" or a.target=="pair"),"confirm")
  local l=S.probe();ck(not S.quarantine(l),"needs_recovery");local cur=live(l)
  local b,r=bytes(cur.bosa),bytes(cur.ri)
  local rb=string.format("PONWRT-RAW-BEFORE-V1\nprofile=%s\nbosa_bytes=%d\nri_bytes=%d\n(-1=absent,0=empty)\n\n",S.profile,b,r)..(cur.bosa or "")..(cur.ri or "")
  local s={kind="legacy",token=S.rnd(),t=a.target,started=S.now(),b=b,r=r,rb=#rb,uploaded_bosa=0,uploaded_ri=0,verified=0}
  for _,t in ipairs({"bosa","ri"}) do S.put(D.."legacy-"..t,"");S.put(D.."before-"..t,cur[t] or "") end
  S.put(D.."rollback",rb);s.rbhash=S.sha(D.."rollback");save(s)
  return {ok=true,token=s.token,target=s.t,rollback_bytes=s.rb,rollback_sha256=s.rbhash,before_bosa=b,before_ri=r}
 end
 local s=J.parse(S.get(D.."session",2048));ck(s and s.kind=="legacy" and a.token==s.token and type(a.token)=="string" and #a.token==32 and S.now()>=s.started and S.now()<s.started+900,"expired")
 if m=="legacyDownload" then
  local n=a.offset;ck(type(n)=="number" and n>=0 and n<s.rb and n%CS==0,"offset")
  local b=S.get(D.."rollback",S.MAX);return{ok=true,bytes=#b,hex=hex(b:sub(n+1,n+CS))}
 end
 if m=="legacyChunk" then
  ck(not s.challenge,"confirm");local w=a.which;ck(w=="bosa" or w=="ri" or w=="verify-rollback","target")
  local v=w=="verify-rollback";local n=v and s.verified or s["uploaded_"..w];local total=v and s.rb or SZ;local d=unhex(a.hex)
  ck(a.offset==n and #d==math.min(CS,total-n),"offset")
  if v then ck(S.get(D.."rollback",S.MAX):sub(n+1,n+#d)==d,"rollback_mismatch");s.verified=n+#d
  else local p=D.."legacy-"..w;local old=S.get(p,SZ);ck(#old==n,"offset");S.put(p,old..d);s["uploaded_"..w]=n+#d end
  save(s);return{ok=true}
 end
 ck(s.uploaded_bosa==SZ and s.uploaded_ri==SZ,"full_pair");ck(s.verified==s.rb and S.sha(D.."rollback")==s.rbhash,"verify_backup")
 local l=S.probe();ck(not S.quarantine(l),"needs_recovery");ck(S.offline(),"pon_online")
 local before=live(l);ck(bytes(before.bosa)==s.b and bytes(before.ri)==s.r,"stale")
 local src,hashes={},{};local names={};local enrolled=reg()
 for _,t in ipairs({"bosa","ri"}) do
  ck((before[t] or "")==S.get(D.."before-"..t,S.CAP),"stale")
  src[t]=S.get(D.."legacy-"..t,SZ);hashes[t]=S.sha(D.."legacy-"..t)
  if enrolled then ck(enrolled[t]==hashes[t],"enrollment_mismatch") end
  if s.t==t or s.t=="pair" then if src[t]~=S.logical(before[t]) then names[#names+1]=t end
  else ck(before[t] and S.logical(before[t])==src[t],"companion") end
 end
 ck(#names>0,"already_original")
 local direct=l.free<#names*3
 if direct then ck(S.direct_eligible(l,names),"needs_recovery");ck(a.direct==true,"direct_confirm") end
 local prefix=direct and "DIRECT RESTORE MD " or "RESTORE MD "
 local id=V.pair(src.bosa,src.ri)
 -- If a valid previous RI exists, it is an additional consistency check, NOT
 -- a source of suggested physical-label answers. Never replace another working identity.
 local has,old=pcall(V.ri,S.logical(before.ri));if has then ck(old.sn==id.sn and old.mac==id.mac,"live_identity_differs") end
 if m=="legacyPreview" then
  local sn,mac=V.labels(a.serial,a.mac)
  ck(a.model=="XG-040G-MD" and a.confirmed==true and sn==id.sn and mac==id.mac,"label_mismatch")
  s.challenge=S.rnd():sub(1,8);s.until_t=S.now()+120;s.hb=hashes.bosa;s.hr=hashes.ri;s.names=table.concat(names,"+");s.direct=direct;save(s)
  return{ok=true,phrase=prefix..s.names.." "..s.challenge,direct=direct,changes=s.names,masked_sn=id.sn:sub(1,4).."…"..id.sn:sub(-4),masked_mac="…"..id.mac:sub(-4),bosa=s.hb,ri=s.hr}
 end
 ck(m=="legacyCommit" and s.challenge and s.hb==hashes.bosa and s.hr==hashes.ri and S.now()<s.until_t and s.names==table.concat(names,"+") and a.confirmed==true and s.direct==direct and a.phrase==prefix..s.names.." "..s.challenge,"confirm")
 s.kind="consumed";save(s);if direct then ck(S.direct(l,names,src,before),"ubi_operation") else ck(S.swap_many(l,names,src,before),"ubi_operation") end
 return{ok=true,changes=s.names,direct=direct}
end
return M
