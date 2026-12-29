-- SPDX-License-Identifier: MIT
-- Exact native profile identities and public NVMEM layout (PBS c2dec6d).
-- The standard MD uses its original stronger dedicated recovery implementation.
local M={}
local A,B="an7581","an7583"
local function fields(sn,mac,cal,kind) return {sn=sn,mac=mac,cal=cal,kind=kind} end
local fh=fields({0x2010,8,"binary"},{0x2000,6,"binary"},{0,0x800},"factory")
local fh83=fields({12,8,"binary"},{0,6,"binary"},{0,0x800},"pair")
local nok=fields({26,12,"ascii"},{62,6,"binary"},{2,0x200},"nokia")
local models={}
local function add(p,soc,board,model,variant,storage,size,parent,identity)
 local v={profile=p,soc=soc,board=board,model=model,variant=variant,storage=storage,size=size,parent=parent,identity=identity}
 v.compat=board.."\0airoha,"..soc.."\0"..(board:match("^fiberhome,hg5[35]80a%-ubi$") and "" or "airoha,en"..soc:sub(3).."\0")
 -- FiberHome AN7583 has no legacy en7583 compatible.
 if board=="fiberhome,hg5380a-ubi" or board=="fiberhome,hg5580a-ubi" then v.compat=board.."\0airoha,an7583\0" end
 v.targets=identity.kind=="factory" and {"factory"} or {"bosa","ri"}
 models[p]=v
end
local function factory(p,b,m,v,n,x) add(p,A,b,m,v,"ubi",n,0,x) end
factory("fiberhome_an4475-g2","fiberhome,an4475-g2","FiberHome AN4475-G2","usb-sfp",2097152,fields({0xa2,12,"ascii"},{0x40,6,"binary"},{0x1a2000,0x800},"factory"))
factory("fiberhome_hg5382a","fiberhome,hg5382a","FiberHome HG5382A",nil,1048576,fh)
for _,r in ipairs({{"hg5385f-ct","HG5385F CT"},{"hg5585f-ct","HG5585F CT"},{"hg5585f-cu","HG5585F CU"}}) do
 factory("fiberhome_"..r[1],"fiberhome,"..r[1],"FiberHome "..r[2],nil,1048576,fh)
 factory("fiberhome_"..r[1].."-usb-sfp","fiberhome,"..r[1],"FiberHome "..r[2],"usb-sfp",1048576,fh)
end
factory("gemtek_xg2010g","gemtek,xg2010g","Gemtek XG2010G",nil,2097152,fields({0xd2,12,"ascii"},{0x6c,17,"colon"},{0x12000,0x200},"factory"))
factory("unionman_ung00a","unionman,ung00a","Unionman UNG00A",nil,2359296,fields({0x14105a,12,"ascii"},{0x141021,12,"hex"},{0x1c0400,0x200},"factory"))
factory("znxt_zn504xg-d","znxt,zn504xg-d","ZNXT ZN504XG-D",nil,2359296,fields({0x14104b,12,"ascii"},{0x141024,12,"hex"},{0x1c0400,0x200},"factory"))
factory("znxt_zn515xg-d","znxt,zn515xg-d","ZNXT ZN515XG-D",nil,2359296,fields({0x141063,12,"ascii"},{0x141024,12,"hex"},{0x1c0400,0x200},"factory"))
add("nokia_xg-040g-md-ubi",A,"nokia,xg-040g-md-ubi","Nokia XG-040G-MD (UBI)",nil,"ubi",262144,0xffe0000,nok)
add("nokia_xg-040g-md-ubi-usb-sfp",A,"nokia,xg-040g-md-ubi","Nokia XG-040G-MD (UBI)","usb-sfp","ubi",262144,0xffe0000,nok)
add("nokia_xg-040g-tf-ubi",A,"nokia,xg-040g-tf-ubi","Nokia XG-040G-TF (UBI)",nil,"ubi",262144,0xffe0000,nok)
add("fiberhome_hg5380a-ubi",B,"fiberhome,hg5380a-ubi","FiberHome HG5380A (UBI)",nil,"ubi",380928,0xe6e0000,fh83)
add("fiberhome_hg5580a-ubi",B,"fiberhome,hg5580a-ubi","FiberHome HG5580A (UBI)",nil,"ubi",380928,0xe6e0000,fh83)
add("nokia_xg-040g-mf-ubi",B,"nokia,xg-040g-mf-ubi","Nokia XG-040G-MF (UBI)",nil,"ubi",262144,0xffe0000,nok)
add("nokia_xg-040g-mf",B,"nokia,xg-040g-mf","Nokia XG-040G-MF",nil,"mtd",262144,0,nok)
M.models=models
local V=require("luci.ponwrt_cal_format")
local function ck(v,e) if not v then error(e,0) end;return v end
local function hex(s)return(s:gsub(".",function(c)return string.format("%02X",c:byte())end))end
local function get(s,f)return s:sub(f[1]+1,f[1]+f[2]) end
local function id(v,p)
 local x=v.identity;local s=p[x.kind=="factory" and "factory" or "ri"];ck(type(s)=="string" and #s==v.size,"full_pair")
 if x.kind=="nokia" then return V.ri(s) end
 local sn,mac=get(s,x.sn),get(s,x.mac)
 if x.sn[3]=="binary" then sn=sn:sub(1,4)..hex(sn:sub(5,8)) end
 if x.mac[3]=="binary" then mac=hex(mac) end
 sn,mac=V.labels(sn,mac)
 ck(mac~="000000000000" and mac~="FFFFFFFFFFFF" and tonumber(mac:sub(1,2),16)%2==0,"factory_data")
 return {sn=sn,mac=mac}
end
M.identity=id
function M.validate(v,p)
 for _,n in ipairs(v.targets)do ck(type(p[n])=="string" and #p[n]==v.size,"full_pair")end
 if v.identity.kind=="nokia" then return V.pair(p.bosa,p.ri) end
 local x=v.identity
 local s=p[x.kind=="factory" and "factory" or "bosa"];local cal=get(s,x.cal)
 local seen,c={},0
 for i=1,#cal do local b=cal:byte(i);if not seen[b] then c=c+1;seen[b]=true end end
 ck(c>=8 and s:sub(1,2)~="PK" and s:sub(1,4)~="UBI#" and s:sub(1,4)~="hsqs","bosa_format")
 return id(v,p)
end
return M
