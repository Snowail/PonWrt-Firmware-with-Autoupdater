-- Isolated hardware fixture. NO host device nodes, no real UBI operations.
local root=arg[1] or "."
local function test(x,m)assert(x,m or "assertion failed")end
local function eq(a,b)assert(a==b,tostring(a).." ~= "..tostring(b))end
local function denies(code,fn)local ok,e=pcall(fn);assert(not ok and tostring(e)==code,tostring(e).." not "..code)end
local J
if os.getenv("GRAPHITE_NATIVE_JSONC")=="1" then
 J=require("luci.jsonc")
else
 J={};local seq=0;local objects={}
 function J.stringify(t)seq=seq+1;local a="object:"..seq;local c={};for k,v in pairs(t)do c[k]=v end;objects[a]=c;return a end
 function J.parse(raw)local d=objects[raw];if not d then return nil end;local c={};for k,v in pairs(d)do c[k]=v end;return c end
end
local board={model={id="nokia,xg-040g-md-ubi"},pon_data={bosa={type="ubi",parent="ubi",size=262144},ri={type="ubi",parent="ubi",size=262144}}}
local SYS="/sys/class/";local dt="/proc/device-tree/";local base=SYS.."ubi/ubi0_"
local N=262144;local CAP=380928;local pad=string.rep("\255",CAP-N);local vol,sys,st,files,calls,variant,fail,offline,ready,tm
local B=string.rep(("0123456789abcdef"),N/16);local rawri=string.rep("R",N)
local RI=rawri:sub(1,26).."ABCD00112233"..rawri:sub(39,62)..string.char(2,1,2,3,4,5)..rawri:sub(69)
RI=RI:sub(1,88)..string.char(0,17,34,51)..RI:sub(93)
for _,off in ipairs({0,128}) do local sum=0;for k=1,124 do sum=sum+RI:byte(off+k) end;local c=(-sum)%65536;RI=RI:sub(1,off+124)..string.char(c%256,math.floor(c/256))..RI:sub(off+127) end
local function reset()
 vol={bosa={id=6,data=B},ri={id=8,data=RI}};files={};calls={};st={};variant=false;fail="";offline=false;ready=true;tm=10
 sys={[dt.."compatible"]="nokia,xg-040g-md-ubi\0airoha,an7581\0airoha,en7581\0",["/tmp/sysinfo/board_name"]="nokia,xg-040g-md-ubi\n",["/etc/ponwrt-version"]="device=nokia_xg-040g-md-ubi\ntarget=an7581\n",["/etc/board.json"]=J.stringify(board),[SYS.."mtd/mtd2/name"]="ubi\n",[SYS.."mtd/mtd2/size"]="268304384\n",[SYS.."mtd/mtd2/type"]="nand\n",[SYS.."mtd/mtd2/erasesize"]="131072\n",[SYS.."ubi/ubi0/dev"]="250:0\n",[SYS.."ubi/ubi0/mtd_num"]="2\n",[SYS.."ubi/ubi0/avail_eraseblocks"]="12\n",[SYS.."ubi/ubi0/ro_mode"]="0\n"}
 end
local function vbyid(id)for k,v in pairs(vol)do if v.id==tonumber(id)then return k,v end end end
local function stream(p)
 if sys[p]~=nil then return sys[p] end
 if p==SYS.."net/pon0/flags" then return offline and "0x1002\n" or "0x1003\n" end
 if p==SYS.."net/pon0/operstate" then return offline and "down\n" or "up\n" end
 local x,y=p:match("^/sys/class/ubi/ubi0_(%d+)/([a-z_]+)$")
 if x then local k,v=vbyid(x);if not v then return nil end
  local d={dev="250:"..(v.id+1),name=k,type=v.kind or "static",usable_eb_size="126976",reserved_ebs="3",data_bytes=tostring(#v.data),corrupted="0",upd_marker="0"}
  return d[y] and d[y].."\n"
 end
 x=p:match("^/dev/ubi0_(%d+)$")
 if x then local k,v=vbyid(x);return v and v.data end
 return files[p]
end
local F={}
function F.lstat(p)
 if st[p] then return st[p] end
 if p=="/dev/ubi0" or p:match("^/dev/ubi0_%d+$") then return {type="chr",uid=0,rdev=250*256+(tonumber(p:match("_(%d+)$")) or -1)+1} end
 return nil,2
end
function F.unlink(p) assert(st[p]);st[p]=nil;files[p]=nil;return true end
function F.stat(p)if p==dt.."variant" then return variant and {} or nil end;return F.lstat(p)end
function F.dir(p)
 local arr={};if p==SYS.."mtd" then arr={"mtd2"} elseif p==SYS.."ubi" then arr={"ubi0"};for k,v in pairs(vol)do arr[#arr+1]="ubi0_"..v.id end else error("forbidden directory "..p) end
 local i=0;return function()i=i+1;return arr[i]end
end
package.preload["nixio.fs"]=function()return F end;package.preload["luci.jsonc"]=function()return J end
package.path=root.."/overlay/usr/lib/lua/?.lua;"..package.path
local S=dofile(root.."/overlay/usr/lib/lua/luci/ponwrt_cal_storage.lua")
local flow=dofile(root.."/overlay/usr/lib/lua/luci/ponwrt_cal_flow.lua")
local realopen=io.open
io.open=function(p,mode)
 assert(mode=="rb","unrecognized access "..tostring(p))
 local value=stream(p);if not value then return nil end
 return {read=function(self,n)return #value>0 and value:sub(1,n) or nil end,close=function()end}
end
local rawdir,rawget=S.dir,S.get
S.dir=function(p,create) if not st[p] and create then st[p]={type="dir",uid=0,modedec=700} end;return rawdir(p,false)end
S.get=rawget
S.put=function(p,s)files[p]=s;st[p]={type="reg",uid=0,nlink=1,modedec=600,size=#s}end
local rndseq=0;S.rnd=function()rndseq=rndseq+1;return string.format("%08x%024x",rndseq,rndseq)end
S.now=function()return tm end;S.ready=function()return ready end
-- Integrity test uses external standard sha256sum ONLY on a host temp file;
-- no supplied paths, backend helper format checked separately.
local tmp=assert(arg[2]);assert(tmp:match("^/[A-Za-z0-9_./%-]+$"))
local digest={}
S.sha=function(p)
 local data=assert(files[p]);if digest[data] then return digest[data] end
 local f=assert(realopen(tmp,"wb"));assert(f:write(data));f:close();local z=assert(io.popen("sha256sum "..tmp));local h=z:read("*l"):match("^%x+");z:close();digest[data]=h;return h
end
local ex=os.execute;os.execute=function(s)
 calls[#calls+1]=s;local cmd=s:match("^/usr/sbin/(%w+) ")
 if s=="/bin/sync >/dev/null 2>&1" then return 0 end
 if not cmd then error("unexpected command") end
 if fail==cmd.."-before" then return 1 end
 if cmd=="ubimkvol" then
   local stage,kind=s:match("^/usr/sbin/ubimkvol /dev/ubi0 %-N ([a-z%-]+) %-s 262144 %-t ([a-z]+) ");assert(kind=="static" or kind=="dynamic")
   local ids={["pwcal-stage"]=10,["pwcal-new-bosa"]=10,["pwcal-new-ri"]=11};assert(ids[stage] and not vol[stage]);vol[stage]={id=ids[stage],kind=kind,data=kind=="dynamic" and string.rep("\255",CAP) or ""}
 elseif cmd=="ubiupdatevol" then
   local id,name=s:match("^/usr/sbin/ubiupdatevol /dev/ubi0_(%d+) /tmp/ponwrt%-cal%-private/([a-z%-]+) ")
   local k,v=vbyid(id);assert(({input="pwcal-stage",["legacy-ri"]="pwcal-new-ri",["legacy-bosa"]="pwcal-new-bosa"})[name]==k or (name=="legacy-"..k and (k=="bosa" or k=="ri") and st[S.REG.."/direct-pending.json"]))
   v.data=assert(files[S.TMP.."/"..name]);if v.kind=="dynamic" then v.data=v.data..pad end;if fail=="stage-content" then v.data=string.rep("!",#v.data) end
   if fail==cmd..":"..k.."-after" then return 1 end
 elseif cmd=="ubirename" then
   local args=assert(s:match("^/usr/sbin/ubirename /dev/ubi0 ([%w%- ]+) >/dev/null"));local a={};for x in args:gmatch("%S+") do a[#a+1]=x end
   assert(#a>=2 and #a<=8 and #a%2==0);local snapshot,updated={},{};for k,v in pairs(vol)do updated[k]=v;snapshot[k]=v end
   for k=1,#a,2 do assert(snapshot[a[k]]);updated[a[k]]=nil end
   for k=1,#a,2 do assert(not updated[a[k+1]]);updated[a[k+1]]=snapshot[a[k]] end;vol=updated
 else error("unknown command: "..cmd) end
 if fail==cmd.."-after" then return 1 end
 return 0
end
local function call(m,a)return flow.call(S,J,m,a or {})end
local function enroll()return call("register",{ack="MY-OWN-ONLINE-ONU"})end
local function begin(t)t=t or "bosa";return call("start",{target=t})end
local function chunkdata(tok,which,data,offset,m)
 local function hex(s)return(s:gsub(".",function(c)return string.format("%02x",c:byte())end))end
 for i=1,#data,8192 do call(m or "chunk",{token=tok,which=which,offset=(offset or 0)+i-1,hex=hex(data:sub(i,i+8191))})end
end
local function prepare(t)
 local a=begin(t);chunkdata(a.token,"source",t=="bosa" and B or RI);chunkdata(a.token,"verify-rollback",files[S.TMP.."/rollback"]);return a
end
local function preview(a)return call("preview",{token=a.token})end
local function commit(a,p)return call("commit",{token=a.token,phrase=p.phrase,confirmed=true})end
reset();eq(call("status").enrolled,false);denies("not_enrolled",function()begin()end)
denies("target",function()begin("../../mtd0")end);denies("confirm",function()call("register",{ack="yes"})end)
ready=false;denies("not_verified_online",enroll);ready=true;variant=true;denies("unsupported",enroll);variant=false
vol.ri.data=RI:sub(1,124).."?"..RI:sub(126);denies("ri_integrity",enroll);vol.ri.data=RI
local e=enroll();eq(e.size,N);eq(#e.bosa,64);eq(call("status").enrolled,true);eq(#calls,0)
eq(call("download",{token=e.token,which="ri",offset=0}).bytes,N)
denies("already_original",function()begin()end)
denies("target",function()call("download",{token=e.token,which="../ri",offset=0})end)
vol.bosa.data=B:sub(1,-2).."Q";denies("enrollment_mismatch",enroll);vol.bosa.data=string.rep("X",N);vol.ri.data=string.rep("R",N)
denies("companion",function()begin()end);vol.ri.data=RI
local a=begin();denies("offset",function()call("chunk",{token=a.token,which="source",offset=1,hex=string.rep("61",8192)})end)
denies("chunk",function()call("chunk",{token=a.token,which="source",offset=0,hex=string.rep("61",8193)})end)
chunkdata(a.token,"source",string.rep("Z",N));denies("wrong_original",function()preview(a)end)
a=begin();chunkdata(a.token,"source",B);denies("verify_backup",function()preview(a)end)
denies("rollback_mismatch",function()call("chunk",{token=a.token,which="verify-rollback",offset=0,hex=string.rep("00",8192)})end)
a=prepare("bosa");denies("pon_online",function()preview(a)end);offline=true
local p=preview(a);denies("confirm",function()call("commit",{token=a.token,phrase=p.phrase,confirmed=false})end);tm=135
denies("confirm",function()commit(a,p)end);tm=140;p=preview(a);vol.bosa.data=string.rep("Y",N)
denies("stale",function()commit(a,p)end);vol.bosa.data=string.rep("X",N)
eq(commit(a,p).ok,true);eq(vol.bosa.data,B);eq(vol["pwcal-old-bosa"].data,string.rep("X",N));eq(vol.ri.data,RI)
denies("session_kind",function()commit(a,p)end);eq(#calls,3);eq(call("status").quarantine,true)
reset();enroll();vol.ri=nil;offline=true;a=prepare("ri");p=preview(a);eq(p.prior,false);eq(commit(a,p).ok,true);eq(vol.ri.data,RI);eq(vol.bosa.data,B);eq(#calls,3)
for _,inj in ipairs({"ubimkvol-before","ubimkvol-after","ubiupdatevol-before","ubiupdatevol-after","stage-content","ubirename-before","ubirename-after"})do
 reset();enroll();vol.bosa.data=string.rep("x",N);offline=true;a=prepare("bosa");p=preview(a);fail=inj;local ok=pcall(commit,a,p);eq(ok,false)
 if inj=="ubirename-after" then eq(vol.bosa.data,B);eq(vol["pwcal-old-bosa"].data,string.rep("x",N)) else eq(vol.bosa.data,string.rep("x",N)) end
 eq(vol.ri.data,RI);if inj~="ubimkvol-before" then eq(call("status").quarantine,true)end
end
reset();enroll();vol.ri.data=string.rep("!",N);offline=true;a=prepare("ri");local rpf=S.REG.."/original.json";st[rpf].modedec=666
denies("unsafe_file",function()preview(a)end);st[rpf].modedec=600;st[rpf].type="lnk";denies("unsafe_file",function()preview(a)end)
st[rpf].type="reg";st[rpf].nlink=2;denies("unsafe_file",function()preview(a)end);st[rpf].nlink=1
sys[SYS.."ubi/ubi0/avail_eraseblocks"]="2";denies("needs_recovery",function()preview(a)end);sys[SYS.."ubi/ubi0/avail_eraseblocks"]="12"
sys[SYS.."ubi/ubi0/ro_mode"]="1";denies("readonly",function()preview(a)end);sys[SYS.."ubi/ubi0/ro_mode"]="0"
sys[base.."6/corrupted"]="1\n";denies("volume_unhealthy",function()preview(a)end);sys[base.."6/corrupted"]=nil
tm=1000;denies("expired",function()preview(a)end);eq(#calls,0)
reset();sys[SYS.."mtd/mtd2/size"]="1\n";denies("layout",function()call("status")end);eq(#calls,0)
print("PASS: real calibration RPC flow and storage probe/swap behind fake UBI; no real MTD, UBI or hardware writes")

local function legacyStart(t)return call("legacyStart",{ack="ORIGINAL-RAW-HIGH-RISK",target=t or "pair"})end
local function prep(t,b,r) local x=legacyStart(t);chunkdata(x.token,"bosa",b or B,0,"legacyChunk");chunkdata(x.token,"ri",r or RI,0,"legacyChunk");chunkdata(x.token,"verify-rollback",files[S.TMP.."/rollback"],0,"legacyChunk");return x end
local function manPreview(x,sn,mac,direct)return call("legacyPreview",{token=x.token,model="XG-040G-MD",serial=sn or "ABCD00112233",mac=mac or "02:01:02:03:04:05",confirmed=true,direct=direct})end
local function manCommit(x,p,direct)return call("legacyCommit",{token=x.token,phrase=p.phrase,confirmed=true,direct=direct})end
reset();offline=true;vol={};ready=false;local x=legacyStart();eq(x.before_bosa,-1);eq(x.before_ri,-1)
denies("target",function()call("legacyChunk",{token=x.token,which="../../ri",offset=0,hex="00"})end);denies("full_pair",function()manPreview(x) end)
x=prep();denies("label_mismatch",function()manPreview(x,"ABCD00112234")end);denies("label_mismatch",function()manPreview(x,nil,"02:01:02:03:04:06")end)
local mp=manPreview(x,"4142434400112233","020102030405");eq(mp.changes,"bosa+ri")
denies("confirm",function()manCommit(x,{phrase="RESTORE wrong"})end);offline=false;denies("pon_online",function()manCommit(x,mp)end);offline=true
eq(manCommit(x,mp).changes,"bosa+ri");eq(#calls,5);eq(vol.bosa.data,B);eq(vol.ri.data,RI);eq(vol["pwcal-old-ri"],nil)
denies("expired",function()manCommit(x,mp)end)
reset();offline=true;vol.bosa.data="";vol.ri.data="";x=prep();eq(x.before_ri,0);mp=manPreview(x);manCommit(x,mp);eq(vol["pwcal-old-ri"].data,"");eq(vol["pwcal-old-bosa"].data,"")
reset();offline=true;vol.bosa.data=string.rep("?",N);x=prep("bosa");mp=manPreview(x);eq(mp.changes,"bosa");manCommit(x,mp);eq(#calls,3);eq(vol["pwcal-old-bosa"].data,string.rep("?",N));eq(vol.ri.data,RI)
reset();offline=true;vol.bosa=nil;vol.ri=nil;x=prep("ri");denies("companion",function()manPreview(x)end)
x=prep(nil,RI,RI);denies("full_pair",function()manPreview(x)end);x=prep(nil,string.rep("\255",N));denies("bosa_format",function()manPreview(x)end)
x=prep(nil,B,RI:sub(1,124).."!"..RI:sub(126));denies("ri_integrity",function()manPreview(x)end)
x=prep();sys[SYS.."ubi/ubi0/avail_eraseblocks"]="5";denies("needs_recovery",function()manPreview(x)end);eq(#calls,0)
reset();enroll();offline=true;vol.bosa=nil;vol.ri=nil;x=prep(nil,B:sub(1,-2).."?");denies("enrollment_mismatch",function()manPreview(x)end)
for _,inj in ipairs({"ubimkvol-before","ubimkvol-after","ubiupdatevol-before","ubiupdatevol:pwcal-new-ri-after","stage-content","ubirename-before","ubirename-after"})do
 reset();offline=true;vol.bosa.data="";vol.ri=nil;x=prep();mp=manPreview(x);fail=inj;eq(pcall(manCommit,x,mp),false)
 if inj=="ubirename-after" then eq(vol.bosa.data,B);eq(vol.ri.data,RI);eq(vol["pwcal-old-bosa"].data,"") else eq(vol.bosa.data,"");eq(vol.ri,nil) end
end
reset();offline=true;vol.bosa=nil;vol.ri.data="partial";denies("volume_unhealthy",function()legacyStart()end);variant=true;denies("unsupported",function()legacyStart()end)
print("PASS: legacy full-pair bounded upload, absent/empty bootstrap, dual checksums and independent labels, one atomic rename, recovery before/after interruption, no real device")

-- Exact metadata observed on the real device, with synthetic private data.
local function dyn(free)
 reset();sys[SYS.."ubi/ubi0/avail_eraseblocks"]=tostring(free);sys[SYS.."ubi/ubi0/dev"]="252:0"
 -- Actual listed volume IDs: RI=2, BOSA=3. Other unrelated UBI volumes.
 vol={ri={id=2,kind="dynamic",data=RI..pad},bosa={id=3,kind="dynamic",data=B..pad},fit={id=1,kind="dynamic",data=""},fip={id=0,kind="static",data=""},rootfs_data={id=6,kind="dynamic",data=""},provisioning={id=127,kind="dynamic",data=""}}
end
-- Node major on observed device differs from prior isolated fixture.
local oldstat=F.lstat
F.lstat=function(p)local v,e=oldstat(p);if v and v.rdev and sys[SYS.."ubi/ubi0/dev"]=="252:0" then v.rdev=v.rdev+512 end;return v,e end
local oldstream=stream
stream=function(p)local v=oldstream(p);if v and sys[SYS.."ubi/ubi0/dev"]=="252:0" and p:match("^/sys/class/ubi/ubi0_%d+/dev$") then v=v:gsub("^250:","252:") end;return v end
dyn(0);local ds=call("status");eq(ds.ok,true);eq(ds.free,0);eq(ds.bosa_type,"dynamic");eq(ds.ri_type,"dynamic");eq(ds.direct_pending,false)
eq(enroll().size,N);eq(#files[S.TMP.."/original-bosa"],N);eq(#calls,0);denies("needs_recovery",function()begin()end)
local snap=call("backup",{ack="EXPORT-MY-PRIVATE-BACKUP"});eq(snap.bytes,#files[S.TMP.."/rollback"]);eq(files[S.TMP.."/rollback"]:sub(-CAP),RI..pad);eq(#calls,0)
dyn(0);vol.bosa.data=B..(pad:sub(1,-2).."!");denies("unexpected_tail",enroll);snap=call("backup",{ack="EXPORT-MY-PRIVATE-BACKUP"});eq(snap.ok,true)
dyn(12);offline=true;vol.bosa.data=string.rep("X",N)..pad;x=prep("bosa");mp=manPreview(x);eq(mp.direct,false);manCommit(x,mp);eq(vol.bosa.data,B..pad);eq(vol.bosa.kind,"dynamic");eq(vol["pwcal-old-bosa"].data,string.rep("X",N)..pad)
dyn(0);offline=true;vol.bosa.data=string.rep("X",N)..pad;x=prep("bosa");denies("direct_confirm",function()manPreview(x)end);mp=manPreview(x,nil,nil,true);eq(mp.direct,true);assert(mp.phrase:match("^DIRECT RESTORE MD bosa "))
denies("direct_confirm",function()manCommit(x,mp,false)end);eq(#calls,0)
manCommit(x,mp,true);eq(vol.bosa.data,B..pad);eq(vol.ri.data,RI..pad);eq(vol.bosa.id,3);eq(vol["pwcal-old-bosa"],nil);eq(call("status").direct_pending,false);eq(#calls,3)
-- Missing target cannot be created through the direct route.
dyn(0);offline=true;vol.bosa=nil;x=prep("bosa");denies("needs_recovery",function()manPreview(x,nil,nil,true)end);eq(#calls,0)
-- A two-volume update is NOT atomic. On interruption it is blocked thereafter.
for _,inj in ipairs({"ubiupdatevol-before","ubiupdatevol:bosa-after","ubiupdatevol:ri-after"})do
 dyn(0);offline=true;vol.bosa.data=string.rep("X",N)..pad;vol.ri.data=string.rep("\255",CAP)
 x=prep("pair");mp=manPreview(x,nil,nil,true);fail=inj;denies("direct_interrupted",function()manCommit(x,mp,true)end)
 eq(call("status").direct_pending,true);denies("needs_recovery",legacyStart)
 if inj=="ubiupdatevol-before" then eq(vol.bosa.data,string.rep("X",N)..pad) else eq(vol.bosa.data,B..pad) end
 if inj=="ubiupdatevol:ri-after" then eq(vol.ri.data,RI..pad) else eq(vol.ri.data,string.rep("\255",CAP)) end
end
dyn(0);sys[base.."3/reserved_ebs"]="2";denies("volume_layout",function()call("status")end)
dyn(0);sys[base.."3/usable_eb_size"]="124928";denies("volume_layout",function()call("status")end)
dyn(0);sys[base.."3/corrupted"]="1";denies("volume_unhealthy",enroll)
print("PASS exact dynamic Nokia MD metadata and full capacity backup; no-space direct requires both risk confirmations and persists interruption flag")

-- The ordinary wizard receives only coarse read-only assessment; it never
-- exposes identity or hashes, and no writes or temporary backups are created.
local function assess(state)
 local a=call("status");eq(a.assessment,state);eq(a.ok,true);eq(#calls,0)
 eq(a.serial,nil);eq(a.mac,nil);eq(a.sha256,nil);eq(a.token,nil);eq(files[S.TMP.."/session"],nil)
 return a
end
dyn(12);local a=assess("online");eq(a.ready,true);eq(a.format_valid,true);eq(a.bosa_state,"present")
offline=true;a=assess("plausible");eq(a.ready,false);eq(a.format_valid,true);offline=false
ready=false;a=assess("plausible");eq(a.ready,false);eq(a.format_valid,true)
vol.bosa.data=string.rep("\255",CAP);a=assess("empty");eq(a.bosa_state,"empty");eq(a.ready,false)
vol.bosa.data=string.rep("\0",N)..pad;a=assess("empty");eq(a.bosa_state,"empty")
vol.bosa=nil;a=assess("missing");eq(a.bosa_state,"missing")
dyn(12);ready=false;sys[base.."3/corrupted"]="1";a=assess("read-error");eq(a.bosa_state,"read-error")
dyn(12);ready=false;vol.bosa.data=B..pad:sub(1,-2).."!";a=assess("unverified");eq(a.bosa_state,"unknown-tail");eq(a.format_valid,false)
ready=true;a=assess("online");eq(a.ready,true);eq(a.format_valid,false)
dyn(12);S.put(S.REG.."/direct-pending.json","fixture");a=assess("quarantine");eq(a.direct_pending,true);eq(a.ready,false)
print("PASS wizard status online/plausible/blank/missing/read-error/unverified/interrupt; no identities, hashes or mutation")

-- First-install receipt: status stays read-only and never exports receipt
-- fingerprints, raw identity, transaction metadata or recovery privileges.
local receipt_name=S.REG.."/migration-receipt.json"
local txn=string.rep("5",32)
local function fixture_json(v)
 if type(v)=="string" then return ("%q"):format(v) end
 if type(v)=="number" then return tostring(v) end
 local pieces={}
 if #v>0 then
  for _,item in ipairs(v) do pieces[#pieces+1]=fixture_json(item) end
  return "["..table.concat(pieces,", ").."]"
 end
 for k,item in pairs(v) do pieces[#pieces+1]=fixture_json(k)..": "..fixture_json(item) end
 return "{ "..table.concat(pieces,", ").." }"
end
local function issue(changes)
 local function sha(data)
  S.put(S.TMP.."/fixture-original",data)
  local h=S.sha(S.TMP.."/fixture-original")
  F.unlink(S.TMP.."/fixture-original")
  return h
 end
 local receipt={
  schema="graphite-first-install-receipt-v1",board="nokia,xg-040g-md-ubi",
  layout="nokia-md-ubi-bosa-ri-v1",transaction_id=txn,state="restored-readback",
  provenance="same-session-stock-export",
  partitions={{name="bosa",bytes=N,sha256=sha(B)},{name="ri",bytes=N,sha256=sha(RI)}},
 }
 if changes then changes(receipt) end
 S.dir(S.REG,true)
 st[S.REG].gid=0
 S.put(receipt_name,fixture_json(receipt).."\n")
 st[receipt_name].gid=0
 return receipt
end
local function migration(expected)
 local v=call("status")
 eq(v.migration_verified,expected)
 for k,x in pairs(v) do
  assert(not (k:find("hash") or k:find("transaction") or k:find("receipt") or k:find("identity")))
  assert(x~=txn)
 end
 for p in pairs(files)do
  assert(not p:match("^"..S.TMP:gsub("%-","%%-").."/migration%-"),"private transient leaked")
 end
 eq(#calls,0)
 return v
end
reset();migration(nil);issue();migration(true)
denies("not_enrolled",function()begin()end)
dyn(0);offline=true;ready=false;issue();eq(migration(true).assessment,"plausible")
vol.bosa.data=B..pad:sub(1,-2).."x";migration(nil)
vol.bosa.data=B:sub(1,-2).."x"..pad;migration(nil)
vol.bosa.data=B..pad;vol.ri.data=RI:sub(1,-2).."x"..pad;migration(nil)
vol.ri.data=RI..pad;migration(true)
S.put(S.REG.."/direct-pending.json","interrupted");eq(migration(nil).assessment,"quarantine")
F.unlink(S.REG.."/direct-pending.json");migration(true)
vol.bosa=nil;eq(migration(nil).assessment,"missing")
reset();issue();st[receipt_name].mode=644;st[receipt_name].modedec=644;migration(nil)
st[receipt_name].modedec=600;st[receipt_name].type="lnk";migration(nil)
st[receipt_name].type="reg";st[receipt_name].nlink=2;migration(nil)
st[receipt_name].nlink=1;st[receipt_name].gid=1;migration(nil)
st[receipt_name].gid=0;st[receipt_name].uid=1000;migration(nil)
st[receipt_name].uid=0;st[S.REG].modedec=777
-- The existing enrollment-directory protection rejects the full status.
denies("unsafe_dir",function()call("status")end)
reset();issue();st[receipt_name].size=1025;migration(nil)
reset();issue();files[receipt_name]="not json";st[receipt_name].size=#files[receipt_name];migration(nil)
reset();issue();st[S.REG].gid=1000;migration(nil)
for _,corrupt in ipairs({
 function(s)return s.." trailing" end,
 function(s)return s..'{"surplus":0}' end,
 function(s)return s:gsub("]%s*,",",null],",1):gsub("]%s*}",",null]}",1) end,
 function(s)return s:gsub("^%{","{\"state\":\"backup-only\",",1) end,
 function(s)return s:gsub("^%{","{\"surplus\":null,",1) end,
 function(s)return s:gsub("^%{","{/* comment */",1) end,
 function(s)return s:gsub("}%s*$",",}\n") end,
 function(s)return s:gsub("262144","0262144",1) end,
})do
 reset();issue()
 local before=files[receipt_name]
 files[receipt_name]=corrupt(before);st[receipt_name].size=#files[receipt_name]
 assert(before~=files[receipt_name],"corrupt fixture unchanged")
 migration(nil)
end
for _,mut in ipairs({
 function(r)r.board="nokia,xg-040g-mf-ubi" end,
 function(r)r.layout="raw-mtd" end,
 function(r)r.transaction_id="not-a-transaction" end,
 function(r)r.state="backup-only" end,
 function(r)r.provenance="legacy-offline-archive" end,
 function(r)r.partitions[1].bytes=CAP end,
 function(r)r.partitions[1].name="ri" end,
 function(r)r.partitions[2].sha256=string.rep("a",64) end,
 function(r)r.partitions[2].sha256=string.rep("A",64) end,
 function(r)r.partitions[3]=r.partitions[1] end,
 function(r)r.partitions[1].path="/dev/something" end,
 function(r)r.partitions={bosa=r.partitions[1],ri=r.partitions[2]} end,
 function(r)r.raw_identity="private" end,
})do reset();issue(mut);migration(nil) end
reset();issue();vol["pwcal-old-ri"]={id=11,data=RI};eq(migration(nil).assessment,"quarantine")
reset();local r=issue();S.put(S.REG.."/original.json",J.stringify({v=1,profile=S.profile,bosa=string.rep("6",64),ri=r.partitions[2].sha256}));migration(nil)
reset();issue();local sha_ok=S.sha;S.sha=function()error("hash_failed")end;migration(nil);S.sha=sha_ok
print("PASS: first-install receipt, exact board and UBI geometry, live logical hashes, quarantine and metadata checks, no status disclosure or writes")
