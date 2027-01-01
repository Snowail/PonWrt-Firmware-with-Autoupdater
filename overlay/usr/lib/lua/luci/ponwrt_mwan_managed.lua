-- SPDX-License-Identifier: MIT
-- Candidate transaction model. All I/O injected, and each persistent phase
-- precedes the destructive operation which can be replayed after reboot.
local M={}
local policy=require'luci.ponwrt_multiwan'
local names={'flow_offloading','flow_offloading_hw'}
local function keys(x,allowed)
 if type(x)~='table' then return false end
 for k in pairs(x) do if not allowed[k] then return false end end
 return true
end
local function field(x)
 return keys(x,{present=true,value=true}) and type(x.present)=='boolean' and
  ((not x.present and x.value==nil) or (x.present and (x.value=='0' or x.value=='1')))
end
local function fields(x)
 return keys(x,{flow_offloading=true,flow_offloading_hw=true}) and field(x.flow_offloading) and field(x.flow_offloading_hw)
end
local function eq(a,b)
 if not fields(a) or not fields(b) then return false end
 for _,k in ipairs(names) do
  if a[k].present~=b[k].present or a[k].value~=b[k].value then return false end
 end
 return true
end
M.equal=eq
local function hex(x,n) return type(x)=='string' and #x==n and x:match('^[0-9a-f]+$')~=nil end
local function normalized(q)
 if not policy.validate(q) or not q.enabled or not policy.dual(q) then return nil end
 local out={enabled=true,mode=q.mode,carrier_preference=q.carrier_preference==true,links={},rules={}}
 for _,l in ipairs(q.links) do
  if l.interface~='wan' and l.interface~='ponwrt_cellular' and not l.interface:match('^wan_lan[234]$') then return nil end
  out.links[#out.links+1]={interface=l.interface,weight=l.weight,priority=l.priority,carrier=l.carrier or 'other'}
 end
 table.sort(out.links,function(a,b)return a.interface<b.interface end)
 return out
end
M.normalize=normalized
function M.same_policy(a,b)
 a,b=normalized(a),normalized(b)
 if not a or not b or a.mode~=b.mode or a.carrier_preference~=b.carrier_preference then return false end
 for i=1,2 do
  for _,k in ipairs{'interface','weight','priority','carrier'} do
   if a.links[i][k]~=b.links[i][k] then return false end
  end
 end
 return true
end
local phases={prepared=true,['waiting-idle']=true,activating=true,active=true,['restore-pending']=true,['restoring-native']=true,conflict=true}
function M.valid(t)
 if not keys(t,{schema=true,generation=true,board=true,phase=true,request=true,firewall=true,reason=true}) or t.schema~='graphite-mwan-offload-v1' or t.board~='nokia,xg-040g-md-ubi' or not hex(t.generation,32) or not phases[t.phase] then return false end
 if not keys(t.request,{prior_policy_sha256=true,policy=true}) or not hex(t.request.prior_policy_sha256,64) or not normalized(t.request.policy) then return false end
 if not keys(t.firewall,{defaults_section=true,prior=true,effective=true}) or not policy.name(t.firewall.defaults_section) or not fields(t.firewall.prior) or not fields(t.firewall.effective) then return false end
 return t.firewall.prior.flow_offloading.value=='1' and t.firewall.prior.flow_offloading_hw.value=='1' and
  t.firewall.effective.flow_offloading.value=='0' and t.firewall.effective.flow_offloading_hw.value=='0'
end
function M.create(generation,priorHash,q,section,prior)
 local t={schema='graphite-mwan-offload-v1',generation=generation,board='nokia,xg-040g-md-ubi',phase='prepared',
  request={prior_policy_sha256=priorHash,policy=normalized(q)},
  firewall={defaults_section=section,prior=prior,effective={flow_offloading={present=true,value='0'},flow_offloading_hw={present=true,value='0'}}}}
 return M.valid(t) and t or nil
end
local function phase(io,t,next,why)
 t.phase=next;t.reason=why
 if not io.put(t) then return nil,'journal-write' end
 return t
end
local function conflict(io,t,why)
 phase(io,t,'conflict',why)
 return nil,why
end
-- Call before firewall is started; this never reloads firewall or mutates
-- policy, and refuses unrelated values. Native defaults remain disabled
-- across boot until the normal engine has reconciled ownership.
function M.boot(io,t)
 if not M.valid(t) or not io.board() or t.phase=='conflict' then return nil,'journal-conflict' end
 local current=io.fields(t.firewall.defaults_section)
 if not current then return conflict(io,t,'firewall-conflict') end
 if (t.phase=='prepared' or t.phase=='waiting-idle') and io.hash()~=t.request.prior_policy_sha256 then return conflict(io,t,'policy-conflict') end
 if t.phase=='active' and not M.same_policy(io.policy(),t.request.policy) then return conflict(io,t,'active-conflict') end
 if (t.phase=='restore-pending' or t.phase=='restoring-native') and eq(current,t.firewall.prior) then return true end
 if eq(current,t.firewall.effective) then return true end
 if not eq(current,t.firewall.prior) then return conflict(io,t,'firewall-conflict') end
 if not io.cas(t.firewall.defaults_section,current,t.firewall.effective) then return nil,'firewall-write' end
 return true
end
-- prepare/replay live acquisition; no policy activation before proof.
function M.step(io,t)
 if not M.valid(t) or not io.board() or t.phase=='conflict' then return nil,'journal-conflict' end
 if t.phase=='restore-pending' or t.phase=='restoring-native' then return nil,'restore-pending' end
 local current=io.fields(t.firewall.defaults_section)
 if not current then return conflict(io,t,'firewall-conflict') end
 if t.phase=='active' then
  if not eq(current,t.firewall.effective) or not M.same_policy(io.policy(),t.request.policy) then return conflict(io,t,'active-conflict') end
  return t,'active'
 end
 if t.phase=='prepared' then
  if not eq(current,t.firewall.prior) and not eq(current,t.firewall.effective) then return conflict(io,t,'firewall-conflict') end
  if io.hash()~=t.request.prior_policy_sha256 then return conflict(io,t,'policy-conflict') end
  if not phase(io,t,'waiting-idle') then return nil,'journal-write' end
 end
 if t.phase=='waiting-idle' then
  if not eq(current,t.firewall.prior) and not eq(current,t.firewall.effective) then return conflict(io,t,'firewall-conflict') end
  if io.hash()~=t.request.prior_policy_sha256 then return conflict(io,t,'policy-conflict') end
  if eq(current,t.firewall.prior) and not io.cas(t.firewall.defaults_section,current,t.firewall.effective) then return nil,'firewall-write' end
  if not io.native_off() and (not io.reload() or not io.native_off()) then return nil,'firewall-sync' end
  if not io.idle() then return t,'waiting-idle' end
  if not phase(io,t,'activating') then return nil,'journal-write' end
 end
 if t.phase=='activating' then
  if not eq(io.fields(t.firewall.defaults_section),t.firewall.effective) or not io.native_off() then return conflict(io,t,'firewall-conflict') end
  -- Replay crash between normal save and active journal commit.
  -- No scoped flow can exist until the active phase is durable.
  if not io.idle() then return nil,'activation-pending' end
  if not M.same_policy(io.policy(),t.request.policy) then
   if io.hash()~=t.request.prior_policy_sha256 or not io.idle() then return nil,'activation-pending' end
   if not io.activate(t.request.policy) then return nil,'activation-pending' end
  end
  if not M.same_policy(io.policy(),t.request.policy) then return nil,'activation-pending' end
  if not phase(io,t,'active') then return nil,'journal-write' end
  return t,'active'
 end
 return nil,'invalid'
end
function M.restore(io,t)
 if not M.valid(t) or not io.board() or t.phase=='conflict' then return nil,'journal-conflict' end
 local current=io.fields(t.firewall.defaults_section)
 if not current or not eq(current,t.firewall.prior) and not eq(current,t.firewall.effective) then return conflict(io,t,'firewall-conflict') end
 -- Cancel before any UCI write, while original native flows are legitimate.
 if t.phase=='prepared' and eq(current,t.firewall.prior) and io.hash()==t.request.prior_policy_sha256 and not io.policy().enabled then
  if not io.remove() then return nil,'journal-write' end
  return true,'restored'
 end
 if t.phase~='restore-pending' and t.phase~='restoring-native' and not phase(io,t,'restore-pending') then return nil,'journal-write' end
 if t.phase=='restore-pending' then
  -- io.cleanup must fence scoped PPE, prove idle and remove only owned
  -- policy resources. It is idempotent. Never restore normal offload first.
  if not io.cleanup() then return t,'restore-pending' end
  if not phase(io,t,'restoring-native') then return nil,'journal-write' end
 end
 -- After durable cleanup proof, native flowtables can legitimately exist
 -- following a partial reload/crash. Do not require hardware idle again.
 if not io.cleanup_done() then return nil,'restore-conflict' end
 if eq(current,t.firewall.effective) and not io.cas(t.firewall.defaults_section,current,t.firewall.prior) then return nil,'firewall-write' end
 if not io.native_restored() and (not io.reload() or not io.native_restored()) then return nil,'firewall-sync' end
 if not eq(io.fields(t.firewall.defaults_section),t.firewall.prior) then return nil,'firewall-conflict' end
 if not io.remove() then return nil,'journal-write' end
 return true,'restored'
end
return M
