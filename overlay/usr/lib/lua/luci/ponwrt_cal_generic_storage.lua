-- SPDX-License-Identifier: MIT
local F=require("nixio.fs")
local J=require("luci.jsonc")
local P=require("luci.ponwrt_cal_models")
local S=require("luci.ponwrt_cal_storage")
local M={};local SYS="/sys/class/"
local function ck(v,e) if not v then error(e,0) end;return v end
local function read(p,n)
 local f=io.open(p,"rb");if not f then return nil end
 local b,e=f:read(n+1);f:close();if e then return nil end;b=b or "";return #b<=n and b or nil
end
local function line(p,n) local s=read(p,n or 128);return s and s:gsub("[\r\n]+$","")end
local function entries(p)local t={};for n in F.dir(p)do t[#t+1]=n end;return t end
local function unique(t)ck(#t==1,"layout");return t[1]end
local function ver(s,k)local r,n=nil,0;for l in (s.."\n"):gmatch("([^\n]*)\n")do local x=l:match("^"..k.."=(.+)$");if x then r=x;n=n+1 end end;return n==1 and r or nil end
local function node(n,kind,ro)
 ck((kind=="ubi" and (n:match("^ubi%d+$") or n:match("^ubi%d+_%d+$"))) or (kind=="mtd" and n:match("^mtd%d+$")),"layout")
 local p="/dev/"..n..(ro and "ro" or "")
 local f=F.lstat(p);local d=line(SYS..kind.."/"..n.."/dev") or ""
 local a,b=d:match("^(%d+):(%d+)$");a,b=tonumber(a),tonumber(b)
 ck(f and f.type=="chr" and f.uid==0 and a and a>0 and a<=4095 and b and b>=0 and b<=254 and f.rdev==a*256+b+(ro and 1 or 0),"device_node")
 return p
end
local function mtd(name,size,offset)
 local t={};for _,n in ipairs(entries(SYS.."mtd")) do if n:match("^mtd%d+$") and line(SYS.."mtd/"..n.."/name")==name then t[#t+1]=n end end
 local n=unique(t);local p=SYS.."mtd/"..n.."/";local bytes=tonumber(line(p.."size"))
 ck(line(p.."type")=="nand" and line(p.."erasesize")=="131072" and tonumber(line(p.."offset"))==offset and bytes,"layout")
 if size>0 then ck(bytes==size,"layout")
 else ck(bytes==128*1024*1024-offset or bytes==256*1024*1024-offset or bytes==512*1024*1024-offset,"layout") end
 return n,p
end
function M.profile()
 local v=ck(read("/etc/ponwrt-version",1024),"unsupported")
 local p=ck(P.models[ver(v,"device")],"unsupported");ck(ver(v,"target")==p.soc,"unsupported");return p
end
function M.probe()
 local p=M.profile();local dt="/proc/device-tree/"
 ck(line("/tmp/sysinfo/board_name")==p.board and read(dt.."compatible",160)==p.compat and read(dt.."model",160)==p.model.."\0","unsupported")
 ck((p.variant and read(dt.."variant",80)==p.variant.."\0") or (not p.variant and not F.stat(dt.."variant")),"unsupported")
 local b=J.parse(read("/etc/board.json",131072) or "")
 ck(b and b.model and b.model.id==p.board and b.pon_data,"layout")
 local allowed={};for _,n in ipairs(p.targets)do allowed[n]=true;local d=b.pon_data[n];ck(d and d.type==p.storage and d.size==p.size and (p.storage~="ubi" or d.parent=="ubi"),"layout")end
 for k in pairs(b.pon_data)do ck(allowed[k],"layout")end
 local l={p=p,vol={},free=0,ro=true,pending=S.pending(),quarantine=S.pending()}
 if p.storage=="mtd" then
  for _,n in ipairs(p.targets) do
   local m,mp=mtd(n,p.size,n=="bosa" and 0x51c0000 or 0x5200000)
   -- NAND ECC/bad-block failures cannot be mistaken for complete raw originals.
   ck(line(mp.."bad_blocks")=="0","volume_unhealthy")
   l.vol[n]={id=m,path=node(m,"mtd",true),kind="mtd",bytes=p.size,cap=p.size,healthy=true}
  end
  return l
 end
 local m,mp=mtd("ubi",p.parent,0x20000);local t={};local lst=entries(SYS.."ubi")
 for _,n in ipairs(lst)do if n:match("^ubi%d+$") and line(SYS.."ubi/"..n.."/mtd_num")==m:sub(4) then t[#t+1]=n end end
 local u=unique(t);node(u,"ubi");l.u=u
 local up=SYS.."ubi/"..u.."/";local mode=line(up.."ro_mode")
 ck(mode=="0" or mode=="1","layout");l.ro=mode=="1";l.free=tonumber(line(up.."avail_eraseblocks"))
 local leb=tonumber(line(up.."eraseblock_size"));ck(l.free and l.free>=0 and (leb==126976 or leb==122880),"volume_layout")
 l.leb=leb;l.reserve=math.ceil(p.size/leb);l.cap=l.reserve*leb
 local names={};for _,n in ipairs(p.targets)do names[n]=true;names["pwcal-new-"..n]=true;names["pwcal-old-"..n]=true end;names["pwcal-stage"]=true
 for _,n in ipairs(lst)do if n:match("^"..u.."_%d+$")then
  local path=SYS.."ubi/"..n.."/";local k=line(path.."name")
  if names[k] then
   ck(not l.vol[k],"ambiguous")
   local kind=line(path.."type");local sz=tonumber(line(path.."data_bytes"))
   ck((kind=="static" or kind=="dynamic") and tonumber(line(path.."usable_eb_size"))==leb and tonumber(line(path.."reserved_ebs"))==l.reserve,"volume_layout")
   ck(sz and ((kind=="dynamic" and sz==l.cap) or (kind=="static" and (sz==0 or sz==p.size or sz==l.cap))),"volume_length")
   l.vol[k]={id=n,path=node(n,"ubi"),kind=kind,bytes=sz,cap=l.cap,healthy=line(path.."corrupted")=="0" and line(path.."upd_marker")=="0"}
   if not allowed[k] then l.quarantine=true end
  end
 end end
 return l
end
function M.live(l,n)
 local v=l.vol[n];if not v then return nil end
 ck(v.healthy,"volume_unhealthy");local a,b=read(v.path,v.cap),read(v.path,v.cap)
 ck(a and b and #a==v.bytes and a==b,"readback");return a
end
function M.logical(l,s)
 if s==nil or s=="" then return s end
 if #s==l.p.size then return s end
 ck(l.p.storage=="ubi" and #s==l.cap and s:sub(l.p.size+1)==string.rep("\255",l.cap-l.p.size),"unexpected_tail")
 return s:sub(1,l.p.size)
end
local function expected(l,kind,s)return kind=="dynamic" and s..string.rep("\255",l.cap-#s) or s end
local function same(a,b)return (not a and not b) or (a and b and a.id==b.id and a.kind==b.kind and a.bytes==b.bytes)end
local function run(s)ck(os.execute(s.." >/dev/null 2>&1")==0,"ubi_operation")end
local function checked(l,before)
 local n=M.probe();ck(n.p.profile==l.p.profile and n.u==l.u and not n.ro and S.offline(),"stale")
 for _,t in ipairs(l.p.targets)do ck(same(l.vol[t],n.vol[t]) and M.live(n,t)==before[t],"stale")end
 return n
end
function M.mode(l,changes)
 if l.p.storage~="ubi" or l.ro or l.quarantine or #changes==0 then return nil end
 if l.free>=l.reserve*#changes then return "atomic" end
 for _,t in ipairs(changes)do local v=l.vol[t];if not v or v.kind~="dynamic" or not v.healthy or v.bytes~=l.cap then return nil end end
 return "direct"
end
function M.restore(l,changes,payload,before,mode)
 ck(mode==M.mode(l,changes) and (mode=="atomic" or mode=="direct") and S.offline(),"needs_recovery")
 local d=S.TMP.."/";checked(l,before)
 if mode=="atomic" then
  local args,es,changed={},{},{}
  for _,t in ipairs(changes)do
   ck(t=="factory" or t=="bosa" or t=="ri","target")
   local name="pwcal-new-"..t;local kind=l.vol[t] and l.vol[t].kind or "static"
   run("/usr/sbin/ubimkvol /dev/"..l.u.." -N "..name.." -s "..l.p.size.." -t "..kind)
   local n=checked(l,before);local v=ck(n.vol[name],"stage");ck(v.kind==kind and v.healthy,"stage")
   run("/usr/sbin/ubiupdatevol "..v.path.." "..d.."model-source-"..t)
   n=checked(l,before);ck(M.live(n,name)==expected(l,kind,payload[t]),"stage_readback");es[t]=n.vol[name].id;changed[t]=true
   if l.vol[t] then args[#args+1]=t.." pwcal-old-"..t end;args[#args+1]=name.." "..t
  end
  local n=checked(l,before)
  for _,t in ipairs(changes)do local v=n.vol["pwcal-new-"..t];ck(v and v.id==es[t] and M.live(n,"pwcal-new-"..t)==expected(l,v.kind,payload[t]) and not n.vol["pwcal-old-"..t],"stale")end
  run("/usr/sbin/ubirename /dev/"..l.u.." "..table.concat(args," "))
  n=M.probe()
  for _,t in ipairs(l.p.targets)do
   if changed[t] then ck(n.vol[t] and n.vol[t].id==es[t] and M.live(n,t)==expected(l,n.vol[t].kind,payload[t]),"postcheck")
    if l.vol[t] then ck(n.vol["pwcal-old-"..t] and n.vol["pwcal-old-"..t].id==l.vol[t].id and M.live(n,"pwcal-old-"..t)==before[t],"postcheck")end
   else ck(M.live(n,t)==before[t],"postcheck")end
  end
 else
  S.dir(S.REG,true);ck(not S.pending(),"needs_recovery")
  local journal=S.REG.."/direct-pending.json";S.put(journal,J.stringify({profile=l.p.profile,targets=table.concat(changes,"+"),warning="direct interrupted; inspect offline"}))
  local ok=pcall(function()
   run("/bin/sync")
   for _,t in ipairs(changes)do
    local n=checked(l,before);run("/usr/sbin/ubiupdatevol "..n.vol[t].path.." "..d.."model-source-"..t)
    before[t]=expected(l,"dynamic",payload[t]);checked(l,before)
   end
   checked(l,before);ck(F.unlink(journal),"postcheck");run("/bin/sync")
  end)
  ck(ok,"direct_interrupted")
 end
 return true
end
return M
