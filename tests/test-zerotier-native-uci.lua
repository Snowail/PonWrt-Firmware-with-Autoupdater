-- Test real pinned libuci parsing and committing/reverting a private fixture,
-- not /etc/config; RPC timeout and rollback scope are covered separately.
local overlay,root,fixture=arg[1],arg[2],arg[3]
package.path=overlay..'/usr/lib/lua/?.lua;'..package.path
package.cpath=root..'/usr/lib/lua/?.so;'..package.cpath
local P,U=require'luci.ponwrt_ztplan',require'uci'
local id='0123456789abcdef';local dev='ztfixture';local name='existingzt'
local files={
 zerotier="config zerotier 'global'\n option enabled '1'\nconfig network 'mesh'\n option id '"..id.."'\n option enabled '1'\n option fw_allow_input '1'\n",
 ponwrt_zt="config globals 'global'\n option schema '1'\n",
 network="config interface 'lan'\n option proto 'static'\n option device 'br-lan'\nconfig interface '"..name.."'\n option device '"..dev.."'\n option metric '12'\n",
 dhcp="config dnsmasq 'dns'\n option localservice '1'\n list interface 'lan'\n",
 firewall="config zone 'mesh'\n list network '"..name.."'\n"
}
for conf,data in pairs(files) do local f=assert(io.open(fixture..'/'..conf,'w'));assert(f:write(data));assert(f:close())end
local c=U.cursor(fixture,fixture..'/delta')
local function inventory()
 local d={kernel={[dev]=true},live={[id]={status='OK',safe=true,device=dev}},netifd={[name]={up=true,proto='none',device=dev,l3_device=dev}}}
 for k in pairs(files)do d[k]={};assert(c:foreach(k,nil,function(r)d[k][#d[k]+1]=r end))end
 return d
end
local d=inventory();local row=P.view(d).networks[1];assert(row.native and row.bound and row.can_configure and row.interface==name)
local p=P.plan(d,{action='configure',id=id,interface=name});assert(p.verify.dns and #p.ops>0)
for _,o in ipairs(p.ops)do
 assert(o.config=='dhcp' or o.config=='ponwrt_zt')
 if o.op=='add' then assert(c:set(o.config,o.section,o.type)) end
 for k,v in pairs(o.values or {})do assert(c:set(o.config,o.section,k,v)) end
 assert(c:save(o.config))
end
assert(c:get('network',name,'proto')==nil and c:get('network',name,'metric')=='12')
local v=c:get('dhcp','dns','interface');assert(type(v)=='table' and #v==2 and v[1]=='lan' and v[2]==name)
assert(c:revert('dhcp') and c:revert('ponwrt_zt'));c=U.cursor(fixture,fixture..'/delta')
v=c:get('dhcp','dns','interface');assert(#v==1 and v[1]=='lan' and not c:get('ponwrt_zt','z_'..id))
for k,data in pairs(files)do local f=assert(io.open(fixture..'/'..k,'r'));assert(f:read('*a')==data);f:close()end
print('PASS pinned real ARM64 libuci: implicit proto native association, mandatory exact list append, isolated UCI staging/revert, all committed files unchanged')
