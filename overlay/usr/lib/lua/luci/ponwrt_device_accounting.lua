-- SPDX-License-Identifier: MIT
-- Root-local, opt-in G2 device-owner statistics; not a traffic total.
local M={}
local SCHEMA='graphite-qdma-g2-device-v1'
local SCOPE='routed_ipv4_nat_pon_lan1_hw'
local CAPACITY=96
local PERIOD,REGISTER,MAX_ADD=5,30,4
local ADD='/sys/kernel/debug/ppe/qdma_g2_devices_add'
local READ='/sys/kernel/debug/ppe/qdma_g2_devices'
local ROOT='/tmp/ponwrt-device-accounting'
local function uint(s)
 if type(s)~='string' or #s<1 or #s>20 or not s:match('^%d+$') then return nil end
 s=s:gsub('^0+','');if s=='' then s='0' end
 if #s==20 and s>'18446744073709551615' then return nil end
 return s
end
local function mac(v)
 if type(v)~='string' or not v:match('^[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]$') or v=='00:00:00:00:00:00' or tonumber(v:sub(1,2),16)%2~=0 then return nil end
 return v
end
local function ipv4(v)
 if type(v)~='string' or #v>15 then return nil end
 local a,b,c,d=v:match('^(%d+)%.(%d+)%.(%d+)%.(%d+)$')
 if not a then return nil end
 a,b,c,d=tonumber(a),tonumber(b),tonumber(c),tonumber(d)
 if math.max(a,b,c,d)>255 or table.concat({a,b,c,d},'.')~=v then return nil end
 return a*16777216+b*65536+c*256+d, a==10 or a==172 and b>=16 and b<=31 or a==192 and b==168
end
local function has(v,s)if type(v)=='string' then return v==s end;for _,x in ipairs(type(v)=='table' and v or {})do if x==s then return true end end end
function M.parse(text)
 if type(text)~='string' or #text>49152 or text:sub(-1)~='\n' or text:find('\n\n',1,true) then return nil end
 local lines={};for l in text:gmatch('([^\n]+)\n')do lines[#lines+1]=l end
 if lines[1]~='schema '..SCHEMA or lines[2]~='scope '..SCOPE then return nil end
 if not lines[3] then return nil end
 local epoch,state,count=lines[3]:match('^epoch (%d+) state ([a-z]+) owners (%d+) capacity 96$')
 epoch,count=uint(epoch),tonumber(count)
 if not epoch or not count or count>CAPACITY or #lines~=3+count*2 or not({valid=true,invalid=true,disabled=true})[state] or state=='disabled' and (epoch~='0' or count~=0) or state=='valid' and (epoch=='0' or count==0) then return nil end
 local rows,bySlot={},{}
 for i=4,#lines do
  local m,slot,dir,tail=lines[i]:match('^owner ([0-9a-f:]+) slot (%d+) direction ([a-z]+) (.+)$')
  m,slot=mac(m),tonumber(slot)
  if not m or not slot or slot<1 or slot>CAPACITY or not(dir=='up' or dir=='down') or bySlot[slot] and bySlot[slot]~=m then return nil end
  local row=rows[m] or {mac=m,slot=slot,seen={}}
  if row.slot~=slot or row.seen[dir] then return nil end
  row.seen[dir]=true;rows[m]=row;bySlot[slot]=m
  if tail~='unknown' then
   local b,p=tail:match('^measured bytes (%d+) packets (%d+)$');b,p=uint(b),uint(p)
   if state~='valid' or not b or not p then return nil end
   row[dir..'_bytes']=b;row[dir..'_packets']=p
  end
 end
 local n=0;for _,r in pairs(rows)do if not r.seen.up or not r.seen.down then return nil end;r.seen=nil;n=n+1 end
 if n~=count then return nil end
 return {epoch=epoch,state=state,count=count,rows=rows,scope=SCOPE}
end
-- Candidate selection is independent of user topology/device labels. A
-- current REACHABLE neighbour and uniquely learned LAN1 MAC are required
-- for new registration. An already registered immutable receipt can still
-- be projected while the same unique neighbour is STALE, DELAY or PROBE.
-- Static IPv4 devices work without a DHCP lease; leases alone never qualify.
function M.plan(out,iface,neighbors)
 if type(out)~='table' or out.complete~=true or type(iface)~='table' or type(neighbors)~='table' then return {},{} end
 local lan,wan,ppp= nil,nil,0
 for _,i in ipairs(iface.interface or {})do
  if i.interface=='lan' then if lan then return {},{} end;lan=i end
  if i.up==true and i.proto=='pppoe' then ppp=ppp+1;if i.interface=='wan' then wan=i end end
 end
 if ppp~=1 or not wan or wan.l3_device~='pppoe-wan' or type(wan.device)~='string' or not(wan.device=='pon0' or wan.device:match('^pon0%.%d+$')) or not lan or lan.up~=true or lan.l3_device~='br-lan' then return {},{} end
 local a=lan['ipv4-address']
 if type(a)~='table' or #a~=1 then return {},{} end
 local addr,priv=ipv4(a[1].address);local mask=tonumber(a[1].mask)
 if not addr or not priv or not mask or mask<8 or mask>30 or mask%1~=0 then return {},{} end
 local block=2^(32-mask);local net=math.floor(addr/block)*block
 local byMac,byIp={},{}
 for _,n in ipairs(neighbors)do
  local m=mac(n.lladdr);local v,private_ip=ipv4(n.dst)
  if m and v and private_ip and n.dev=='br-lan' and v>net and v<net+block-1 and v~=addr then
   if byIp[n.dst] and byIp[n.dst]~=m then byIp[n.dst]=false elseif byIp[n.dst]==nil then byIp[n.dst]=m end
   local row=byMac[m] or {ips={},reachable={},projectable={},invalid={}};byMac[m]=row
   local ip=n.dst
   row.ips[ip]=true
   local state=type(n.state)=='string' and n.state or type(n.state)=='table' and #n.state==1 and n.state[1]
   local reachable=state=='REACHABLE'
   local projectable=reachable or state=='STALE' or state=='DELAY' or state=='PROBE'
   if not projectable then row.invalid[ip]=true
   else
    row.projectable[ip]=true
    if reachable then row.reachable[ip]=true end
   end
  end
 end
 local counts={};for _,d in ipairs(out.devices or {})do if mac(d.mac) then counts[d.mac]=(counts[d.mac] or 0)+1 end end
 local plan,current={},{}
 for _,d in ipairs(out.devices or {})do
  local m=mac(d.mac);local row=m and byMac[m]
  if row and counts[m]==1 and d.network=='lan' and d.device=='br-lan' and not d.ambiguous and not d.separate and not d.wifi and d.routerPort=='lan1' and type(d.ports)=='table' and #d.ports==1 and d.ports[1]=='lan1' and d.key=='br-lan/'..m then
   local ip,n=nil,0;for v in pairs(row.ips)do ip=v;n=n+1 end
   if n==1 and not row.invalid[ip] and row.projectable[ip] and byIp[ip]==m and has(d.ips,ip) then
    local item={mac=m,ip=ip,device=d.key}
    current[#current+1]=item
    if row.reachable[ip] then plan[#plan+1]=item end
   end
  end
 end
 table.sort(plan,function(a,b)return a.mac<b.mac end)
 table.sort(current,function(a,b)return a.mac<b.mac end)
 return plan,current
end
local function read(path,limit)
 local f=io.open(path,'r');if not f then return nil end
 local s=f:read(limit+1);f:close()
 return s and #s<=limit and s or nil
end
local function clock()
 local s=read('/proc/uptime',64);return tonumber(s and s:match('^[%d.]+'))
end
local function boot()
 local s=read('/proc/sys/kernel/random/boot_id',64)
 s=s and s:match('^([0-9a-f-]+)')
 return s and #s==36 and s or nil
end
local function enabled()
 local c=require('uci').cursor()
 return c:get('ponwrt_terminals','main','hardware_accounting')=='1'
end
local function exact_board()
 return read('/tmp/sysinfo/board_name',64)=='nokia,xg-040g-md-ubi\n'
end
local function read_kernel()
 return M.parse(read(READ,49152))
end
local function add(nixio,row)
 local fd=nixio.open(ADD,'w');if not fd then return false end
 local cmd=row.mac..' '..row.ip..' pppoe-wan'
 local n=fd:write(cmd);fd:close();return n==#cmd
end
local function private(fs,path,kind)
 local s=fs.lstat(path)
 return s and s.type==kind and s.uid==0 and s.gid==0 and s.modedec==(kind=='dir' and 700 or 600) and (kind=='dir' or s.nlink==1)
end
local function save(fs,J,path,value)
 local tmp=path..'.new'
 if fs.lstat(tmp) and not private(fs,tmp,'reg') then return false end
 local f=io.open(tmp,'w');if not f then return false end
 local ok=f:write(J.stringify(value));f:close()
 if not ok or not fs.chmod(tmp,'600') or not private(fs,tmp,'reg') then return false end
 return fs.rename(tmp,path)
end
-- Pure projection binds kernel owner MAC to a successful registration receipt
-- and to the currently verified neighbor+port mapping; unknown is never zero.
function M.project(kernel,receipts,plan,sampled)
 if not kernel or kernel.state~='valid' then return nil end
 local rows={}
 for _,d in ipairs(plan)do
  local r=kernel.rows[d.mac]
  if r and receipts[d.mac]==d.ip and (r.up_bytes~=nil or r.down_bytes~=nil) then
   rows[#rows+1]={device=d.device,mac=d.mac,slot=r.slot,up_bytes=r.up_bytes,down_bytes=r.down_bytes}
  end
 end
 return {scope=SCOPE,epoch=kernel.epoch,sampled=sampled,rows=rows}
end
function M.sample(out,iface,neighbors)
 local fs,N,J=require('nixio.fs'),require('nixio'),require('luci.jsonc')
 local status={available=false,enabled=false,state='unavailable'}
 if N.getuid()~=0 or not exact_board() or not fs.stat(READ) or not fs.stat(ADD) then return status end
 status.available=true;status.enabled=enabled()
 if not status.enabled then status.state='off';return status end
 fs.mkdir(ROOT,'700')
 if not private(fs,ROOT,'dir') then return status end
 local lock=ROOT..'/lock'
 if fs.lstat(lock) and not private(fs,lock,'reg') then return status end
 local fd=N.open(lock,'a','600');if not fd then return status end
 if not private(fs,lock,'reg') then fd:close();return status end
 if not fd:lock('tlock',0) then
  fd:close()
  local now,bid=clock(),boot();local file=ROOT..'/state'
  if not now or not bid or not private(fs,file,'reg') then return status end
  local raw=read(file,131072);local ok,state=pcall(J.parse,raw or '')
  if not ok or type(state)~='table' or state.boot~=bid or type(state.sampled)~='number' or now<state.sampled or now-state.sampled>=PERIOD or type(state.kernel)~='table' or type(state.receipts)~='table' then return status end
  status.state=state.kernel.state;status.owners=state.kernel.count;status.capacity=CAPACITY
  local _,current=M.plan(out,iface,neighbors)
  return status,M.project(state.kernel,state.receipts,current,state.sampled)
 end
 local ok,result,projection=pcall(function()
  local now,bid=clock(),boot();if not now or not bid then return status end
  local plan,current=M.plan(out,iface,neighbors)
  local file=ROOT..'/state'
  if fs.lstat(file) and not private(fs,file,'reg') then return status end
  local state={boot=bid,receipts={}}
  local raw=read(file,131072)
  if raw then local good,v=pcall(J.parse,raw);if good and type(v)=='table' and v.boot==bid and type(v.receipts)=='table' then state=v end end
  local kernel=state.kernel;local sampled=state.sampled
  if not kernel or type(sampled)~='number' or now<sampled or now-sampled>=PERIOD then
   kernel=read_kernel();sampled=now
   if not kernel then state.kernel=nil;state.sampled=nil;save(fs,J,file,state);return status end
   if state.epoch and state.epoch~=kernel.epoch and state.epoch~='0' then state.receipts={} end
   state.epoch=kernel.epoch;state.kernel=kernel;state.sampled=sampled
  end
  if kernel.state~='invalid' and #plan>0 and (not state.registered or now<state.registered or now-state.registered>=REGISTER) then
   state.registered=now
   local adds=0
   local first=type(state.cursor)=='number' and state.cursor>=1 and math.floor(state.cursor)%#plan+1 or 1
   for i=0,#plan-1 do
    if adds>=MAX_ADD then break end
    local index=(first+i-1)%#plan+1;local r=plan[index]
    state.cursor=index
    -- Never retry an immutable owner with a changed IPv4; wait for reboot.
    if state.receipts[r.mac]==nil and adds<MAX_ADD and (kernel.count<CAPACITY or kernel.rows[r.mac]) then
     adds=adds+1
     if add(N,r) then state.receipts[r.mac]=r.ip end
    end
   end
   if adds>0 then
    kernel=read_kernel();sampled=clock() or now
    if not kernel then state.kernel=nil;state.sampled=nil;save(fs,J,file,state);return status end
    if state.epoch and state.epoch~=kernel.epoch and state.epoch~='0' then state.receipts={} end
    state.epoch=kernel.epoch;state.kernel=kernel;state.sampled=sampled
   end
  end
  if not save(fs,J,file,state) then return status end
  status.state=kernel.state;status.owners=kernel.count;status.capacity=CAPACITY
  return status,M.project(kernel,state.receipts,current,sampled)
 end)
 fd:close()
 if ok then return result,projection end
 return status
end
return M
