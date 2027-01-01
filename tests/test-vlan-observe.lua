-- SPDX-License-Identifier: MIT
-- Exercise actual parser, and RPC entry with fixed subprocess boundaries.
local root=(arg[0]:match('^(.*)/tests/') or '.')..'/overlay'
package.path=root..'/usr/lib/lua/?.lua;'..package.path
local V=require('luci.ponwrt_vlan_observe')
local function eq(a,b) assert(a==b,tostring(a)..' ~= '..tostring(b)) end
local function b16(n) return string.char(math.floor(n/256),n%256) end
local function l(n,k) local s='' for _=1,k do s=s..string.char(n%256);n=math.floor(n/256) end return s end
local function B(n,k) return l(n,k):reverse() end
local function eth(t,body,tags)
 local s=string.rep('\255',6)..string.rep('\002',6)
 if tags then for i,v in ipairs(tags) do s=s..b16(i==1 and #tags==2 and 0x88a8 or 0x8100)..b16(v) end end
 return s..b16(t)..body
end
local function ip4(proto,dst,body)
 return string.char(0x45,0)..b16(20+#body)..string.rep('\0',4)..string.char(64,proto)..string.rep('\0',6)..string.char(dst,0,0,1)..body
end
local function udp(s,d) return b16(s)..b16(d)..b16(8)..'\0\0' end
local function ip6(nxt,body,first)
 return string.char(0x60,0,0,0)..b16(#body)..string.char(nxt,64)..string.rep('\0',16)..string.char(first)..string.rep('\0',15)..body
end
local function pcap(rows,little,snaplen)
 local u=little and l or B
 local h=u(0xa1b2c3d4,4)..u(2,2)..u(4,2)..u(0,4)..u(0,4)..u(snaplen or V.snaplen,4)..u(1,4)
 for _,s in ipairs(rows) do h=h..u(0,4)..u(0,4)..u(#s,4)..u(#s,4)..s end
 return h
end
local frames={
 eth(0x8863,string.char(0x11,0x07)..string.rep('\0',4),{81}),
 eth(0x0800,ip4(2,224,''),{81}),
 eth(0x0800,ip4(17,239,udp(9000,5000)),{4035}),
 eth(0x0800,ip4(17,255,udp(67,68)),{297}),
 eth(0x86dd,ip6(0,string.char(58,0)..string.rep('\0',6)..string.char(143),255),{4035,297}),
 eth(0x86dd,ip6(17,udp(547,546),255),{4035,297}),
 eth(0x86dd,ip6(17,udp(9000,5000),255),{4035,297}),
 eth(0x8864,string.rep('\000',4),nil),
 eth(0x0800,ip4(6,1,''),{0}),
 eth(0x0800,ip4(17,239,udp(9,5000)),{4095}),
 eth(0x0800,ip4(2,224,''),{1,2,3}),
}
for _,little in ipairs({true,false}) do
 local data=pcap(frames,little)
 local r=assert(V.parse(data));eq(r.frames,11);eq(r.omitted,2);eq(#r.rows,6)
 local rows={}
 for _,v in ipairs(r.rows) do rows[v.id]=v end
 eq(rows['81'].protocols.pado,1);eq(rows['81'].protocols.igmp,1)
 eq(rows['4035'].protocols.multicast4,1);eq(rows['297'].protocols.dhcp,1)
 eq(rows['4035.297'].protocols.mld,1);eq(rows['4035.297'].protocols.dhcp6,1);eq(rows['4035.297'].protocols.multicast6,1)
 eq(rows.untagged.protocols.pppoe_session,1);eq(rows['0'].protocols.ipv4,1)
 local partial=assert(V.parse(data:sub(1,-3)));assert(partial.partial);eq(partial.frames,10)
 assert(not V.parse(data:sub(1,20)..(little and l(113,4) or B(113,4))..data:sub(25))) -- cooked capture refused
 assert(not V.parse('bad input'))
end
local inv=V.inventory('VLAN Dev name | VLAN ID\npon0.81 | 81 | pon0\nct-tv | 4035 | pon0\nother | 7 | lan1\nfoo | 81 | pon0\n')
eq(#inv,2);eq(inv[1],81);eq(inv[2],4035)
local r=V.parse(pcap({},true));assert(r and r.frames==0 and #r.rows==0)
-- Prediction uses the same packet reader but significantly stronger
-- protocol/local-MAC evidence than the generic diagnostic table.
local localmac=string.char(2,0,0,0,0,1)
local remote=string.char(2,0,0,0,0,2)
local other=string.char(2,0,0,0,0,3)
local function tagged(dst,src,vid,typ,body,tp)
 return dst..src..b16(tp or 0x8100)..b16(vid)..b16(typ)..body
end
local function pp(code,sid,payload)
 return string.char(0x11,code)..b16(sid)..b16(#payload)..payload
end
local tags=b16(0x0101)..b16(0)..b16(0x0102)..b16(2)..'AC'
local function offer(vid,dst,body,tp)
 return tagged(dst or localmac,remote,vid,0x8863,body or pp(0x07,0,tags),tp)
end
local session=tagged(localmac,remote,81,0x8864,pp(0,7,b16(0x21)..string.rep('\0',20)))
local padi=tagged(string.rep('\255',6),localmac,81,0x8863,pp(0x09,0,tags))
local ctx=assert(V.context('pppoe','02:00:00:00:00:01',81))
local function candidates(f,c)
 c=c or ctx;return assert(V.parse(pcap(f,true,c.snaplen),c)).candidates
end
eq(candidates({offer(81),session,padi})[1],81)
eq(#candidates({offer(81),session,padi}),1)
local many=candidates({offer(100),offer(81),offer(100)});eq(#many,2);eq(many[1],81);eq(many[2],100)
eq(#candidates({offer(81,other),offer(100,nil,pp(0x07,1,tags)),offer(100,nil,pp(0x07,0,tags:sub(1,-2))),offer(81,nil,nil,0x88a8),padi}),0)
eq(#candidates({session},assert(V.context('pppoe','02:00:00:00:00:01',nil))),0)
eq(#candidates({offer(81),session},assert(V.context('dhcp','02:00:00:00:00:01',81))),0)
assert(not V.context('pppoe','ff:ff:ff:ff:ff:ff',81))
-- DHCP prediction uses a bounded 384-byte snaplen for magic cookie/options.
local function pcap_wire(rows)
 local h=l(0xa1b2c3d4,4)..l(2,2)..l(4,2)..l(0,4)..l(0,4)..l(V.dhcp_snaplen,4)..l(1,4)
 for _,s in ipairs(rows) do local cap=s:sub(1,V.dhcp_snaplen);h=h..l(0,4)..l(0,4)..l(#cap,4)..l(#s,4)..cap end
 return h
end
local function dhcp(vid,chaddr,sport,dport,cookie,kind)
 local boot=string.char(2,1,6,0,1,2,3,4)..string.rep('\0',20)..chaddr..string.rep('\0',202)..(cookie or string.char(99,130,83,99))..string.char(53,1,kind or 2,255)
 local payload=b16(sport or 67)..b16(dport or 68)..b16(8+#boot)..'\0\0'..boot
 return tagged(string.rep('\255',6),remote,vid,0x0800,ip4(17,255,payload))
end
local dc=assert(V.context('dhcp','02:00:00:00:00:01',81))
eq(V.parse(pcap_wire({dhcp(81,localmac)}),dc).candidates[1],81)
eq(#V.parse(pcap_wire({dhcp(100,localmac),dhcp(81,other),dhcp(81,localmac,68,67)}),dc).candidates,0)
eq(#V.parse(pcap_wire({dhcp(81,localmac,nil,nil,'bad!'),dhcp(81,localmac,nil,nil,nil,6)}),dc).candidates,0)
-- RPC test with only OS/JSON boundary modeled. No actual capture on interfaces.
local req,output,argv
local has_json,real_json=pcall(require,'luci.jsonc')
if not has_json then package.loaded['luci.jsonc']={parse=function() return req end,stringify=function(x) output=x;return '' end} end
package.loaded['nixio.fs']={access=function(p)return p~='/sys/class/net/pon0/master' end}
local rate,uptime=nil,100
local capture=pcap(frames,true);local currentproto='pppoe';local configureddev='pon0.81';local sends=0
package.loaded['luci.model.uci']={cursor=function() return {get=function(self,pkg,sec,key) return key=='proto' and currentproto or configureddev end,foreach=function(self,pkg,kind,cb) if pkg=='network' then cb({device='pon0.81'});cb({vid='82'}) end end} end}
package.loaded['luci.sys']={process={exec=function(a,out,err) argv=a;if a[7]=='/usr/libexec/ponwrt-vlan-probe' then sends=sends+1;return {code=(a[8]=='83' or a[8]=='100') and 0 or 1} end;local raw=capture;out(raw:sub(1,25));out(raw:sub(26));err('no raw output exposed');return {code=124} end}}
local original=io.open
io.open=function(p)
 if p=='/sys/class/net/pon0/address' then return {read=function()return '02:00:00:00:00:01\n'end,close=function()end}
 elseif p=='/sys/class/net/pon0/type' then return {read=function()return '1\n'end,close=function()end}
 elseif p=='/proc/uptime' then return {read=function()return tostring(uptime)..'.1 100.0' end,close=function()end}
 elseif p=='/var/run/ponwrt-vlan-probe.rate' then
  return {read=function()return rate end,write=function(self,v)rate=v;return self end,close=function()return true end}
 elseif p=='/proc/net/vlan/config' then return {read=function()return 'ct-tv | 4035 | pon0\n'end,close=function()end}
 else return original(p) end
end
local oldread,oldprint=io.read,print
io.read=function()return has_json and real_json.stringify(req) or '{}'end
print=function(v)if has_json then output=real_json.parse(v) end end
local function call(m,a)
 req=a;arg[1]=m;output=nil;dofile(root..'/usr/libexec/ponwrt-diagnostics.lua');return output
end
r=call('tools',{});assert(r.ok and r.vlan.available);eq(r.vlan.configured[1],4035)
assert(r.vlan.probe)
for _,vid in ipairs({'81','82','4035'}) do r=call('vlan_probe',{vid=vid});assert(r.ok and r.state=='skipped') end
for _,vid in ipairs({'0','4095','01','1;id'}) do r=call('vlan_probe',{vid=vid});assert(not r.ok and r.error=='invalid') end
r=call('vlan_probe',{vid='83'});assert(r.ok and r.state=='offer')
eq(table.concat(argv,' '),'/usr/bin/timeout -s INT -k 1 2 /usr/libexec/ponwrt-vlan-probe 83')
for _=1,5 do r=call('vlan_probe',{vid='84'});assert(r.ok and r.state=='silent') end
r=call('vlan_probe',{vid='85'});assert(not r.ok and r.error=='rate')
uptime=121;r=call('vlan_probe',{vid='85'});assert(r.ok and r.state=='silent')
r=call('vlan_probe',{vid='85',interface='eth0'});assert(not r.ok and r.error=='invalid')
r=call('vlan_observe',{});assert(r.ok and r.frames==11);assert(not r.output and not r.capture and not r.raw)
eq(table.concat(argv,' '),'/usr/bin/timeout -s INT -k 1 5 /usr/bin/tcpdump -p -nn -i pon0 -y EN10MB -s 96 -U -c 256 -w -')
r=call('vlan_observe',{interface='eth0'});assert(not r.ok and r.error=='invalid')
r=call('vlan_observe',{ubus_rpc_session='invalid'});assert(not r.ok)
-- Narrow prediction RPC, no raw bytes or addresses returned.
capture=pcap({session,offer(81),padi},true);local sent=sends
r=call('vlan_predict',{proto='pppoe'});assert(r.ok and r.state=='single' and r.vid==81 and r.source=='passive');eq(sends,sent);assert(not r.rows and not r.raw)
capture=pcap({offer(81),offer(100)},true)
r=call('vlan_predict',{proto='pppoe'});assert(r.ok and r.state=='multiple' and #r.candidates==2);eq(sends,sent)
capture=pcap({offer(4035)},true)
r=call('vlan_predict',{proto='pppoe'});assert(r.ok and r.state=='reserved' and not r.vid)
capture=pcap({padi},true)
r=call('vlan_predict',{proto='pppoe'});assert(r.ok and r.state=='none' and #r.probe==5 and r.probe[1]==35 and r.probe[3]==100);eq(sends,sent)
capture=pcap_wire({padi});r=call('vlan_predict',{proto='dhcp'});assert(r.ok and r.state=='none' and #r.probe==0)
capture=pcap_wire({dhcp(81,localmac)});currentproto='dhcp'
r=call('vlan_predict',{proto='dhcp'});assert(r.ok and r.state=='single' and r.vid==81)
r=call('vlan_predict',{proto='static'});assert(not r.ok and r.error=='invalid')
r=call('vlan_predict',{proto='dhcp',interface='eth0'});assert(not r.ok and r.error=='invalid')
uptime=142
r=call('vlan_predict_probe',{vid='4093'});assert(not r.ok and r.error=='invalid')
r=call('vlan_predict_probe',{vid='81'});assert(r.ok and r.state=='skipped');eq(sends,sent)
r=call('vlan_predict_probe',{vid='100'});assert(r.ok and r.state=='offer');eq(sends,sent+1)
io.open=original;io.read=oldread;print=oldprint
print('PASS VLAN observation + strict prediction parser, protocol/local-MAC evidence, ambiguity, privacy, fixed RPC argv and probe bounds'..(has_json and ' (native JSON)' or ''))
