-- SPDX-License-Identifier: MIT
-- Hardware boundary for the STANDARD Nokia XG-040G-MD UBI only. No runtime
-- environment-variable, filename, command or raw MTD override.
local F=require("nixio.fs")
local J=require("luci.jsonc")
local M={N=262144,profile="nokia_xg-040g-md-ubi"}
local SYS,TMP,REG="/sys/class/","/tmp/ponwrt-cal-private","/etc/ponwrt-calibration"
M.TMP=TMP; M.REG=REG; M.CAP=380928; M.MAX=2*M.CAP+512
local JOURNAL=REG.."/direct-pending.json"
local function ck(v,e) if not v then error(e,0) end return v end
M.ck=ck
local function read(p,lim)
 local f=io.open(p,"rb"); if not f then return nil end
 local b,err=f:read(lim+1); f:close();if err then return nil end;b=b or ""
 return #b<=lim and b or nil
end
local function line(p) local x=read(p,128); return x and x:gsub("[\r\n]+$","") end
local function entries(p) local t={}; for x in F.dir(p) do t[#t+1]=x end; return t end
function M.now() return tonumber((read("/proc/uptime",128) or ""):match("^([0-9.]+)")) or error("clock",0) end
function M.rnd() local f=ck(io.open("/dev/urandom","rb"),"entropy"); local s=f:read(16); f:close();ck(s and #s==16,"entropy");return (s:gsub(".",function(c)return string.format("%02x",c:byte()) end)) end
function M.dir(p,create)
 local st,er=F.lstat(p); if not st and er==2 and create then ck(F.mkdir(p,"700"),"mkdir"); st=F.lstat(p) end
 if not st and er==2 then return false end
 ck(st and st.type=="dir" and st.uid==0 and st.modedec==700,"unsafe_dir");return true
end
function M.get(p,max,optional)
 local st,er=F.lstat(p)
 if not st and optional and er==2 then return nil end
 ck(st and st.type=="reg" and st.uid==0 and st.nlink==1 and st.modedec==600 and st.size<=max,"unsafe_file")
 local s=read(p,max);ck(s and #s==st.size,"short_read");return s
end
function M.put(p,s) -- parent directory private; callers supply only internal names
 local tmp=p..".next"; if F.lstat(tmp) then M.get(tmp,1100000); ck(F.unlink(tmp),"cleanup") end
 local f=ck(io.open(tmp,"wb"),"create");ck(f:write(s),"save");ck(f:close(),"save");ck(F.rename(tmp,p),"save")
end
function M.sha(p)
 -- Internal fixed filename under mode-0700 directories, never from an RPC argument.
 ck(p:match("^/tmp/ponwrt%-cal%-private/[a-z0-9.%-]+$"),"internal_path")
 local f=ck(io.popen("/usr/bin/sha256sum "..p,"r"),"hash");local h=(f:read("*l") or ""):match("^([0-9a-f]+) ");f:close();ck(h and #h==64,"hash");return h
end
local function ver(s,k) local out,n=nil,0;for l in (s.."\n"):gmatch("([^\n]*)\n") do local v=l:match("^"..k.."=(.+)$"); if v then out=v;n=n+1 end end;return n==1 and out or nil end
local function devnode(name)
 ck(name:match("^ubi%d+$") or name:match("^ubi%d+_%d+$"),"layout")
 local st=F.lstat("/dev/"..name);ck(st and st.type=="chr" and st.uid==0,"device_node")
 local dev=line(SYS.."ubi/"..name.."/dev") or ""
 local ma,mi=dev:match("^(%d+):(%d+)$");ma,mi=tonumber(ma),tonumber(mi)
 -- The allowlisted layout uses small UBI minors; reject exotic encodings.
 ck(ma and ma>0 and ma<=4095 and mi and mi<=255 and st.rdev==ma*256+mi,"device_node")
 return "/dev/"..name
end
local function unique(list,code) ck(#list==1,code);return list[1] end
function M.probe()
 local board="nokia,xg-040g-md-ubi";local dt="/proc/device-tree/"
 ck(line("/tmp/sysinfo/board_name")==board and not F.stat(dt.."variant"),"unsupported")
 ck(read(dt.."compatible",160)==board.."\0airoha,an7581\0airoha,en7581\0","unsupported")
 local v=ck(read("/etc/ponwrt-version",1024),"unsupported");ck(ver(v,"target")=="an7581" and ver(v,"device")==M.profile,"unsupported")
 local b=J.parse(read("/etc/board.json",131072) or "");ck(b and b.model and b.model.id==board and b.pon_data and not b.pon_data.factory,"layout")
 for _,k in ipairs({"bosa","ri"}) do local d=b.pon_data[k];ck(d and d.type=="ubi" and d.parent=="ubi" and d.size==M.N,"layout") end
 local mtd={};for _,n in ipairs(entries(SYS.."mtd")) do if n:match("^mtd%d+$") and line(SYS.."mtd/"..n.."/name")=="ubi" then mtd[#mtd+1]=n end end
 local m=unique(mtd,"layout");local mp=SYS.."mtd/"..m.."/"
 ck(line(mp.."size")=="268304384" and line(mp.."type")=="nand" and line(mp.."erasesize")=="131072","layout")
 local ub={};local lst=entries(SYS.."ubi")
 for _,n in ipairs(lst) do if n:match("^ubi%d+$") and line(SYS.."ubi/"..n.."/mtd_num")==m:sub(4) then ub[#ub+1]=n end end
 local u=unique(ub,"layout");devnode(u)
 local l={u=u,vol={},free=tonumber(line(SYS.."ubi/"..u.."/avail_eraseblocks"))}
 ck(l.free and l.free>=0 and line(SYS.."ubi/"..u.."/ro_mode")=="0","readonly")
 for _,n in ipairs(lst) do
  if n:match("^"..u.."_%d+$") then
   local p=SYS.."ubi/"..n.."/";local k=line(p.."name")
   if k=="bosa" or k=="ri" or k=="pwcal-stage" or k=="pwcal-new-bosa" or k=="pwcal-new-ri" or k=="pwcal-old-bosa" or k=="pwcal-old-ri" then
    ck(not l.vol[k],"ambiguous")
    local kind=line(p.."type")
    ck((kind=="static" or kind=="dynamic") and line(p.."usable_eb_size")=="126976" and line(p.."reserved_ebs")=="3","volume_layout")
    local bytes=tonumber(line(p.."data_bytes"))
    ck(bytes and (kind=="dynamic" and bytes==M.CAP or kind=="static" and bytes>=0 and bytes<=M.N),"volume_length")
    l.vol[k]={id=n,path=devnode(n),bytes=bytes,kind=kind,healthy=line(p.."corrupted")=="0" and line(p.."upd_marker")=="0"}
   end
  end
 end
 return l
end
function M.live(l,t)
 local v=l.vol[t];if not v then return nil end
 ck(v.healthy and (v.bytes==M.CAP or v.bytes==M.N or v.bytes==0),"volume_unhealthy")
 local a=read(v.path,M.CAP);local b=read(v.path,M.CAP)
 ck(a and b and #a==v.bytes and a==b,"readback");return a
end
-- Dynamic UBI data_bytes = capacity, not the length of the original image.
function M.logical(s)
 if s and #s==M.CAP then
  ck(s:sub(M.N+1)==string.rep("\255",M.CAP-M.N),"unexpected_tail")
  return s:sub(1,M.N)
 end
 return s
end
function M.expected(kind,s)
 return kind=="dynamic" and s..string.rep("\255",M.CAP-#s) or s
end
function M.pending()
 local st,er=F.lstat(JOURNAL);return st~=nil or er~=2
end
function M.quarantine(l)
 if M.pending() then return true end
 for _,k in ipairs({"pwcal-stage","pwcal-new-bosa","pwcal-new-ri","pwcal-old-bosa","pwcal-old-ri"}) do if l.vol[k] then return true end end; return false
end
function M.ready()
 local f=io.popen("/usr/bin/timeout 4 /usr/sbin/ponctl --device pon0 status --json 2>/dev/null","r")
 if not f then return false end;local v=f:read(32769) or "";f:close();if #v>32768 then return false end
 local d=J.parse(v);return d and d.frontend and d.frontend.calibration=="ready" and d.datapath and d.datapath.service_ready==true and d.registration and (d.registration.onu_state=="O5" or d.registration.mpcp_state=="registered")
end
function M.offline()
 local f=line(SYS.."net/pon0/flags");local n=f and tonumber(f:match("^0x([0-9a-fA-F]+)$") or "",16)
 return n and n%2==0 and line(SYS.."net/pon0/operstate")=="down"
end
local function run(s) ck(os.execute(s.." >/dev/null 2>&1")==0,"ubi_operation") end
local function same(a,b) return a==nil and b==nil or a and b and a.id==b.id and a.kind==b.kind end
local function stagekind(l,t) return l.vol[t] and l.vol[t].kind or "static" end
local function empty(l,k)
 local v=l.vol[k];return v and v.healthy and (v.kind=="static" and v.bytes==0 or v.kind=="dynamic" and v.bytes==M.CAP and M.live(l,k)==string.rep("\255",M.CAP))
end
-- Preferred operation: allocate a fresh stage, write and reread it, then
-- atomically rename in ONE UBI_IOCRNVOL. Never update/delete the live volume.
function M.swap(l,t,payload)
 ck(t=="bosa" or t=="ri","target");ck(l.free>=3 and not l.vol["pwcal-stage"] and not l.vol["pwcal-old-"..t],"needs_recovery")
 ck(M.offline(),"pon_online")
 local kind=stagekind(l,t)
 run("/usr/sbin/ubimkvol /dev/"..l.u.." -N pwcal-stage -s 262144 -t "..kind)
 local n=M.probe();ck(n.u==l.u and n.vol["pwcal-stage"] and n.vol["pwcal-stage"].kind==kind and empty(n,"pwcal-stage"),"stage")
 run("/usr/sbin/ubiupdatevol "..n.vol["pwcal-stage"].path.." "..TMP.."/input")
 n=M.probe();ck(M.live(n,"pwcal-stage")==M.expected(kind,payload),"stage_readback")
 if l.vol[t] then ck(n.vol[t] and n.vol[t].id==l.vol[t].id and M.live(n,t)==M.get(TMP.."/before",M.CAP),"stale") else ck(not n.vol[t],"stale") end
 local other=t=="bosa" and "ri" or "bosa";ck(M.live(n,other)==M.get(TMP.."/companion",M.CAP),"stale")
 ck(M.offline(),"pon_online")
 local arg=l.vol[t] and (" "..t.." pwcal-old-"..t) or ""
 run("/usr/sbin/ubirename /dev/"..l.u..arg.." pwcal-stage "..t)
 local z=M.probe();ck(z.vol[t] and z.vol[t].id==n.vol["pwcal-stage"].id and M.live(z,t)==M.expected(kind,payload),"postcheck")
 if l.vol[t] then ck(z.vol["pwcal-old-"..t] and z.vol["pwcal-old-"..t].id==l.vol[t].id and M.live(z,"pwcal-old-"..t)==M.get(TMP.."/before",M.CAP),"postcheck") end
 return true
end
-- Advanced legacy bootstrap: every changed target is staged and reread; one
-- UBI rename transaction for the whole set. Existing unrelated volumes are
-- neither resized nor deleted. Caller TRULY filters unchanged targets.
function M.swap_many(l,names,src,before)
 ck(#names>0 and #names<=2 and not M.quarantine(l) and l.free>=3*#names,"needs_recovery")
 local args,stageids,seen={},{},{}
 ck(M.offline(),"pon_online")
 for _,t in ipairs(names) do
  ck((t=="bosa" or t=="ri") and not seen[t] and #src[t]==M.N,"target");seen[t]=true
  local stage="pwcal-new-"..t;local kind=stagekind(l,t)
  run("/usr/sbin/ubimkvol /dev/"..l.u.." -N "..stage.." -s 262144 -t "..kind)
  local n=M.probe();ck(n.u==l.u and n.vol[stage] and n.vol[stage].kind==kind and empty(n,stage),"stage")
  stageids[t]=n.vol[stage].id
  run("/usr/sbin/ubiupdatevol "..n.vol[stage].path.." "..TMP.."/legacy-"..t)
  n=M.probe();ck(M.live(n,stage)==M.expected(stagekind(l,t),src[t]),"stage_readback")
  if l.vol[t] then args[#args+1]=t.." pwcal-old-"..t end
  args[#args+1]=stage.." "..t
 end
 local n=M.probe();ck(n.u==l.u and M.offline(),"stale")
 for _,t in ipairs({"bosa","ri"}) do
  ck((not l.vol[t] and not n.vol[t]) or (l.vol[t] and n.vol[t] and l.vol[t].id==n.vol[t].id),"stale")
  ck(M.live(n,t)==before[t] and not n.vol["pwcal-old-"..t],"stale")
  local stage="pwcal-new-"..t
  if seen[t] then ck(n.vol[stage].id==stageids[t] and M.live(n,stage)==M.expected(stagekind(l,t),src[t]),"stage_readback") end
 end
 run("/usr/sbin/ubirename /dev/"..l.u.." "..table.concat(args," "))
 n=M.probe()
 for _,t in ipairs({"bosa","ri"}) do
  if seen[t] then
   ck(n.vol[t] and n.vol[t].id==stageids[t] and M.live(n,t)==M.expected(stagekind(l,t),src[t]),"postcheck")
   if l.vol[t] then ck(n.vol["pwcal-old-"..t] and n.vol["pwcal-old-"..t].id==l.vol[t].id and M.live(n,"pwcal-old-"..t)==before[t],"postcheck") end
  else ck(M.live(n,t)==before[t],"postcheck") end
 end
 return true
end
-- Advanced already-existing dynamic volume only: when no staging space.
-- Journal survives a reboot; never imply rollback or clear on a partial/error.
function M.direct_eligible(l,names)
 if l.free>=#names*3 or #names<1 or #names>2 or M.quarantine(l) then return false end
 local seen={}
 for _,t in ipairs(names) do
  local v=l.vol[t]
  if (t~="bosa" and t~="ri") or seen[t] or not v or v.kind~="dynamic" or not v.healthy or v.bytes~=M.CAP then return false end
  seen[t]=true
 end
 return true
end
function M.direct(l,names,src,before)
 ck(M.direct_eligible(l,names),"needs_recovery")
 local expected={bosa=before.bosa,ri=before.ri}
 local function checked()
  local n=M.probe();ck(n.u==l.u and M.offline(),"stale")
  for _,t in ipairs({"bosa","ri"}) do
   ck(same(l.vol[t],n.vol[t]) and M.live(n,t)==expected[t],"stale")
  end
  return n
 end
 checked()
 for _,t in ipairs(names) do
  ck(type(src[t])=="string" and #src[t]==M.N and M.logical(before[t]),"wrong_original")
  ck(M.get(TMP.."/legacy-"..t,M.N)==src[t],"stale")
 end
 M.dir(REG,true);ck(not M.pending(),"needs_recovery")
 M.put(JOURNAL,J.stringify({profile=M.profile,targets=table.concat(names,"+"),warning="direct interrupted; use off-device backup and verified recovery"}))
 local ok=pcall(function()
 run("/bin/sync") -- persist the interruption flag before any flash mutation
 for _,t in ipairs(names) do
  local n=checked()
  run("/usr/sbin/ubiupdatevol "..n.vol[t].path.." "..TMP.."/legacy-"..t)
  expected[t]=M.expected("dynamic",src[t])
  checked() -- full capacity including erased tail, both volumes, immediate readback
 end
 checked()
 ck(F.unlink(JOURNAL),"postcheck")
 run("/bin/sync")
 end)
 ck(ok,"direct_interrupted")
 return true
end
return M
