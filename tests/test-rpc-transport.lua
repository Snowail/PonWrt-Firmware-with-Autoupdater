-- No hardware, native target Lua JSON and exact shared transport parser.
package.path='overlay/usr/lib/lua/?.lua;'..package.path
local R=require('luci.ponwrt_rpc');local J=require('luci.jsonc');local sid=string.rep('a',32)
assert(R.clean(J.parse('{}'),{}))
local q=R.clean(J.parse('{"ubus_rpc_session":"'..sid..'","state":"complete"}'),{state=''})
assert(q and q.state=='complete' and q.ubus_rpc_session==nil)
for _,v in ipairs({{}, {ubus_rpc_session='short'}, {ubus_rpc_session=string.rep('z',32)}, {ubus_rpc_session=true}, {ubus_rpc_session=sid,unexpected='x'}, {ubus_rpc_session=sid,state=1}, {['ubus-rpc-session']=sid}}) do
 if next(v) then assert(not R.clean(v,{state=''})) end
end
assert(not R.clean('bad',{}))
print('PASS exact 32-hex ubus transport ignored as authority; malformed/unknown/wrong types/alias rejected')
