-- Exact non-following ownership and file type check, using installed nixio.
local F=require("nixio.fs")
local N=require("nixio")
local kind,p=arg[1],arg[2]
if kind=="pair" then
 local ok=pcall(function()
  local S=require("luci.ponwrt_cal_storage")
  local l=S.probe();assert(not S.quarantine(l))
  require("luci.ponwrt_cal_format").pair(S.logical(S.live(l,"bosa")),S.logical(S.live(l,"ri")))
  local path=S.REG.."/original.json"
  local st,err=F.lstat(path)
  if st then
   local r=require("luci.jsonc").parse(assert(S.get(path,1024,true)))
   assert(r and r.profile==S.profile and r.v==1 and r.bosa==arg[2] and r.ri==arg[3])
  else assert(err==2) end
 end)
 os.exit(ok and 0 or 1)
end
local t=p and F.lstat(p)
if kind=="sync" then
 local f=t and t.uid==0 and t.gid==0 and (t.type=="reg" or t.type=="dir") and N.open(p,"r")
 local ok=f and f:sync() and f:close()
 os.exit(ok and 0 or 1)
elseif kind=="dev" then
 local a,b=(arg[3] or ""):match("^(%d+):(%d+)$")
 a,b=tonumber(a),tonumber(b)
 os.exit(t and t.type=="chr" and a and a>0 and a<=4095 and b and b<=255 and t.rdev==a*256+b and 0 or 1)
end
local ok=t and t.uid==0 and t.gid==0 and (
 (kind=="dir" and t.type=="dir" and t.modedec==700) or
 (kind=="receipt" and t.type=="reg" and t.modedec==600 and t.nlink==1) or
 (kind=="side" and t.type=="reg" and t.modedec==600 and t.nlink==1 and t.size>0 and t.size<=2048) or
 (kind=="proof" and t.type=="reg" and t.modedec==600 and t.nlink==1 and t.size==65)
)
os.exit(ok and 0 or 1)
