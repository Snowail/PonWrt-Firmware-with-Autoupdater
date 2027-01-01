-- All hardware paths simulated; actual target-native Lua, no device nodes or writes.
local root=assert(arg[1]);package.path=root.."/overlay/usr/lib/lua/?.lua;"..package.path
local J={};local seq,objects=0,{}
function J.stringify(t)seq=seq+1;local id="object:"..seq;objects[id]=t;return id end
function J.parse(s)return objects[s]end
local F={};package.preload["nixio.fs"]=function()return F end;package.preload["luci.jsonc"]=function()return J end
local S=require("luci.ponwrt_cal_storage")
local P=require("luci.ponwrt_cal_models")
local G=require("luci.ponwrt_cal_generic_storage")
local M=require("luci.ponwrt_cal_generic")
local SYS,DT="/sys/class/","/proc/device-tree/"
local files,st,sys,vol,model,free,cap,reserve,offline,calls,fail
local realopen=io.open
local function ck(x,msg) assert(x,msg)end
local function eq(x,y) assert(x==y,tostring(x).." ~= "..tostring(y))end
local function denies(e,f)local ok,x=pcall(f);assert(not ok and x==e,tostring(x).." ~= "..e)end
local function hex(s)return(s:gsub(".",function(c)return string.format("%02x",c:byte())end))end
local function change(s,i,v)return s:sub(1,i)..v..s:sub(i+#v+1)end
local SN="ABCD00112233";local MAC="020102030405";local binmac=string.char(2,1,2,3,4,5)
local function originals(p)
 local src={};for _,t in ipairs(p.targets)do src[t]=string.rep("0123456789abcdef",p.size/16)end
 local i=p.identity;local k=i.kind=="factory" and "factory" or "ri";local v=src[k]
 v=change(v,i.sn[1],i.sn[3]=="binary" and "ABCD"..string.char(0,17,34,51) or SN)
 v=change(v,i.mac[1],i.mac[3]=="binary" and binmac or i.mac[3]=="colon" and "02:01:02:03:04:05" or MAC)
 if i.kind=="nokia" then
  v=change(v,88,string.char(0,17,34,51))
  for _,off in ipairs({0,128})do local sum=0;for n=1,124 do sum=sum+v:byte(off+n)end;local c=(-sum)%65536;v=change(v,off+124,string.char(c%256,math.floor(c/256)))end
 end
 src[k]=v;return src
end
local function reset(p,direct)
 model=p;files,st,sys,vol,calls={},{},{},{},{};offline=true;fail=nil
 reserve=math.ceil(p.size/126976);cap=reserve*126976;free=direct and 0 or reserve*#p.targets+5
 local board={model={id=p.board},pon_data={}}
 for _,t in ipairs(p.targets)do board.pon_data[t]={type=p.storage,size=p.size,parent=p.storage=="ubi" and "ubi" or nil}end
 sys[DT.."compatible"]=p.compat;sys[DT.."model"]=p.model.."\0";if p.variant then sys[DT.."variant"]=p.variant.."\0"end
 sys["/tmp/sysinfo/board_name"]=p.board.."\n";sys["/etc/ponwrt-version"]="device="..p.profile.."\ntarget="..p.soc.."\n";sys["/etc/board.json"]=J.stringify(board)
 local src=originals(p);local changed=p.identity.kind=="factory" and "factory" or "bosa";local orig=src[changed];local o=p.identity.cal[1];local old=change(orig,o,"Z")
 for i,t in ipairs(p.targets)do
  local d=t==changed and old or src[t]
  vol[t]={id=i+3,kind=p.storage=="mtd" and "mtd" or direct and "dynamic" or "static",data=d}
  if direct then vol[t].data=d..string.rep("\255",cap-#d)end
 end
 return src,changed
end
local function byid(id)for k,v in pairs(vol)do if v.id==tonumber(id)then return k,v end end end
local function stream(path)
 if sys[path]~=nil then return sys[path]end
 if path:match("^/sys/class/mtd/") then
  local id,key=path:match("/mtd(%d+)/([a-z_]+)$");if not id then return nil end
  local n,v=byid(id);if model.storage=="ubi" then
   if id~="2"then return nil end
   local bytes=model.parent>0 and model.parent or 268304384;local d={name="ubi",type="nand",erasesize="131072",offset="131072",size=tostring(bytes),dev="90:4"}
   return d[key] and d[key].."\n"
  end
  if not n then return nil end
  local d={name=n,type="nand",erasesize="131072",offset=tostring(n=="bosa" and 0x51c0000 or 0x5200000),size=tostring(model.size),bad_blocks="0",dev="90:"..tonumber(id)*2}
  return d[key] and d[key].."\n"
 end
 if path:match("^/sys/class/ubi/ubi0/")then
  local d={dev="250:0",mtd_num="2",ro_mode="0",avail_eraseblocks=tostring(free),eraseblock_size="126976"};local key=path:match("/([a-z_]+)$");return d[key] and d[key].."\n"
 end
 local id,key=path:match("^/sys/class/ubi/ubi0_(%d+)/([a-z_]+)$")
 if id then local n,v=byid(id);if not n then return nil end;local d={dev="250:"..v.id+1,name=n,type=v.kind,usable_eb_size="126976",reserved_ebs=tostring(reserve),data_bytes=tostring(#v.data),corrupted="0",upd_marker="0"};return d[key] and d[key].."\n"end
 id=path:match("^/dev/ubi0_(%d+)$") or path:match("^/dev/mtd(%d+)ro$");if id then local _,v=byid(id);return v and v.data end
 return files[path]
end
function F.stat(p)if p==DT.."variant"then return sys[p] and {}end;return F.lstat(p)end
function F.lstat(p)
 if st[p]then return st[p]end
 if p=="/dev/ubi0"then return{type="chr",uid=0,rdev=250*256}end
 local id=p:match("^/dev/ubi0_(%d+)$");if id then return{type="chr",uid=0,rdev=250*256+tonumber(id)+1}end
 id=p:match("^/dev/mtd(%d+)ro$");if id then return{type="chr",uid=0,rdev=90*256+tonumber(id)*2+1}end
 return nil,2
end
function F.dir(p)
 local a={};if p==SYS.."mtd"then if model.storage=="ubi" then a={"mtd2"}else for _,v in pairs(vol)do a[#a+1]="mtd"..v.id end end
 elseif p==SYS.."ubi"then a={"ubi0"};for _,v in pairs(vol)do a[#a+1]="ubi0_"..v.id end else error("forbidden dir")end
 local i=0;return function()i=i+1;return a[i]end
end
function F.unlink(p)st[p]=nil;files[p]=nil;return true end
io.open=function(p,mode)assert(mode=="rb","forbidden open");local v=stream(p);if v==nil then return nil end;return{read=function(_,n)return #v>0 and v:sub(1,n) or nil end,close=function()end}end
S.dir=function(p,create)if create then st[p]={type="dir",uid=0,modedec=700}end;return st[p]~=nil end
S.get=function(p,n,optional)local d=files[p];if d==nil and optional then return nil end;assert(type(d)=="string" and #d<=n,p);return d end
S.put=function(p,s)files[p]=s;st[p]={type="reg",uid=0,nlink=1,modedec=600,size=#s}end
S.rnd=function()seq=seq+1;return string.format("%08x%024x",seq,seq)end
S.now=function()return 10 end;S.ready=function()return true end;S.offline=function()return offline end
local tmp=assert(arg[2]);assert(tmp:match("^/[A-Za-z0-9_./%-]+$"))
local cache={}
S.sha=function(p)local d=assert(files[p]);if cache[d]then return cache[d]end;local f=assert(realopen(tmp,"wb"));f:write(d);f:close();local h=assert(io.popen("sha256sum "..tmp));local r=h:read("*l"):match("^%x+");h:close();cache[d]=r;return r end
os.execute=function(s)
 calls[#calls+1]=s
 if s=="/bin/sync >/dev/null 2>&1"then return 0 end
 local n,size,kind=s:match("^/usr/sbin/ubimkvol /dev/ubi0 %-N ([a-z%-]+) %-s (%d+) %-t ([a-z]+) ")
 if n then assert(tonumber(size)==model.size and not vol[n]);local id=10+tonumber(#calls);vol[n]={id=id,kind=kind,data=kind=="dynamic" and string.rep("\255",cap) or ""};free=free-reserve;return 0 end
 local id,key=s:match("^/usr/sbin/ubiupdatevol /dev/ubi0_(%d+) /tmp/ponwrt%-cal%-private/model%-source%-([a-z]+) ")
 if id then local _,v=byid(id);v.data=assert(files[S.TMP.."/model-source-"..key]);if v.kind=="dynamic"then v.data=v.data..string.rep("\255",cap-#v.data)end;if fail then return 1 end;return 0 end
 local args=s:match("^/usr/sbin/ubirename /dev/ubi0 ([%w%- ]+) >/dev/null");assert(args,s);local a={};for x in args:gmatch("%S+")do a[#a+1]=x end
 local old,new={},{};for k,v in pairs(vol)do old[k]=v;new[k]=v end;for i=1,#a,2 do assert(old[a[i]]);new[a[i]]=nil end;for i=1,#a,2 do assert(not new[a[i+1]]);new[a[i+1]]=old[a[i]]end;vol=new;return 0
end
local function start(p,src,actualChunks)
 local r=M.call("modelStart",{ack="ORIGINAL-MODEL-HIGH-RISK"})
 local snap=files[S.TMP.."/model-rollback"]
 local function chunks(which,d)for i=1,#d,8192 do eq(M.call("modelChunk",{token=r.token,which=which,offset=i-1,hex=hex(d:sub(i,i+8191))}).ok,true)end end
 if actualChunks then
  denies("offset",function()M.call("modelChunk",{token=r.token,which="verify-rollback",offset=1,hex=hex(snap:sub(1,8192))})end)
  denies("rollback_mismatch",function()M.call("modelChunk",{token=r.token,which="verify-rollback",offset=0,hex=hex(string.rep("X",math.min(#snap,8192)))})end)
  chunks("verify-rollback",snap);for _,t in ipairs(p.targets)do chunks("source-"..t,src[t])end
 else
  -- Other layout fixtures use the same real preview/commit path with pre-filled
  -- verified uploads, avoiding dozens of redundant multi-MiB RPC loop tests.
  local state=J.parse(files[S.TMP.."/model-session"]);state.verified=#snap
  for _,t in ipairs(p.targets)do S.put(S.TMP.."/model-source-"..t,src[t]);state.uploaded[t]=#src[t]end
 end
 return r
end
local function preview(p,r,direct,sn,mac)return M.call("modelPreview",{token=r.token,model=p.profile,serial=sn or SN,mac=mac or MAC,confirmed=true,direct=direct})end
local count,ubis,mt=0,0,0
for _,p in pairs(P.models)do
 local src,changed=reset(p,false);count=count+1
 local l=G.probe();eq(l.p.profile,p.profile);eq(P.validate(p,src).sn,SN);eq(P.validate(p,src).mac,MAC)
 local old=sys[DT.."compatible"];sys[DT.."compatible"]="wrong\0";denies("unsupported",G.probe);sys[DT.."compatible"]=old
 local oldv=sys[DT.."variant"];sys[DT.."variant"]=oldv and "wrong\0" or "usb-sfp\0";denies("unsupported",G.probe);sys[DT.."variant"]=oldv
 if p.profile~=S.profile then
  local s=M.status();eq(s.restoreAllowed,p.storage=="ubi");eq(#s.volumes,#p.targets)
  local b=M.call("modelBackup",{ack="EXPORT-MY-PRIVATE-BACKUP"});eq(b.profile,p.profile);eq(#calls,0)
  eq(M.call("modelDownload",{token=b.token,which=p.targets[1],offset=0}).bytes,#vol[p.targets[1]].data)
  denies("target",function()M.call("modelDownload",{token=b.token,which="../../mtd0",offset=0})end)
  if p.storage=="mtd"then mt=mt+1;denies("needs_recovery",function()M.call("modelStart",{ack="ORIGINAL-MODEL-HIGH-RISK"})end);eq(#calls,0)
  else
   ubis=ubis+1;local r=start(p,src,p.profile=="nokia_xg-040g-tf-ubi" or p.profile=="fiberhome_hg5382a")
   denies("label_mismatch",function()preview(p,r,false,"ABCD00112244")end)
   offline=false;denies("pon_online",function()preview(p,r,false)end);offline=true
   local x=preview(p,r,false);eq(x.changes,changed);eq(x.mode,"atomic")
   denies("confirm",function()M.call("modelCommit",{token=r.token,phrase="wrong",confirmed=true,direct=false})end);eq(#calls,0)
   eq(M.call("modelCommit",{token=r.token,phrase=x.phrase,confirmed=true,direct=false}).ok,true)
   eq(vol[changed].data,src[changed]);assert(vol["pwcal-old-"..changed]);assert(#calls==3)
   assert(G.probe().quarantine)
  end
 end
end
eq(count,19);eq(ubis,17);eq(mt,1)
local p=P.models["fiberhome_hg5382a"];local src,t=reset(p,true);local r=start(p,src,false);denies("direct_confirm",function()preview(p,r,false)end)
local x=preview(p,r,true);eq(x.mode,"direct");denies("confirm",function()M.call("modelCommit",{token=r.token,phrase=x.phrase,confirmed=true,direct=false})end)
eq(M.call("modelCommit",{token=r.token,phrase=x.phrase,confirmed=true,direct=true}).ok,true);eq(G.logical(G.probe(),vol[t].data),src[t]);assert(not S.pending())
-- Interruption keeps persistent journal, prevents further restore.
src,t=reset(p,true);r=start(p,src,false);x=preview(p,r,true);fail=true
denies("direct_interrupted",function()M.call("modelCommit",{token=r.token,phrase=x.phrase,confirmed=true,direct=true})end);assert(S.pending());assert(not M.status().restoreAllowed)
-- Fresh UBI with both native calibration volumes genuinely missing: one rename.
p=P.models["fiberhome_hg5580a-ubi"];src,t=reset(p,false);vol={};free=2*reserve+3
r=start(p,src,false);x=preview(p,r,false);eq(x.changes,"bosa+ri");eq(M.call("modelCommit",{token=r.token,phrase=x.phrase,confirmed=true,direct=false}).ok,true)
eq(vol.bosa.data,src.bosa);eq(vol.ri.data,src.ri);eq(#calls,5)
-- Full native JSON entrypoint must select generic profile and reject unknown arguments.
local function rpc(method,a)
 local oldread,oldprint=io.read,print;local out;arg[1]=method
 local raw=J.stringify(a or {});io.read=function()return raw end;print=function(v)out=J.parse(v)end
 dofile(root.."/overlay/usr/libexec/ponwrt-calibration.lua")
 io.read,print=oldread,oldprint
 return out
end
p=P.models["fiberhome_hg5382a"];reset(p,false)
eq(rpc("status",{}).generic,true);eq(rpc("modelBackup",{ack="EXPORT-MY-PRIVATE-BACKUP"}).ok,true)
eq(rpc("modelBackup",{ack="EXPORT-MY-PRIVATE-BACKUP",device="/dev/mtd0"}).error,"request")
eq(rpc("legacyStart",{ack="ORIGINAL-RAW-HIGH-RISK",target="pair"}).error,"unsupported")
p=P.models["nokia_xg-040g-mf"];reset(p,false);eq(rpc("status",{}).restoreAllowed,false)
local v=vol.bosa;sys[SYS.."mtd/mtd"..v.id.."/bad_blocks"]="1\n";eq(rpc("modelBackup",{ack="EXPORT-MY-PRIVATE-BACKUP"}).error,"volume_unhealthy")
print("PASS 19 native profile layouts, 17 added UBI model restore workflows, 1 stock MTD backup-only, matching physical identity, variant and layout rejection, atomic retention and direct interruption")
