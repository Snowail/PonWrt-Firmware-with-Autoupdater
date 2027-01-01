-- SPDX-License-Identifier: GPL-2.0-or-later
-- Legacy stage2 FIP: BL31+BL33 only. The separately signed, board-specific
-- md-lan1-phy-v1 format has a third exact PHY payload; the shell verifies
-- its pinned digest after extracting the structurally verified component.
local function fail() os.exit(1) end
local mode=arg[2] or ''
if mode~='' and mode~='md-lan1-phy-v1' then fail() end
local md=mode=='md-lan1-phy-v1'
if md and not arg[3] or not md and arg[3] then fail() end
local cap=md and 0x100000 or 0x7f800
local count=md and 3 or 2
local f=assert(io.open(assert(arg[1]),"rb"))
local b=f:read(cap+1); f:close()
if not b or #b<16+40*(count+1) or #b>cap then fail() end
local function le(off,n)
  local v=0
  for i=n-1,0,-1 do
    local x=b:byte(off+i)
    if not x then fail() end
    v=v*256+x
    if v>cap and n==8 then fail() end
  end
  return v
end
if le(1,4)~=0xaa640001 then fail() end
local uuid31=string.char(0x47,0xd4,0x08,0x6d,0x4c,0xfe,0x98,0x46,0x9b,0x95,0x29,0x50,0xcb,0xbd,0x5a,0x00)
local uuid33=string.char(0xd6,0xd0,0xee,0xa7,0xfc,0xea,0xd5,0x4b,0x97,0x82,0x99,0x34,0xf2,0x34,0xb6,0xe4)
local phyid=string.char(0x74,0xf9,0x4f,0x85,0xa8,0x04,0x4f,0x21,0x85,0x72,0xbe,0x03,0xa2,0xa4,0x11,0x01)
local zero=string.rep("\0",16)
local seen,prev={},16+40*(count+1)
local order={uuid31,uuid33,phyid}
local phy
for i=0,count-1 do
  local pos=17+i*40
  local uuid=b:sub(pos,pos+15)
  if seen[uuid] or (md and uuid~=order[i+1]) or
     (not md and uuid~=uuid31 and uuid~=uuid33) then fail() end
  seen[uuid]=true
  local offset,len=le(pos+16,8),le(pos+24,8)
  if offset<prev or len==0 or offset+len>#b then fail() end
  if md then
    if offset%1024~=0 or le(pos+32,8)~=0 or b:sub(prev+1,offset):find("[^%z]") then fail() end
    if uuid==phyid then
      if len~=147456 then fail() end
      phy=b:sub(offset+1,offset+len)
    end
  end
  prev=offset+len
end
local pos=17+count*40
if b:sub(pos,pos+15)~=zero or le(pos+24,8)~=0 then fail() end
local terminator=le(pos+16,8)
if md then
  if terminator~=#b or prev~=#b or le(pos+32,8)~=0 or not phy then fail() end
  local out=assert(io.open(arg[3],"wb")); assert(out:write(phy)); assert(out:close())
elseif terminator~=0 and terminator~=#b then fail() end
io.write("valid-stage2-fip\n")
