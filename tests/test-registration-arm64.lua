assert(io.open('/fixture-only'),'fixture only')
local UC=require('uci');local real=require('ubus');local J=require('luci.jsonc')
package.loaded.ubus={connect=function()
 local c=assert(real.connect());return {call=function(_,o,m,a)
  if o=='network.interface.lan' then return {up=true,l3_device='br-lan'} end
  return c:call(o,m,a)
 end}
end}
local function call(m,a)
 local oa,oi,op=arg,io.read,print;local result
 arg={[1]=m};io.read=function()return J.stringify(a or {})end
 print=function(s)result=assert(J.parse(s))end
 dofile('/usr/libexec/ponwrt-wanvlan.lua');arg,io.read,print=oa,oi,op;return result
end
local function check(v)assert(v.ok,v.error);return v end
local function get(s,k) return UC.cursor():get('pon',s,k) end
local function set(s,k,v)local c=UC.cursor();assert(c:set('pon',s,k,v));assert(c:save('pon') and c:commit('pon')) end
local a=check(call('registration_status'))
assert(a.mode=='xgspon' and a.loid_supported and a.serial_supported and a.has_serial and a.has_registration and a.has_loid and a.has_loid_password)
assert(a.serial==nil and a.registration==nil and a.loid==nil and a.loid_password==nil)
assert(not J.stringify(a):find('fixture',1,true))
assert(not a.reboot_required)
assert(#a.optical_modes==5 and a.optical_modes[1]=='' and a.profiles.auto.serial_supported and a.profiles['epon-10g-1g'].loid_supported)
assert(not a.profiles['epon-10g-1g'].serial_supported)
assert(call('registration_save',{optical_mode='gpon'}).error=='registration_optical_mode')
assert(call('registration_save',{optical_mode='epon-10g-1g',registration='invalid'}).error=='registration_group')
assert(call('registration_save',{group='loid'}).error=='invalid')
assert(call('registration_save',{serial='bad'}).error=='registration_serial')
assert(call('registration_save',{loid=string.rep('a',25)}).error=='registration_value')
assert(call('registration_save',{registration='hex:bad'}).error=='registration_password')
local function auth()return get('line0_omci','auth_mode') or '' end
assert(auth()=='')
assert(not check(call('registration_save',{serial='',registration='',loid='',loid_password=''})).changed)
assert(auth()=='')
assert(check(call('registration_save',{serial='TEST01020304',registration='fixture-new'})).changed)
assert(get('line0','serial_number')=='TEST01020304' and get('line0','registration_id')=='text:fixture-new' and auth()=='password')
assert(get('line0','mode')=='xgspon' and get('line0_omci','loid')=='fixture-loid' and get('line0_omci','loid_password')=='fixture-pw' and get('line0_omci','vendor_id')=='SAME')
assert(check(call('registration_status')).reboot_required)
local s=check(call('registration_save',{serial='TESTAABBCCDD',loid='newloid'}));assert(s.changed and s.reboot_required and get('line0_omci','loid')=='newloid' and get('line0_omci','loid_password')=='fixture-pw' and get('line0','serial_number')=='TESTAABBCCDD' and get('line0','registration_id')=='text:fixture-new' and auth()=='loid')
assert(check(call('registration_save',{serial='TEST01020304'})).changed and auth()=='loid')
assert(check(call('registration_save',{optical_mode='xgpon'})).changed and auth()=='loid')
assert(check(call('registration_save',{registration='fixture-2',loid='both'})).changed and auth()=='')
assert(get('line0','registration_id')=='text:fixture-2' and get('line0_omci','loid')=='both' and get('line0_omci','loid_password')=='fixture-pw')
assert(check(call('registration_save',{registration='fixture-2'})).changed and auth()=='password')
assert(check(call('registration_save',{loid_password='newpw'})).changed and auth()=='loid')
assert(get('line0_omci','loid')=='both' and get('line0_omci','loid_password')=='newpw')
assert(check(call('registration_save',{registration='fixture-2',loid_password='newpw'})).changed and auth()=='')
assert(get('line0_oam','loid')=='epon-old')
assert(os.remove('/usr/share/ponwrt/pon-auth-mode-daemon-v1'))
assert(not check(call('registration_status')).mode_selectable)
assert(call('registration_save',{registration='fixture-late'}).error=='registration_mode_unavailable')
assert(check(call('registration_save',{serial='TESTAABBCCDD'})).changed and auth()=='')
assert(check(call('registration_save',{optical_mode='epon-10g-1g'})).changed);assert(get('line0','mode')=='epon-10g-1g');a=check(call('registration_status'));assert(a.loid_supported and not a.serial_supported)
assert(call('registration_save',{serial='TEST01020304'}).error=='registration_group')
assert(call('registration_save',{registration='fixture-3'}).error=='registration_group')
assert(check(call('registration_save',{loid='epon-new'})).ok)
assert(get('line0_oam','loid')=='epon-new' and get('line0_omci','loid')=='both')
set('line0_oam','operator','ieee');a=check(call('registration_status'));assert(not a.loid_supported and not a.serial_supported)
assert(call('registration_save',{loid='new'}).error=='registration_group')
local marker=assert(io.open('/usr/share/ponwrt/pon-auth-mode-daemon-v1','w'));marker:write('1\n');marker:close()
assert(check(call('registration_save',{optical_mode=''})).changed);assert((get('line0','mode') or '')=='' and auth()=='')
-- Fresh blank configuration leaves native default authentication untouched.
local c=UC.cursor();for _,v in ipairs({{'line0','serial_number'},{'line0','registration_id'},{'line0_omci','loid'},{'line0_omci','loid_password'}})do assert(c:delete('pon',v[1],v[2]))end;assert(c:save('pon') and c:commit('pon'))
assert(not check(call('registration_save',{})).changed and auth()=='')
assert(call('registration_save',{loid_password='alone'}).error=='registration_loid_required')
local dt='/sys/firmware/devicetree/base/soc/i2c@1/optical-front-end@50/compatible'
local f=assert(io.open(dt,'w'));f:write('fiberhome,hg5x-bosa\0airoha,paged-bosa\0');f:close()
a=check(call('registration_status'));assert(#a.optical_modes==3 and a.profiles.xgspon==nil)
assert(call('registration_save',{optical_mode='xgspon'}).error=='registration_optical_mode')
assert(os.remove(dt));a=check(call('registration_status'));assert(#a.optical_modes==0)
assert(call('registration_save',{optical_mode='xgpon'}).error=='registration_optical_mode')
assert(not next(UC.cursor():changes('pon')))
assert(UC.cursor():get('network','lan','device')=='br-lan')
print('PASS ARM64 native UCI isolated registration save/readback, method validation, OMCI/OAM scope, reboot marker, secret omission')
