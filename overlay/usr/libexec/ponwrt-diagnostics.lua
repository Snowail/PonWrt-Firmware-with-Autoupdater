#!/usr/bin/lua5.1
local J,D,F,V = require('luci.jsonc'),require('luci.ponwrt_diag'),require('nixio.fs'),require('luci.ponwrt_vlan_observe')
local function read(path,limit)
 local f=io.open(path,'rb');if not f then return nil end
 local s=f:read(limit);f:close();return s
end
local function vlan_available()
 return F.access('/usr/bin/tcpdump','x') and F.access('/usr/bin/timeout','x')
  and (read('/sys/class/net/pon0/type',8) or ''):match('^1%s*$')~=nil
end
local function probe_available()
 return F.access('/usr/libexec/ponwrt-vlan-probe','x') and F.access('/usr/bin/timeout','x')
  and (read('/sys/class/net/pon0/type',8) or ''):match('^1%s*$')~=nil
  and not F.access('/sys/class/net/pon0/master')
  and read('/proc/net/vlan/config',65536)~=nil
end
local function active_vid(vid)
 local inventory=read('/proc/net/vlan/config',65536)
 if not inventory then return true end
 for line in inventory:gmatch('[^\n]+') do
  local id,lower=line:match('^%s*[%w_.%-]+%s*|%s*(%d+)%s*|%s*([%w_.%-]+)%s*$')
  if tonumber(id)==vid and lower=='pon0' then return true end
 end
 -- Also reserve explicitly configured but currently down logical VLANs.
 -- Reserve all configured vlan/vid values conservatively.
 local uci=require('luci.model.uci').cursor()
 for _,pkg in ipairs({'network','ponwrt_iptv','iptv','udpxy','ponwrt_multiwan'}) do
  local used=false
  local function check(k,v)
   if type(v)=='table' then for _,x in ipairs(v) do check(k,x) end
   elseif type(v)=='string' then
    if (k=='vid' or k:lower():find('vlan',1,true)) and tonumber(v)==vid then used=true end
    for id in v:gmatch('pon0%.(%d+)') do if tonumber(id)==vid then used=true end end
   end
  end
  uci:foreach(pkg,nil,function(sec) for k,v in pairs(sec) do check(k,v) end end)
  if used then return true end
 end
 return false
end
local function configured_wan(proto)
 local uci=require('luci.model.uci').cursor()
 if uci:get('network','wan','proto')~=proto then return nil end
 local dev=uci:get('network','wan','device')
 local v=type(dev)=='string' and dev:match('^pon0%.([1-9]%d*)$')
 local n=tonumber(v)
 return n and n<=4094 and n or nil
end
local function observe(ctx)
 if not vlan_available() then error('missing',0) end
 local chunks,total,overflow={},0,false
 local snaplen=ctx and ctx.snaplen or V.snaplen
 local cap=24+V.limit*(16+snaplen)
 local function collect(s)
  total=total+#s
  if total>cap then overflow=true else chunks[#chunks+1]=s end
 end
 -- Fixed physical PON Ethernet, no promiscuous mode, no disk capture.
 local argv={'/usr/bin/timeout','-s','INT','-k','1',tostring(V.seconds),
  '/usr/bin/tcpdump','-p','-nn','-i','pon0','-y','EN10MB','-s',tostring(snaplen),
  '-U','-c',tostring(V.limit),'-w','-'}
 local res=require('luci.sys').process.exec(argv,collect,function() end,false)
 if overflow or not (res.code==0 or res.code==124) then error('capture',0) end
 local observed=V.parse(table.concat(chunks),ctx);if not observed then error('capture',0) end
 return observed
end
local function main(m,a)
 if type(a)~='table' then error('invalid',0) end
 if a.ubus_rpc_session~=nil then
  local x=a.ubus_rpc_session
  if type(x)~='string' or #x~=32 or not x:match('^%x+$') then error('invalid',0) end
  a.ubus_rpc_session=nil
 end
 local allowed=m=='run' and {tool=true,target=true,family=true,rr=true,port=true,rate=true,direction=true,accept=true} or (m=='vlan_probe' or m=='vlan_predict_probe') and {vid=true} or m=='vlan_predict' and {proto=true} or {}
 for k in pairs(a) do if not allowed[k] then error('invalid',0) end end
 if m=='tools' then
  local out={}
  for k,v in pairs({ping='/bin/ping',ping6='/bin/ping6',traceroute='/bin/traceroute',traceroute6='/bin/traceroute6',dig='/usr/bin/dig',iperf3='/usr/bin/iperf3'}) do
   out[k]=F.access(v,'x') and F.access('/usr/bin/timeout','x') or false
  end
  return {ok=true,tools=out,vlan={available=vlan_available(),configured=V.inventory(read('/proc/net/vlan/config',32768)),probe=not not probe_available()}}
 end
 if m=='vlan_probe' or m=='vlan_predict_probe' then
  if type(a.vid)~='string' or #a.vid>4 or not a.vid:match('^[1-9]%d*$') then error('invalid',0) end
  local vid=tonumber(a.vid);if vid>4094 then error('invalid',0) end
  if m=='vlan_predict_probe' and not V.common_vid(vid) then error('invalid',0) end
  if not probe_available() then error('missing',0) end
  if active_vid(vid) then return {ok=true,vid=vid,state='skipped'} end
  -- Shared lock around every RPC. Record a rolling batch limit in volatile RAM.
  local uptime=tonumber((read('/proc/uptime',64) or ''):match('^([%d.]+)'))
  if not uptime then error('probe',0) end
  local stamp,count=(read('/var/run/ponwrt-vlan-probe.rate',64) or ''):match('^(%d+) (%d+)$')
  stamp,count=tonumber(stamp),tonumber(count)
  if not stamp or uptime<stamp or uptime-stamp>=20 then stamp,count=math.floor(uptime),0 end
  if count>=6 then error('rate',0) end
  local f=io.open('/var/run/ponwrt-vlan-probe.rate','w')
  if not f then error('probe',0) end
  local wrote=f:write(tostring(stamp)..' '..tostring(count+1));local closed=f:close()
  if not wrote or not closed then error('probe',0) end
  local argv={'/usr/bin/timeout','-s','INT','-k','1','2','/usr/libexec/ponwrt-vlan-probe',a.vid}
  local res=require('luci.sys').process.exec(argv,function() end,function() end,false)
  local state=({[0]='offer',[1]='silent',[3]='skipped'})[res.code]
  if not state then error('probe',0) end
  return {ok=true,vid=vid,state=state}
 end
 if m=='vlan_observe' then
  local observed=observe()
  observed.ok=true;observed.configured=V.inventory(read('/proc/net/vlan/config',32768))
  return observed
 end
 if m=='vlan_predict' then
  if a.proto~='pppoe' and a.proto~='dhcp' then error('invalid',0) end
  local current=configured_wan(a.proto)
  local mac=(read('/sys/class/net/pon0/address',32) or ''):match('^([%x:]+)%s*$')
  local ctx=V.context(a.proto,mac,current)
  if not ctx then error('missing',0) end
  local observed=observe(ctx)
  local found=observed.candidates
  if #found>1 then return {ok=true,state='multiple',candidates=found} end
  if #found==1 then
   local vid=found[1]
   if vid~=current and active_vid(vid) then return {ok=true,state='reserved',candidates=found} end
   return {ok=true,state='single',vid=vid,candidates=found,source='passive'}
  end
  -- Fixed six common provider candidates already offered in diagnostics.
  -- Never infer from the list; only a matching native PADO is acceptable.
  -- The UI may opt into sequential probes solely after toggling VLAN on.
  local probes={}
  if a.proto=='pppoe' and probe_available() then
   for _,vid in ipairs(V.common) do if not active_vid(vid) then probes[#probes+1]=vid end end
  end
  return {ok=true,state='none',candidates={},probe=probes}
 end
 assert(m=='run')
 local argv=D.args(a,require('luci.ip'))
 if not F.access(argv[1],'x') or not F.access(argv[5],'x') then error('missing',0) end
 local chunks,total,truncated={},0,false
 local function collect(s)
  if total<12288 then local part=s:sub(1,12288-total);chunks[#chunks+1]=part;total=total+#part;if #s>#part then truncated=true end
  else truncated=true end
 end
 local res=require('luci.sys').process.exec(argv,collect,collect,false)
 local str=table.concat(chunks):gsub('[^\032-\126\n\t]','?')
 return {ok=true,code=res.code or -1,output=str,truncated=truncated}
end
local ok,result=pcall(function()
 local raw=io.read(2049) or ''
 if #raw>2048 then error('invalid',0) end
 local a=raw=='' and {} or J.parse(raw);return main(arg[1],a)
end)
local msg=not ok and tostring(result) or ''
print(J.stringify(ok and result or {ok=false,error=msg:match('^[%w_]+$') and msg or 'internal'}))
