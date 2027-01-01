-- SPDX-License-Identifier: MIT
-- Shared native, read-only LAN proof for management TLS and TV. Always
-- sample current UCI/netifd/bridge members; no timing or config cache.
local F,J,U,M=require('nixio.fs'),require('luci.jsonc'),require('uci'),require('luci.ponwrt_tls')
local LAN={}
local function need(v,e)if not v then error(e,0)end return v end
function LAN.candidate()
 local c=U.cursor();local lan=c:get_all('network','lan');local host,hosts,dns,ds= nil,0,nil,0
 c:foreach('system','system',function(s)hosts=hosts+1;host=s.hostname end)
 c:foreach('dhcp','dnsmasq',function(s)ds=ds+1;dns={domain=s.domain,local_=s['local'],expandhosts=s.expandhosts,add_local_hostname=s.add_local_hostname}end)
 if hosts~=1 then host=nil end;if ds~=1 then dns=nil end
 local b=need(require('ubus').connect(),'lan');local r,e=b:call('network.interface.lan','status',{});need(not e,'lan')
 local dump,de=b:call('network.interface','dump',{});need(not de and type(dump)=='table'and type(dump.interface)=='table','topology')
 local wireless=b:call('network.wireless','status',{}) or {};b:close()
 local aps={}
 for _,radio in pairs(wireless)do if type(radio)=='table'then for _,i in ipairs(radio.interfaces or{})do
  local q=i.config;local net=q and q.network;if q and q.mode=='ap'and (net=='lan'or type(net)=='table'and#net==1 and net[1]=='lan')and type(i.ifname)=='string'then aps[i.ifname]=true end
 end end end
 local board=F.readfile('/etc/board.json')or '';need(#board>0 and #board<=65536,'topology')
 local zones,rows,members={},{},{}
 need(c:foreach('firewall','zone',function(x)zones[#zones+1]=x end)and c:foreach('network',nil,function(x)rows[#rows+1]=x end),'topology')
 c:close()
 local root='/sys/class/net/br-lan';need(F.stat(root..'/bridge','type')=='dir','topology')
 local entries=need(F.dir(root..'/brif'),'topology')
 for n in entries do
  need(type(n)=='string'and#n<=15 and n:match('^[A-Za-z0-9_-]+$')and#members<24,'topology')
  local x='/sys/class/net/'..n;local link=F.readlink(x)
  local wifi=F.stat(x..'/phy80211')~=nil or F.stat(x..'/wireless')~=nil
  local eth=not wifi and n~='pon0'and not F.stat(x..'/xpon')and type(link)=='string'and link:find('/devices/',1,true)and not link:find('/virtual/',1,true)and (F.readfile(x..'/type')or ''):match('^1%s*$')
  members[#members+1]={name=n,wifi=wifi,ap=aps[n]==true,ethernet=not not eth}
 end
 M.topology({board=J.parse(board),network=rows,zones=zones,ifaces=dump.interface,members=members,vlan=(F.readfile(root..'/bridge/vlan_filtering')or ''):match('^(%d+)%s*$')})
 local p=M.spec(r,lan,host,dns)
 local prefix
 for _,a in ipairs(r['ipv4-address']or{})do
  if a.address==p.ips[1]then
   local m=tonumber(a.mask);if prefix and prefix~=m then prefix=nil;break end;prefix=m
  end
 end
 return p,prefix
end
function LAN.tv_lan()
 need(require('nixio').getuid()==0,'permission')
 local p,mask=LAN.candidate();need(p.names[1]=='router.lan'and p.names[2]=='router','tv_name')
 need(mask and mask>=8 and mask<=30 and mask==math.floor(mask),'lan')
 local a,b,c,d=p.ips[1]:match('^(%d+)%.(%d+)%.(%d+)%.(%d+)$')
 a,b,c,d=tonumber(a),tonumber(b),tonumber(c),tonumber(d)
 local address=a*16777216+b*65536+c*256+d;local block=2^(32-mask)
 local n=math.floor(address/block)*block
 need(address~=n and address~=n+block-1,'lan')
 local cidr=string.format('%d.%d.%d.%d/%d',math.floor(n/16777216)%256,math.floor(n/65536)%256,math.floor(n/256)%256,n%256,mask)
 return {ok=true,addr=p.ips[1],mask=mask,cidr=cidr},p
end
return LAN
