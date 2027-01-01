-- Test actual native ARM64 Lua with installed database and controlled fixtures.
local path=assert(arg[1],"Usage: test-gameblock-geosite.lua <actual geosite.dat>")
package.path='overlay/usr/lib/lua/?.lua;'..package.path
local G=require('luci.ponwrt_gameblock')
local expected={
 Switch={'NINTENDO',124,16,'nintendo.net'},
 PlayStation={'PLAYSTATION',5,4,'playstation.net'},
 Xbox={'XBOX',42,9,'xboxlive.com'},
 Steam={'STEAM',61,11,'steamcontent.com'},
 Epic={'EPICGAMES',33,6,'epicgames.com'}
}
local function has(t,v)for _,x in ipairs(t)do if x==v then return true end end end
for profile,e in pairs(expected)do
 local r=G.catalog(path,profile)
 assert(r.category==e[1] and r.total==e[2] and #r.domains==e[3] and has(r.domains,e[4]),profile)
 assert(r.mode=='platform' and #r.domains<=64)
 for _,bad in ipairs({'playstation','xbox','microsoft.com','cloudflare.com','akamaihd.net','myqcloud.com','artstation.com','minecraft.net','pokemon.com','unrealengine.com','easyanticheat.net.edgesuite.net'})do assert(not has(r.domains,bad),profile..' '..bad)end
 assert(G.compile({profile=profile,mode=r.mode,strategy='dns',whole_lan=true,macs={},domains=r.domains}).strategy=='dns')
end
assert(not pcall(G.catalog,path,'Custom'))
local function v(i)local s='';while i>=128 do s=s..string.char(i%128+128);i=math.floor(i/128)end;return s..string.char(i)end
local function sub(id,s)return v(id*8+2)..v(#s)..s end
local function domain(t,val)return sub(2,v(8)..v(t)..sub(2,val))end
local function group(code,rows)return sub(1,sub(1,code)..rows)end
local tmp=os.tmpname()
local function write(s)local f=assert(io.open(tmp,'wb'));assert(f:write(s));f:close()end
local valid=group('PLAYSTATION',domain(2,'playstation.net')..domain(3,'playstation.com')..domain(1,'playstationnetwork.com')..domain(2,'microsoft.com')..domain(2,'playstation'))
write(valid)
local r=G.catalog(tmp,'PlayStation');assert(#r.domains==1 and r.domains[1]=='playstation.net',table.concat(r.domains,','))
for _,bad in ipairs({valid..valid,valid:sub(1,-2),string.char(10,255,255,255,255,255),group('NOT-PLAYSTATION',domain(2,'playstation.net')),group('PLAYSTATION',domain(3,'playstation.net'))})do
 write(bad);assert(not pcall(G.catalog,tmp,'PlayStation'))
end
os.remove(tmp)
print('PASS installed MetaCubeX GeoSite native ARM64 bounded platform catalogue: Nintendo 16, PlayStation 4, Xbox 9, Steam 11, Epic 6; suffix-only, malformed/duplicate/unknown rejected')
