local M=require'luci.ponwrt_mwan_managed'
local q={enabled=true,mode='weighted',carrier_preference=false,links={{interface='wan',weight=3,priority=1},{interface='ponwrt_cellular',weight=1,priority=2}},rules={}}
local sha=string.rep('a',64)
local prior={flow_offloading={present=true,value='1'},flow_offloading_hw={present=true,value='1'}}
local function new()
 local t=assert(M.create(string.rep('b',32),sha,q,'cfg001',prior))
 local state={fields=prior,hash=sha,native=false,idle=false,q={enabled=false},log={}}
 local function event(x) state.log[#state.log+1]=x end
 local io={board=function() return true end,put=function(t) event(t.phase);return true end,
 fields=function()return state.fields end,hash=function()return state.hash end,
 policy=function()return state.q end,native_off=function()return state.native end,
 idle=function()return state.idle end,
 cas=function(_,old,new) assert(M.equal(old,state.fields));state.fields=new;event('cas');return true end,
 reload=function()state.native=state.fields.flow_offloading.value=='0';event('reload');return true end,
 activate=function(q) assert(state.idle and state.native);state.q=q;event('activate');return true end,
 cleanup=function()event('cleanup');if not state.idle then return false end;state.q={enabled=false};return true end,
 cleanup_done=function()return not state.q.enabled end, native_restored=function()return not state.native end, remove=function()event('remove');return true end}
 return t,state,io
end
local t,s,io=new()
local v,why=M.step(io,t);assert(v and why=='waiting-idle' and not s.q.enabled)
assert(table.concat(s.log,',')=='waiting-idle,cas,reload')
s.idle=true;v,why=M.step(io,t);assert(v and why=='active' and s.q.enabled)
assert(table.concat(s.log,','):find('activating,activate,active',1,true))
s.idle=false;v,why=M.restore(io,t);assert(v and why=='restore-pending' and s.fields.flow_offloading.value=='0')
s.idle=true;v,why=M.restore(io,t);assert(v==true and why=='restored' and M.equal(s.fields,prior))
assert(table.concat(s.log,','):find('cleanup,restoring-native,cas,reload,remove',1,true))
t,s,io=new();assert(M.boot(io,t));assert(s.fields.flow_offloading.value=='0' and not s.q.enabled)
s.native=true;s.idle=true;assert(M.step(io,t));assert(t.phase=='active')
t,s,io=new();s.fields={flow_offloading={present=false},flow_offloading_hw={present=true,value='1'}}
assert(not M.boot(io,t));assert(t.phase=='conflict' and s.fields.flow_offloading.present==false)
t,s,io=new();s.hash=string.rep('f',64);assert(not M.step(io,t) and t.phase=='conflict')
t,s,io=new();s.idle=true;local original=io.put;io.put=function(j)if j.phase=='active' then return false end return original(j) end
assert(not M.step(io,t));assert(s.q.enabled);t.phase='activating';io.put=original
assert(M.step(io,t));assert(t.phase=='active')
assert(not M.create(string.rep('b',32),sha,q,'cfg001',{flow_offloading={present=false},flow_offloading_hw={present=false}}))
t,s,io=new();assert(M.restore(io,t));assert(table.concat(s.log,',')=='remove')
-- Crash after cleanup, CAS and reload succeeded but journal unlink failed:
t,s,io=new();s.idle=true;assert(M.step(io,t));local r=io.remove;io.remove=function()return false end
assert(not M.restore(io,t));assert(t.phase=='restoring-native' and not s.q.enabled and M.equal(s.fields,prior))
io.remove=r;s.idle=false;assert(M.restore(io,t));assert(M.equal(s.fields,prior))
local e={enabled=true,mode='weighted',links={{interface='wan',weight=3,priority=1},{interface='wan_lan2',weight=1,priority=2}},rules={}}
assert(M.create(string.rep('b',32),sha,e,'cfg001',prior))
e.links[2].interface='wan_lan1';assert(not M.create(string.rep('b',32),sha,e,'cfg001',prior))
e.links[2].interface='wan_lan5';assert(not M.create(string.rep('b',32),sha,e,'cfg001',prior))
print('PASS managed scope, idle gate, durable phases, exact CAS, boot, restore, conflicts and activation replay')
