-- Pure planner tests under the exact extracted ARM64 Lua interpreter.
package.path=arg[1]..'/usr/lib/lua/?.lua;'..package.path
local P=require'luci.ponwrt_ztplan'
local id='0123456789abcdef';local alias='studiozt';local dev='ztabc12345';local owner='z_'..id
local function sec(t,n,a)local r=a or {};r['.type']=t;r['.name']=n;return r end
local function cp(x)if type(x)~='table'then return x end local t={}for k,v in pairs(x)do t[k]=cp(v)end;return t end
local function base()
 return {zerotier={sec('zerotier','global',{enabled='1'}),sec('network','n',{id=id,enabled='1',allow_default='0',allow_global='0',allow_dns='0',fw_allow_input='0',fw_allow_forward='0',fw_allow_masq='0'})},ponwrt_zt={sec('globals','global',{schema='1'})},network={sec('interface','lan',{proto='static',device='br-lan'}),sec('interface','wan',{proto='dhcp',device='pon0.81'})},dhcp={sec('dnsmasq','cfg0001',{localservice='1'}),sec('dhcp','lan',{interface='lan'})},firewall={sec('zone','lan',{name='lan',network={'lan'}}),sec('zone','wan',{name='wan',network={'wan'}})},kernel={['br-lan']=true,['pon0.81']=true},live={},runtime_dns={}}
end
local function get(d,c,n)for _,r in ipairs(d[c])do if r['.name']==n then return r end end end
local function auth(d)d.kernel[dev]=true;d.live[id]={status='OK',device=dev,safe=true,ipv4={'192.0.2.10/24'},ipv6={'2001:db8:1::4/64'}};return d end
local function apply(d,p)for _,o in ipairs(p.ops)do assert(o.config~='firewall');local r=get(d,o.config,o.section);if o.op=='add'then assert(not r);d[o.config][#d[o.config]+1]=sec(o.type,o.section,cp(o.values));elseif o.op=='set'then assert(r);for k,v in pairs(o.values)do r[k]=cp(v)end elseif o.op=='delopt'then assert(r);r[o.option]=nil elseif o.op=='delete'then assert(r);for i,t in ipairs(d[o.config])do if t==r then table.remove(d[o.config],i);break end end else error('unexpected op')end end;return d end
local function op(p,c)for _,o in ipairs(p.ops)do if o.config==c then return true end end return false end
local function plan(d,a,extra)local r={action=a,id=id};for k,v in pairs(extra or {})do r[k]=v end;return P.plan(d,r)end
local function deny(d,a,extra,code)local ok,e=pcall(plan,d,a,extra);assert(not ok and e==code,tostring(e)..' expected '..code)end
local function conf(d,want)return plan(d,'configure',{interface=alias,dns=want})end
-- Authorization deferred, never guess a device. Join with new requested name
-- creates persistent intent only until the real device appears.
local d=base();local p=conf(d,true);assert(op(p,'ponwrt_zt') and not op(p,'network') and not op(p,'dhcp'));apply(d,p);assert(not P.view(d).networks[1].auto_ready);deny(d,'bind',nil,'not_authorized');d.live[id]={status='ACCESS_DENIED',device=dev,safe=false};assert(not P.view(d).networks[1].auto_ready);deny(d,'bind',nil,'not_authorized')
auth(d);assert(P.view(d).networks[1].auto_ready);p=plan(d,'bind');assert(p.verify.interface==alias and p.verify.device==dev and p.verify.dns);assert(op(p,'network') and not op(p,'dhcp') and not op(p,'zerotier'));apply(d,p);assert(get(d,'network',alias).proto=='none' and get(d,'network',alias).device==dev and get(d,'network',alias).ponwrt_zt_owner==id);assert(not plan(d,'bind').change);assert(not P.view(d).networks[1].bound and P.view(d).networks[1].configured);d.netifd={[alias]={up=true,proto='none',device=dev}};assert(P.view(d).networks[1].bound and P.view(d).networks[1].ipv6[1]=='2001:db8:1::4/64');assert(not get(d,'dhcp','cfg0001').interface)
p=plan(d,'leave');apply(d,p);assert(not get(d,'network',alias) and get(d,'zerotier','n').enabled=='0' and get(d,'ponwrt_zt',owner).interface==alias and not get(d,'dhcp','cfg0001').interface)
print('PASS deferred authorization, actual alias binding, DNS default unchanged, idempotence, owned leave')
-- Explicit allowlist: append just one alias then leave only removes that
-- owned element and preserves existing/manual subsequent entries, never widen.
d=auth(base());get(d,'dhcp','cfg0001').interface={'lan','guest_custom'};p=conf(d,true);assert(p.verify.dns and p.verify.dns_sid=='cfg0001');apply(d,p);local x=get(d,'dhcp','cfg0001');assert(table.concat(x.interface,',')=='lan,guest_custom,studiozt');assert(get(d,'ponwrt_zt',owner).dns_owner=='cfg0001');x.interface[#x.interface+1]='manual';apply(d,plan(d,'delete'));assert(table.concat(x.interface,',')=='lan,guest_custom,manual' and not get(d,'network',alias) and not get(d,'zerotier','n') and not get(d,'ponwrt_zt',owner))
-- Pre-existing explicit item is not owned or deleted.
d=auth(base());get(d,'dhcp','cfg0001').interface={'lan',alias};p=conf(d,true);assert(not op(p,'dhcp'));apply(d,p);assert(not get(d,'ponwrt_zt',owner).dns_owner);apply(d,plan(d,'delete'));assert(table.concat(get(d,'dhcp','cfg0001').interface,',')=='lan,studiozt')
print('PASS whitelist exact append/cleanup, unrelated and preexisting DNS retained')
-- Explicit exclusion, multiple instances, fixed listen addresses, malformed
-- scalar lists and unsafe default local-service settings fail closed.
for _,v in ipairs({alias,dev})do d=auth(base());get(d,'dhcp','cfg0001').notinterface={v};deny(d,'configure',{interface=alias,dns=true},'dns_excluded')end
d=auth(base());d.dhcp[#d.dhcp+1]=sec('dnsmasq','other',{interface={'lan'}});deny(d,'configure',{interface=alias,dns=true},'dns_multiple')
d=auth(base());get(d,'dhcp','cfg0001').interface='lan';deny(d,'configure',{interface=alias,dns=true},'dns_custom')
d=auth(base());get(d,'dhcp','cfg0001').listen_address={'10.0.0.1'};deny(d,'configure',{interface=alias,dns=true},'dns_custom')
d=auth(base());get(d,'dhcp','cfg0001').localservice='0';deny(d,'configure',{interface=alias,dns=true},'dns_default_unsafe');deny(d,'configure',{interface=alias,dns=false},'dns_default_unsafe')
print('PASS DNS explicit exclusion/custom/multiple unsafe scopes denied')
-- Collision and owner tamper cases: fail rather than overwrite/delete.
for _,v in ipairs({'wan','wan6','lan','pon81','loopback','br_lan'})do d=auth(base());deny(d,'configure',{interface=v,dns=false},'bad_interface')end
d=auth(base());d.kernel[alias]=true;deny(d,'configure',{interface=alias,dns=false},'interface_conflict')
d=auth(base());d.network[#d.network+1]=sec('interface',alias,{proto='none',device=dev});deny(d,'configure',{interface=alias,dns=false},'interface_conflict')
d=auth(base());d.firewall[#d.firewall+1]=sec('zone','other',{network={alias}});deny(d,'configure',{interface=alias,dns=false},'interface_referenced')
d=auth(base());d.dhcp[#d.dhcp+1]=sec('dhcp','other',{interface=alias});deny(d,'configure',{interface=alias,dns=false},'interface_referenced')
d=auth(base());get(d,'dhcp','cfg0001').interface={'lan'};apply(d,conf(d,true));get(d,'network',alias).metric='12';deny(d,'delete',nil,'managed_modified')
d=auth(base());get(d,'dhcp','cfg0001').interface={'lan'};apply(d,conf(d,true));get(d,'dhcp','cfg0001').interface={alias};deny(d,'delete',nil,'dns_last_interface')
d=auth(base());apply(d,conf(d,false));d.live[id].device='ztdifferent';d.kernel.ztdifferent=true;deny(d,'bind',nil,'device_changed')
print('PASS reserved/conflicting interface, external references, tamper, last-list and changed-device denial')
-- Clean a genuinely selected orphan without touching unrelated native data.
d=auth(base());get(d,'dhcp','cfg0001').interface={'lan'};apply(d,conf(d,true));table.remove(d.zerotier,2);assert(#P.view(d).orphans==1);apply(d,plan(d,'orphan_cleanup'));assert(not get(d,'network',alias) and table.concat(get(d,'dhcp','cfg0001').interface,',')=='lan')
-- Add another network disabled with intent, existing native rows unchanged.
d=base();table.remove(d.zerotier,2);p=plan(d,'add',{interface=alias,dns=true});apply(d,p);assert(get(d,'zerotier','ponwrt_zt_'..id).enabled=='0' and not op(p,'network'));assert(not P.view(d).networks[1].auto_ready);p=plan(d,'join');apply(d,p);assert(get(d,'zerotier','ponwrt_zt_'..id).enabled=='1' and not op(p,'network'))
print('PASS orphan cleanup and explicit disabled creation/join intent')

-- Existing advanced authorized network with an implicit no-protocol section,
-- native zone references and existing DNS scope: adopt without editing any of them.
d=auth(base());get(d,'zerotier','n').fw_allow_input='1'
d.network[#d.network+1]=sec('interface','existingzt',{device=dev,metric='12'})
d.firewall[#d.firewall+1]=sec('zone','mesh',{network={'existingzt'}})
get(d,'dhcp','cfg0001').interface={'lan','existingzt'}
d.netifd={existingzt={up=true,proto='none',device=dev,l3_device=dev}}
local v=P.view(d).networks[1];assert(v.interface=='existingzt' and v.bound and v.native and v.can_configure and not v.auto_ready and not v.safe)
p=plan(d,'configure',{interface='existingzt'});assert(p.verify.dns and not op(p,'network') and not op(p,'dhcp') and not op(p,'zerotier'))
apply(d,p);assert(get(d,'ponwrt_zt',owner).adopted=='1' and not get(d,'ponwrt_zt',owner).dns_owner)
apply(d,plan(d,'delete'));assert(get(d,'network','existingzt').metric=='12' and table.concat(get(d,'dhcp','cfg0001').interface,',')=='lan,existingzt')
-- Legacy ifname is exact, must have runtime no-protocol, multiple candidates explicitly selected.
d=auth(base());d.network[#d.network+1]=sec('interface','oldzt',{ifname=dev,proto='none'})
d.network[#d.network+1]=sec('interface','otherzt',{device=dev})
d.netifd={oldzt={up=true,proto='none',device=dev},otherzt={up=true,proto='none',device=dev}}
v=P.view(d).networks[1];assert(#v.candidates==2 and not v.interface and v.can_configure)
deny(d,'configure',{interface='newzt'},'choose_existing')
get(d,'dhcp','cfg0001').interface={'lan'};p=plan(d,'configure',{interface='oldzt',dns=false});assert(p.verify.dns and op(p,'dhcp') and not op(p,'network'));apply(d,p)
assert(table.concat(get(d,'dhcp','cfg0001').interface,',')=='lan,oldzt')
apply(d,plan(d,'configure',{interface='otherzt'}));assert(get(d,'network','oldzt') and get(d,'network','otherzt') and table.concat(get(d,'dhcp','cfg0001').interface,',')=='lan,otherzt')
d=auth(base());d.network[#d.network+1]=sec('interface','wrongzt',{device=dev});d.netifd={wrongzt={up=true,proto='dhcp',device=dev}}
assert(#P.view(d).networks[1].candidates==0);deny(d,'configure',{interface='wrongzt'},'interface_conflict')
print('PASS authorized advanced native reuse, missing proto/legacy ifname, mandatory DNS, multiple candidates, native preservation and runtime mismatch')
