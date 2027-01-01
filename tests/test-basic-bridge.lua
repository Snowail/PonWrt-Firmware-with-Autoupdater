-- Isolated pure planner fixture; no device writes or actual network.
package.path='overlay/usr/lib/lua/?.lua;'..package.path
local B=require('luci.ponwrt_basic_bridge')
local function copy(x) if type(x)~='table' then return x end local y={} for k,v in pairs(x) do y[k]=copy(v) end return y end
local function row(n,t,v) v=copy(v);v['.name']=n;v['.type']=t;return v end
local function find(a,n) for i,r in ipairs(a) do if r['.name']==n then return r,i end end end
local original={
 row('lan','interface',{device='br-lan',proto='static',ipaddr='192.0.2.1'}),
 row('br','device',{name='br-lan',type='bridge',ports={'lan1','lan2','lan3'}}),
 row('wan','interface',{device='pon0.81',proto='pppoe',username='private-user',password='private-password'}),
 row('wan6','interface',{device='@wan',proto='dhcpv6',disabled='0'}),
 row('oldv','device',{name='pon0.81',ifname='pon0',type='8021q',vid='81'}),
}
local fw={row('d','defaults',{input='REJECT',output='ACCEPT',forward='REJECT'}),row('wan','zone',{network={'wan','wan6'},name='wan'}),row('lan','zone',{network={'lan'},name='lan'})}
local ports={lan1={member=true,carrier=true},lan2={member=true,carrier=true},lan3={member=true,carrier=false}}
local function kdev(n)return n=='pon0' or n=='pon0.81'end
local function plan(rows,kind,port,vid,pp,ff) return B.plan(rows,{kind=kind,port=port,vid=vid},kdev,pp or ports,ff or fw,'xgspon') end
local function reject(fn,expected) local ok,e=pcall(fn);assert(not ok,expected);if expected then assert(tostring(e)==expected,tostring(e)..' != '..expected) end end
local function apply(rows,p)
 local out=copy(rows);for _,a in ipairs(p.adds) do out[#out+1]=row(a.name,a.type,a.values) end
 for n,v in pairs(p.sets) do local r=assert(find(out,n));for k,x in pairs(v) do r[k]=copy(x) end end
 for _,d in ipairs(p.deletes) do local r,i=find(out,d.section);assert(r);if d.options then for _,o in ipairs(d.options) do r[o]=nil end else table.remove(out,i) end end
 return out
end
local s=B.status(original,kdev,ports,fw,'xgspon');assert(s.mode=='routed' and s.device=='pon0.81' and #s.ports==3)
local p=plan(original,'internet','lan2','81');assert(p.summary.wan_action=='disable' and p.summary.wan6_action=='disable' and p.summary.target=='pon0.81')
assert(not p.summary.username and not p.summary.password and p.sets.wan.disabled=='1' and p.sets.wan6.disabled=='1')
assert(p.sets.br.ports[1]=='lan1' and p.sets.br.ports[2]=='lan3' and #p.sets.br.ports==2 and not p.sets.lan)
assert(#p.adds==3) -- reuse original explicit VLAN, don't replace
local x=apply(original,p);assert(find(x,'wan').password=='private-password' and find(x,'wan').device=='pon0.81')
local b=find(x,'pw_pon_bridge_dev');assert(b.name=='br-pw-pon' and b.ports[1]=='pon0.81' and b.ports[2]=='lan2' and b.ipv6=='0');assert(find(x,'pw_pon_bridge').proto=='none')
local current_ports=copy(ports);current_ports.lan2.member=false
assert(B.status(x,kdev,current_ports,fw,'xgspon').mode=='bridge')
local r=plan(x,'restore','','',current_ports);local repaired=apply(x,r);assert(#repaired==#original and not find(repaired,'wan').disabled and find(repaired,'wan6').disabled=='0' and find(repaired,'wan').password=='private-password')
assert(find(repaired,'br').ports[2]=='lan2')
local altered=copy(x);find(altered,'pw_pon_bridge_dev').ports={'pon0.81','lan3'};reject(function()plan(altered,'restore','','',current_ports)end,'bridge_custom')
local p2=plan(original,'isolated','lan2','91');assert(not p2.sets.wan and not p2.sets.wan6 and p2.summary.wan_action=='retain' and #p2.adds==4);local isolated=apply(original,p2)
assert(find(isolated,'pw_bridge_vlan_91').vid=='91');local r2=plan(isolated,'restore','','',current_ports);local y=apply(isolated,r2);assert(#y==#original and not find(y,'pw_bridge_vlan_91'))
reject(function()plan(original,'internet','lan2','92')end,'bridge_scope')
reject(function()plan(original,'isolated','lan2','81')end,'bridge_scope')
reject(function()plan(original,'isolated','lan2','')end,'bridge_scope')
reject(function()plan(original,'internet','pon0','81')end,'bridge_custom')
reject(function()plan(original,'internet','lan2','4095')end,'bridge_custom')
local no_link=copy(ports);no_link.lan1.carrier=false;reject(function()plan(original,'internet','lan2','81',no_link)end,'bridge_management')
local complex=copy(original);complex[#complex+1]=row('iptv','interface',{proto='none',device='pon0.81'});reject(function()plan(complex,'internet','lan2','81')end,'used')
local tagged=copy(original);tagged[#tagged+1]=row('bv','bridge-vlan',{device='br-lan',vlan='3',ports={'lan2:t'}});reject(function()plan(tagged,'internet','lan2','81')end,'bridge_custom')
local permissive=copy(fw);permissive[1].input='ACCEPT';reject(function()plan(original,'internet','lan2','81',ports,permissive)end,'bridge_firewall')
local single=copy(original);find(single,'br').ports={'lan2'};reject(function()plan(single,'internet','lan2','81')end,'bridge_management')
local implicit=copy(original);table.remove(implicit,5);local i=plan(implicit,'internet','lan2','81');assert(#i.adds==4 and i.adds[1].name=='pw_bridge_vlan_81')
local plain=copy(implicit);find(plain,'wan').device='pon0';local q=plan(plain,'internet','lan2','');assert(q.summary.raw_trunk and q.summary.target=='pon0')
local f=copy(fw);f[2].network={'*'};reject(function()plan(original,'internet','lan2','81',ports,f)end,'bridge_firewall')
-- Preserve actual transparent Ethernet semantics: DHCP/static internet and separate IPTV.
for _,proto in ipairs({'dhcp','static'})do
 local alt=copy(original);find(alt,'wan').proto=proto
 local cp=plan(alt,'internet','lan2','81')
 assert(cp.summary.wan_action=='disable' and cp.summary.target=='pon0.81')
 local ar=apply(alt,cp);assert(find(ar,'pw_pon_bridge').proto=='none')
end
local tv=copy(original)
tv[#tv+1]=row('tvlan','device',{name='pon0.85',type='8021q',ifname='pon0',vid='85'})
tv[#tv+1]=row('tv','interface',{device='pon0.85',proto='dhcp'})
local tvplan=plan(tv,'internet','lan2','81')
assert(not tvplan.sets.tv and not tvplan.sets.tvlan)
local tvout=apply(tv,tvplan)
assert(find(tvout,'tv').device=='pon0.85' and find(tvout,'tvlan').vid=='85')
print('PASS pure bridge planner: active WAN conversion, independent alternate VLAN preserving route, retained credential, actual isolated ports, management carrier requirement, safe restore, topology/firewall conflicts and explicit raw-link semantics')
