-- SPDX-License-Identifier: MIT
-- Validate only. Do not create, repair, or change identity or calibration.
local M={};local N=262144
local function ck(v,e)if not v then error(e,0) end;return v end
local function erased(s)return s==string.rep("\0",#s) or s==string.rep("\255",#s) end
function M.ri(r)
 ck(type(r)=="string" and #r==N,"full_pair")
 local sn,mac=r:sub(27,38):upper(),r:sub(63,68)
 ck(sn:match("^[A-Z0-9][A-Z0-9][A-Z0-9][A-Z0-9]%x%x%x%x%x%x%x%x$") and not erased(mac) and mac:byte(1)%2==0,"factory_data")
 for k=0,3 do ck(r:byte(89+k)==tonumber(sn:sub(5+2*k,6+2*k),16),"ri_integrity") end
 -- pbs05 nokia-ri-v1: little-endian two's-complement of the 124 preceding bytes.
 for _,off in ipairs({0,128}) do local sum=0;for k=1,124 do sum=sum+r:byte(off+k) end
  ck((sum+r:byte(off+125)+256*r:byte(off+126))%65536==0,"ri_integrity")
 end
 return {sn=sn,mac=(mac:gsub(".",function(c)return string.format("%02X",c:byte())end))}
end
function M.pair(b,r)
 ck(type(b)=="string" and #b==N and b~=r,"full_pair")
 local id=M.ri(r)
 -- Nokia DTS calibration@2 is 0x200 bytes, A0/A2 each 256.
 -- EN7572 BOB has NO per-unit magic or signature. Reject erased cal ranges,
 -- repeated fills, known wrong formats and another plausible RI, not arbitrary vendor revisions.
 local cal=b:sub(3,514);local seen={};local count=0
 for i=1,#cal do local v=cal:byte(i);if not seen[v] then seen[v]=true;count=count+1 end end
 ck(count>=8 and (not erased(cal:sub(129,216)) or not erased(cal:sub(385,472))),"bosa_format")
 local head=b:sub(1,4);ck(b:sub(1,2)~="PK" and head~="UBI#" and head~="UBI!" and head~="hsqs" and head~="\208\13\254\237" and b:sub(1,2)~="\031\139" and b:sub(258,262)~="ustar" and not pcall(M.ri,b),"bosa_format")
 return id
end
function M.labels(sn,mac)
 ck(type(sn)=="string" and #sn<=16 and type(mac)=="string" and #mac<=17,"label")
 sn=sn:upper();if #sn==16 and sn:match("^%x+$") then sn=(sn:sub(1,8):gsub("%x%x",function(v)return string.char(tonumber(v,16))end))..sn:sub(9);sn=sn:upper() end
 ck(sn:match("^[A-Z0-9][A-Z0-9][A-Z0-9][A-Z0-9]%x%x%x%x%x%x%x%x$"),"label")
 mac=mac:upper()
 ck((#mac==12 and mac:match("^%x+$")) or mac:match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") or mac:match("^%x%x%-%x%x%-%x%x%-%x%x%-%x%x%-%x%x$"),"label")
 return sn,(mac:gsub("[:-]",""))
end
return M
