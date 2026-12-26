-- SPDX-License-Identifier: GPL-2.0-or-later
-- Strict first-release stage2 FIP: exactly BL31 and BL33; no BL2 or extras.
-- This is a structural check, not proof of boot ROM/TF-A acceptance.
local f=assert(io.open(assert(arg[1]),"rb"))
local b=f:read(0x7f801); f:close()
local function fail() os.exit(1) end
if not b or #b<136 or #b>0x7f800 then fail() end
local function le(off,n)
  local v=0
  for i=n-1,0,-1 do
    local x=b:byte(off+i)
    if not x then fail() end
    v=v*256+x
    if v>0x7f800 and n==8 then fail() end
  end
  return v
end
if le(1,4)~=0xaa640001 then fail() end
local uuid31=string.char(0x47,0xd4,0x08,0x6d,0x4c,0xfe,0x98,0x46,0x9b,0x95,0x29,0x50,0xcb,0xbd,0x5a,0x00)
local uuid33=string.char(0xd6,0xd0,0xee,0xa7,0xfc,0xea,0xd5,0x4b,0x97,0x82,0x99,0x34,0xf2,0x34,0xb6,0xe4)
local zero=string.rep("\0",16)
local seen,prev={},136
for i=0,1 do
  local pos=17+i*40
  local uuid=b:sub(pos,pos+15)
  if (uuid~=uuid31 and uuid~=uuid33) or seen[uuid] then fail() end
  seen[uuid]=true
  local offset,len=le(pos+16,8),le(pos+24,8)
  if offset<prev or len==0 or offset+len>#b then fail() end
  prev=offset+len
end
local pos=97
if b:sub(pos,pos+15)~=zero or le(pos+24,8)~=0 then fail() end
-- Terminating offset is either zero (legacy) or the total FIP size.
local terminator=le(pos+16,8)
if terminator~=0 and terminator~=#b then fail() end
io.write("valid-stage2-fip\n")
