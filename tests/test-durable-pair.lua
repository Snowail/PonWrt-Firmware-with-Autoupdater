-- Exercise the real migration-stat pair entry with a synthetic storage adapter.
-- No physical storage or real device file is accessed.
local root=arg[1] or "."
package.path=root.."/overlay/usr/lib/lua/?.lua;"..package.path
local realexit=os.exit
local N=262144
local b=string.rep("0123456789abcdef",N/16)
local r=string.rep("R",N)
r=r:sub(1,26).."ABCD00112233"..r:sub(39,62)..string.char(2,1,2,3,4,5)..r:sub(69)
r=r:sub(1,88)..string.char(0,17,34,51)..r:sub(93)
for _,off in ipairs({0,128}) do
 local sum=0;for k=1,124 do sum=sum+r:byte(off+k) end
 local c=(-sum)%65536;r=r:sub(1,off+124)..string.char(c%256,math.floor(c/256))..r:sub(off+127)
end
local bad,quarantine,registered=false,false,nil
package.loaded["nixio.fs"]={lstat=function() if registered then return {} else return nil,2 end end}
package.loaded["nixio"]={}
package.loaded["luci.jsonc"]={parse=function() return registered end}
package.loaded["luci.ponwrt_cal_storage"]={REG="/fixture",profile="nokia_xg-040g-md-ubi",probe=function()return{}end,
 quarantine=function()return quarantine end,logical=function(s)return s end,
 live=function(_,k)return k=="bosa" and (bad and string.rep("B",N) or b) or r end,
 get=function()return "dummy" end}
local function check(expected)
 arg={"pair",string.rep("1",64),string.rep("2",64)}
 os.exit=function(x)error({exit=x})end
 local ok,x=pcall(dofile,root.."/overlay/usr/libexec/ponwrt-migration-stat.lua")
 os.exit=realexit
 assert(not ok and type(x)=="table" and x.exit==expected,tostring(x))
end
check(0)
bad=true;check(1);bad=false
quarantine=true;check(1);quarantine=false
registered={profile="nokia_xg-040g-md-ubi",v=1,bosa=string.rep("1",64),ri=string.rep("2",64)}
check(0);registered.ri=string.rep("3",64);check(1)
print("PASS durable pair format, quarantine and enrollment checks")
