-- SPDX-License-Identifier: MIT
-- A single volatile, explicitly requested physical mirror; never replace a qdisc or filter.
local M={}
function M.safe(n) return type(n)=='string' and n:match('^lan%d+$') and #n<=15 end
function M.supported(board,F)
 local p=require('luci.ponwrt_board_ports').profile(F,board)
 return p~=nil and type(p.mirror)=='table' and #p.mirror.pairs>0
end
function M.ports(board,F)
 local out={}
 local bp=require'luci.ponwrt_board_ports';local profile=bp.profile(F,board);if not profile then return out end
 for _,p in ipairs(require('luci.ponwrt_switch').inventory(board,F)) do
  if p.role=='lan' and p.bridge==true and M.safe(p.name) then
   local cap=bp.port(profile,p.name)
   local dev=F.realpath('/sys/class/net/'..p.name..'/device')
   local typ=dev and F.readfile(dev..'/of_node/compatible')
   local uevent=F.readfile('/sys/class/net/'..p.name..'/uevent') or ''
   if cap and cap.domain=='integrated-dsa' and typ and (typ:find('airoha,en7581-switch\0',1,true) or typ:find('airoha,an7583-switch\0',1,true)) and uevent:find('DEVTYPE=dsa\n',1,true) then
    out[#out+1]={name=p.name,chip=dev,ifindex=p.ifindex,profile=profile}
   end
  end
 end
 return out
end
function M.validpair(ports,s,d)
 if not M.safe(s) or not M.safe(d) or s==d or d=='lan1' then return false end
 local a,b
 for _,p in ipairs(ports) do if p.name==s then a=p elseif p.name==d then b=p end end
 return a and b and a.chip==b.chip and a.ifindex~=b.ifindex and (not a.profile or require('luci.ponwrt_board_ports').mirror(a.profile,s,d))
end
function M.directions(d) return d=='both' and {'ingress','egress'} or (d=='ingress' or d=='egress') and {d} or nil end
function M.own(rows,state)
 if type(rows)~='table' then return nil end
 local own,seen
 for _,v in ipairs(rows) do
  if tonumber(v.pref)==state.pref then
   seen=true
   if v.kind~='matchall' or v.protocol~='all' or tonumber(v.chain or 0)~=0 then return nil end
   if v.options then
   if not (v.options.handle==1 or v.options.handle=='0x1') then return nil end
   local a=v.options.actions
   if own or type(a)~='table' or #a~=1 or a[1].kind~='mirred' or a[1].cookie~=state.cookie or a[1].to_dev~=state.dest or a[1].mirred_action~='mirror' or a[1].direction~='egress' then return nil end
   own=v
   end
  end
 end
 if seen and not own then return nil end
 return own or false
end
function M.hw(v)
 return type(v)=='table' and v.options and v.options.in_hw==true and v.options.not_in_hw~=true or false
end
return M
