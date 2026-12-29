#!/usr/bin/lua5.1
-- SPDX-License-Identifier: MIT
-- Narrow private-session native UCI transaction; no shell user parameters,
-- no service/whole-router restarts, no arbitrary UCI config or firewall writes.
local J,F,U,P=require('luci.jsonc'),require('nixio.fs'),require('ubus'),require('luci.ponwrt_ztplan')
local dir='/var/run/ponwrt-zerotier';local file=dir..'/active';local preview=dir..'/preview'
local function need(v,m)if not v then error(m,0)end return v end
local function rpc(c,obj,method,args)local rv,err=c:call(obj,method,args or {});need(not err,'rpc_'..method);return rv or {}end
local function valid32(x)return type(x)=='string' and #x==32 and x:match('^%x+$')end
local function valid_dev(x)return type(x)=='string' and #x>=3 and #x<=15 and x:match('^zt[%w]+$')end
local function valid_name(x)return type(x)=='string' and #x<=64 and x:match('^[%w_]+$')end
local function uptime()return math.floor(tonumber((F.readfile('/proc/uptime') or ''):match('^[%d.]+')) or 0)end
local function random32()local x=(F.readfile('/proc/sys/kernel/random/uuid') or ''):gsub('[%s%-]','');return need(valid32(x),'token') and x end
local function secure(p,t,mode,max)local s=F.lstat(p);return s and s.uid==0 and s.type==t and s.modedec==mode and (t~='reg' or s.nlink==1 and s.size<=(max or 8192))end
local function ensure_dir()if not F.lstat(dir)then need(F.mkdir(dir,'700'),'state')end;need(secure(dir,'dir',700),'state')end
local function read_state(path)
 if not F.lstat(dir)then return nil end;need(secure(dir,'dir',700),'state');if not F.lstat(path)then return nil end
 need(secure(path,'reg',600,8192),'state');local t=J.parse(F.readfile(path) or '')
 need(type(t)=='table' and valid32(t.token) and type(t.until_)=='number','state')
 if t.until_<=uptime()then F.unlink(path);return nil end;return t
end
local function save_state(path,t)
 ensure_dir();if F.lstat(path)then need(secure(path,'reg',600,8192) and F.unlink(path),'state')end
 local raw=J.stringify(t);need(#raw<=8192,'state');local f=need(io.open(path,'w'),'state');need(f:write(raw) and f:close() and secure(path,'reg',600,8192),'state')
end
-- All arguments are fixed literals or strict kernel ZT device names validated
-- above. Exit marker distinguishes an empty valid route list from a failed ip.
local function output(cmd,max)
 local f=io.popen(cmd.." 2>/dev/null; r=$?; printf '\\nPONWRT_RC:%s\\n' \"$r\"",'r');if not f then return nil end
 local v=f:read(max+1) or '';f:close();if #v>max then return nil end
 local out,rc=v:match('^(.*)\nPONWRT_RC:(%d+)\n$');return rc=='0' and out or nil
end
local function kernel()
 local list={};local it=F.dir('/sys/class/net');if it then for n in it do if #n<=15 and n:match('^[%w_.-]+$')then list[n]=true end end end;return list
end
local function number_prefix(x,max)return type(x)=='number' and x>=0 and x<=max and x==math.floor(x)end
local function live_networks(k)
 -- Actual native 1.16.2 CLI supports -j listnetworks and exposes nwid and
 -- portDeviceName (used by the shipped zerotier-fw4 itself). Never guess.
 local raw=output('/usr/bin/timeout --signal=TERM --kill-after=1 4 /usr/bin/zerotier-cli -j listnetworks',131072)
 local rows=raw and J.parse(raw);if type(rows)~='table' or #rows>32 then return {},false end
 local live,seen={},{}
 for _,r in ipairs(rows)do
  if type(r)=='table' and type(r.nwid)=='string' and #r.nwid==16 and r.nwid:match('^%x+$') then
   local id=r.nwid:lower();local st=type(r.status)=='string' and r.status:match('^[A-Z_]+$') and #r.status<=40 and r.status or 'unknown'
   if live[id]then live[id].safe=false;live[id].status='duplicate';else
    local item={status=st,ipv4={},ipv6={},safe=false};live[id]=item
    local dev=r.portDeviceName
    if valid_dev(dev) and k[dev] and F.stat('/sys/class/net/'..dev,'type')=='dir' then
     item.device=dev
     if seen[dev]then item.status='duplicate';seen[dev].safe=false;seen[dev].status='duplicate' else seen[dev]=item end
     if item.status=='OK' then
      local r4=output('/sbin/ip -j -4 route show table all default dev '..dev,16384);local r6=output('/sbin/ip -j -6 route show table all default dev '..dev,16384)
      local a4,a6=r4 and J.parse(r4),r6 and J.parse(r6)
      local a=output('/sbin/ip -j address show dev '..dev,32768);local addresses=a and J.parse(a)
      if type(a4)=='table' and not next(a4) and type(a6)=='table' and not next(a6) and type(addresses)=='table' and #addresses==1 and addresses[1].ifname==dev then
       item.safe=true
       for _,x in ipairs(addresses[1].addr_info or {})do if type(x['local'])=='string' and #x['local']<=64 then
        if x.family=='inet' and x['local']:match('^[%d.]+$') and number_prefix(x.prefixlen,32)then item.ipv4[#item.ipv4+1]=x['local']..'/'..x.prefixlen
        elseif x.family=='inet6' and x.scope~='link' and not x['local']:lower():match('^fe[89ab]') and x['local']:match('^[%x:.]+$') and number_prefix(x.prefixlen,128)then item.ipv6[#item.ipv6+1]=x['local']..'/'..x.prefixlen end
       end end
      else item.status='unsafe_device' end
     end
    end
   end
  end
 end
 return live,true
end
local function runtime_dns(c,rows,live)
 local rv=rpc(c,'service','list',{name='dnsmasq'});local service=rv.dnsmasq
 local out={}
 for _,r in ipairs(rows)do if r['.type']=='dnsmasq' and valid_name(r['.name'])then
  local sid=r['.name'];out[sid]={};local path='/var/etc/dnsmasq.conf.'..sid;local f=F.lstat(path);local raw
  local inst=service and service.instances and service.instances[sid]
  if inst and inst.running==true and f and f.uid==0 and f.type=='reg' and f.nlink==1 and f.size<=131072 then raw=F.readfile(path)end
  if raw then
   local incl,excl,custom,localservice={}, {},false,false
   local scanned,bytes,count={},0,0
   local function read_regular(path)
    local f=F.lstat(path)
    if not f or f.uid~=0 or f.type~='reg' or f.nlink~=1 or f.size>131072 then return nil end
    local v=F.readfile(path);if type(v)~='string' or #v>131072 then return nil end;return v
   end
   local scan
   local function include(path)
    if scanned[path] then return end;scanned[path]=true
    count=count+1
    if count>64 then custom=true;return end
    local v=read_regular(path);if not v then custom=true;return end
    scan(v)
   end
   scan=function(data)
    bytes=bytes+#data;if bytes>262144 then custom=true;return end
    for line in data:gmatch('[^\r\n]+')do
     if line:match('^%s*local%-service%s*$') or line:match('^%s*local%-service%s*=%s*net%s*$')then localservice=true end
     local a,b=line:match('^%s*([%w-]+)%s*=%s*(.-)%s*$')
     if a=='interface'then incl[#incl+1]=b
     elseif a=='except-interface'then excl[#excl+1]=b
     elseif a=='listen-address' or a=='port' and b=='0' or a=='conf-script' then custom=true
     elseif a=='conf-file' then
      -- Follow only known stock paths; arbitrary private paths stay unread.
      if b=='/etc/dnsmasq.conf' or b=='/etc/dnsmasq.'..sid..'.conf' or b=='/usr/share/dnsmasq/dhcpbogushostname.conf' or b=='/usr/share/dnsmasq/rfc6761.conf' or b=='/usr/share/dnsmasq/trust-anchors.conf' then include(b)else custom=true end
     elseif a=='conf-dir' then
      local expected='/tmp/dnsmasq.'..sid..'.d'
      local f=b==expected and F.lstat(expected)
      if not f or f.uid~=0 or f.type~='dir' then custom=true
      else
       local it=F.dir(expected)
       if not it then custom=true else
        for name in it do
         if name:match('^[%w_.-]+$') and #name<=128 and name:sub(1,1)~='.' and name:sub(-1)~='~' then include(expected..'/'..name)else if name:sub(1,1)~='.' and name:sub(-1)~='~' then custom=true end end
         if count>64 then break end
        end
       end
      end
     end
    end
   end
   scan(raw)
   for _,l in pairs(live)do if l.device then
    local dev=l.device;local included,excluded=false,false
    for _,x in ipairs(incl)do if x==dev then included=true end;if x:find('[*?%[%]]')then custom=true end end
    for _,x in ipairs(excl)do if x==dev then excluded=true end;if x:find('[*?%[%]]')then custom=true end end
    out[sid][dev]=excluded and 'excluded' or custom and 'unknown' or included and 'included' or #incl==0 and localservice and 'default' or 'not_included'
   end end
  end
 end end
 return out
end
local configs={'zerotier','ponwrt_zt','network','dhcp','firewall'}
local function inventory(c,clean)
 local d={};local cur=require('uci').cursor()
 for _,conf in ipairs(configs)do
  local s=F.lstat('/etc/config/'..conf);need(s and s.uid==0 and s.type=='reg' and s.nlink==1 and s.size<=131072,'bad_config')
  if clean then local changes=cur:changes(conf);need(changes~=nil and not next(changes),'pending')end
  local rows={};need(cur:foreach(conf,nil,function(r)rows[#rows+1]=r end),'bad_config');d[conf]=rows
 end
 local marker=false;for _,r in ipairs(d.ponwrt_zt)do if r['.type']=='globals' and r['.name']=='global' and r.schema=='1' then marker=true end end;need(marker,'bad_config')
 d.kernel=kernel();d.live,d.live_available=live_networks(d.kernel);d.runtime_dns=runtime_dns(c,d.dhcp,d.live);d.netifd={}
 for _,r in ipairs(d.network)do
  local name=r['.name'];local relevant=false
  for _,l in pairs(d.live)do if l.device and P.native(r,l.device)then relevant=true;break end end
  if relevant and valid_name(name)then local ok,st=pcall(rpc,c,'network.interface.'..name,'status');if ok then d.netifd[name]={up=st.up,proto=st.proto,device=st.device,l3_device=st.l3_device}end end
 end
 if clean then d.digest=need(output('/bin/busybox sha256sum /etc/config/zerotier /etc/config/ponwrt_zt /etc/config/network /etc/config/dhcp /etc/config/firewall',1024),'digest')end
 return d
end
local function verify_binding(c,v)
 if not v then return true end
 if type(v)~='table' or not valid_name(v.interface) or not valid_dev(v.device) or type(v.id)~='string' then return false,'bad_state'end
 local d=inventory(c,false);local l=d.live[v.id]
 if not(l and l.safe and l.status=='OK' and l.device==v.device)then return false,'not_authorized'end
 local ok,st=pcall(rpc,c,'network.interface.'..v.interface,'status')
 if not(ok and P.runtime_matches(st,v.device))then return false,'await_interface'end
 if v.dns then local rt=d.runtime_dns[v.dns_sid or ''];local dr=rt and rt[v.device];if dr~='included' and dr~='default'then return false,'await_dns'end end
 return true
end
local methods={status=true,preview=true,apply=true,confirm=true,rollback=true}
local writable={zerotier=true,ponwrt_zt=true,network=true,dhcp=true}
local function main(method,a)
 need(methods[method],'method');local c=need(U.connect(),'rpc');local st=read_state(file)
 need(type(a)=='table','invalid');local allowed=method=='preview' and {request=true} or method=='apply' and {request=true,expect=true} or (method=='confirm' or method=='rollback') and {token=true} or {}
 for k,v in pairs(a)do need(allowed[k] or k=='ubus_rpc_session' and valid32(v),'invalid')end
 if st then need(valid32(st.sid),'state')end
 if method=='status'then
  if st then local ok,ready,why=pcall(verify_binding,c,st.verify);if not ok then ready=false;why='await_interface'end;local v=st.verify;local binding=v and valid_name(v.interface) and valid_dev(v.device) and {interface=v.interface,device=v.device,dns=v.dns==true} or nil;return {ok=true,pending=true,remaining=math.max(0,st.until_-uptime()),ready=ready,reason=why,binding=binding}end
  local d=inventory(c,false);local v=P.view(d);v.ok=true;v.live_available=d.live_available;return v
 end
 if method=='confirm' or method=='rollback'then
  need(st and valid32(a.token) and a.token==st.token,'expired')
  if method=='confirm'then local ready,why=verify_binding(c,st.verify);need(ready,why or 'await_interface')end
  rpc(c,'uci',method,{ubus_rpc_session=st.sid});F.unlink(file);pcall(rpc,c,'session','destroy',{ubus_rpc_session=st.sid});return {ok=true}
 end
 need(not st,'pending');need(type(a.request)=='string' and #a.request<=1024,'invalid');local req=need(J.parse(a.request),'invalid')
 local d=inventory(c,true);local p=P.plan(d,req);local signature=P.canonical({hash=d.digest,ops=p.ops,verify=p.verify,request=req})
 need(#signature<=6000,'plan_large')
 if method=='preview'then
  if not p.change then local ready,why=verify_binding(c,p.verify);need(ready,why or 'await_interface');return {ok=true,change=false,summary=p.summary}end
  local token=random32();save_state(preview,{token=token,signature=signature,until_=uptime()+120});return {ok=true,change=true,expect=token,summary=p.summary}
 end
 local prior=read_state(preview);need(p.change and prior and valid32(a.expect) and a.expect==prior.token and signature==prior.signature,'stale')
 need(F.unlink(preview),'state')
 local sid=rpc(c,'session','create',{timeout=135}).ubus_rpc_session;need(valid32(sid) and sid~=string.rep('0',32),'session')
 local armed=false;local token=random32()
 local ok,res=pcall(function()
  local objects={};local granted={}
  for _,o in ipairs(p.ops)do need(writable[o.config] and valid_name(o.section),'plan_scope');if not granted[o.config]then granted[o.config]=true;objects[#objects+1]={o.config,'read'};objects[#objects+1]={o.config,'write'}end end
  rpc(c,'session','grant',{ubus_rpc_session=sid,scope='uci',objects=objects})
  local changes=rpc(c,'uci','changes',{ubus_rpc_session=sid}).changes;need(type(changes)=='table' and not next(changes),'pending')
  for _,o in ipairs(p.ops)do
   local args={ubus_rpc_session=sid,config=o.config};if o.op=='add'then args.name=o.section;args.type=o.type;args.values=o.values;local r=rpc(c,'uci','add',args);need(r.section==o.section,'collision')
   elseif o.op=='set'then args.section=o.section;args.values=o.values;rpc(c,'uci','set',args)
   elseif o.op=='delopt'then args.section=o.section;args.options={o.option};rpc(c,'uci','delete',args)
   elseif o.op=='delete'then args.section=o.section;rpc(c,'uci','delete',args)
   else need(false,'plan_scope')end
  end
  local final=inventory(c,true);local test=P.plan(final,req);need(P.canonical({hash=final.digest,ops=test.ops,verify=test.verify,request=req})==signature,'stale')
  local delta=rpc(c,'uci','changes',{ubus_rpc_session=sid}).changes;need(type(delta)=='table' and next(delta),'pending');for k in pairs(delta)do need(granted[k],'plan_scope')end
  save_state(file,{sid=sid,token=token,until_=uptime()+90,verify=p.verify})
  rpc(c,'uci','apply',{ubus_rpc_session=sid,timeout=90,rollback=true});armed=true
  return {ok=true,token=token,seconds=90}
 end)
 if not ok then if not armed then pcall(function()local s=read_state(file);if s and s.sid==sid then F.unlink(file)end end);pcall(rpc,c,'session','destroy',{ubus_rpc_session=sid})end;error(res,0)end
 return res
end
local input=io.read(2049) or '';local ok,result=pcall(function()need(#input<=2048,'invalid');return main(arg[1],J.parse(input) or {})end)
local code=not ok and tostring(result) or '';print(J.stringify(ok and result or {ok=false,error=code:match('^[%w_]+$') and code or 'internal'}))
