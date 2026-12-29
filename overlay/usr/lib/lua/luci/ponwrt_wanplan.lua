-- PON WAN planner. Pure code; only returns the non-secret fields used by UI.
local M={}
local function ok(x,m) if not x then error(m,0) end return x end
local function list(s)
 if type(s)=='table' then return s end
 local a={} for w in tostring(s or ''):gmatch('%S+') do a[#a+1]=w end return a
end
local function tagged(s)
 if s=='pon0' then return true end
 local id=type(s)=='string' and s:match('^pon0%.([1-9]%d*)$')
 return id and #id<=4 and tonumber(id)<=4094
end
function M.plan(s,vid,kdev)
 ok(type(vid)=='string' and (vid=='' or (#vid<=4 and vid:match('^[1-9]%d*$') and tonumber(vid)<=4094)),'vlan')
 local wan,lan,wan6,bridge,found,decl,occupied
 local dst=vid=='' and 'pon0' or 'pon0.'..vid
 for _,r in ipairs(s) do
  if r['.type']=='interface' then
   if r['.name']=='wan' then wan=r elseif r['.name']=='lan' then lan=r elseif r['.name']=='wan6' then wan6=r end
  elseif r['.type']=='device' and r.name=='br-lan' then ok(not bridge,'lan'); bridge=r end
 end
 ok(wan and tagged(wan.device) and not wan.ifname and not wan.type and wan.disabled~='1' and (wan.proto=='dhcp' or wan.proto=='pppoe' or wan.proto=='static'),'wan')
 ok(lan and lan.device=='br-lan' and not lan.ifname and bridge and bridge.type=='bridge' and #list(bridge.ports)>0,'lan')
 local old=wan.device
 local v6=false
 if wan6 then
  ok(not wan6.ifname and (wan6.device=='@wan' or (wan6.device==old and wan6.proto=='dhcpv6')),'wan6')
  v6=wan6.device==old
 end
 local sec=vid~='' and 'pw_wan_vlan_'..vid or ''
 for _,r in ipairs(s) do
  if sec~='' and r['.name']==sec then occupied=true end
  if r['.type']=='interface' and r~=wan and r~=wan6 then
   for _,x in ipairs(list(r.device or r.ifname)) do ok(x~=dst and x~=old and x~='pon0','used') end
  end
  if r['.type']=='device' or r['.type']=='bridge-vlan' then
   for _,x in ipairs(list(r.ports)) do
    x=x:match('^[^:]+');ok(x~=dst and x~=old and x~='pon0','bridge')
   end
   if r['.type']=='device' then
    if vid~='' and (r.name==dst or (r.ifname=='pon0' and tonumber(r.vid)==tonumber(vid))) then
     ok(not found and r.type=='8021q' and r.ifname=='pon0' and tostring(r.vid)==vid and r.name==dst,'collision');found=true
    elseif vid=='' and r.name=='pon0' then ok(not r.type or r.type=='ethernet','collision') end
    -- Reject aliases/nested VLANs using the old/new exact tagged device.
    if r.ifname and r.ifname~='pon0' then ok(r.ifname~=old and r.ifname~=dst,'used') end
   end
  end
 end
 local create=vid~='' and not found and old~=dst
 if create then ok(not occupied and not kdev(dst),'collision') end
 local change=old~=dst
 return {old=old,target=dst,proto=wan.proto,wan6=v6,create=create,section=create and sec or '',vid=vid,change=change}
end
function M.signature(p) return table.concat({p.old,p.target,p.proto,p.wan6 and '6' or '-',p.section},':') end
return M
