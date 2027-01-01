-- Source-only native ARM64 candidate planner regression (no network I/O).
local M=require('luci.ponwrt_neighbor_probe')
local m='02:11:22:33:44:55'
local d={mac=m,device='br-lan',network='lan',ips={'10.0.0.20','fd12:3456:789a::abcd','2001:db8:9999::7','fe80::1','ff02::1','10.0.0.255','10.0.0.1','8.8.8.8'}}
local lan={ifname='br-lan',addr_info={{['local']='10.0.0.1',prefixlen=24},{['local']='fd12:3456:789a::1',prefixlen=60},{['local']='2001:db8:1234::1',prefixlen=60},{['local']='fe80::1',prefixlen=64}}}
local wan={ifname='wan',addr_info={{['local']='203.0.113.1',prefixlen=24}}}
local hosts={{mac={m},ip='10.0.0.21',hostid='5'},{mac={'02:aa:bb:cc:dd:ee'},ip='10.0.0.22',hostid='6'}}
local leases={dhcp_leases={{macaddr=m,ipaddr='10.0.0.23'},{macaddr=m,ipaddr='192.0.2.1'}}}
local rows=M.plan({d,{mac=m,network='wan',device='wan',ips={'203.0.113.2'}},{mac='02:11:22:33:44:56',network='guest',device='br-lan',ips={'10.0.0.90'}}},{lan,wan},leases,hosts,0)
local got={}
for _,a in ipairs(rows) do assert(a.dev=='br-lan');got[a.ip]=true end
assert(got['10.0.0.21'] and got['10.0.0.23'] and got['10.0.0.20'])
assert(got['fd12:3456:789a:0:0000:0000:0000:0005'] and got['2001:db8:1234:0:0000:0000:0000:0005'])
assert(not got['10.0.0.22'] and not got['10.0.0.90'] and not got['10.0.0.1'] and not got['8.8.8.8'] and not got['203.0.113.2'] and not got['10.0.0.255'])
assert(#rows<=8)
local all={}
for i=1,96 do all[#all+1]={mac=string.format('02:11:22:33:44:%02x',i),device='br-lan',network='lan',ips={'10.0.0.'..(100+i)}} end
local a,b=M.plan(all,{lan},{},{},0),M.plan(all,{lan},{},{},90*48)
assert(#a==48 and #b==48 and a[1].ip~=b[1].ip)
assert(#M.plan({d},{},{},{},0)==0)
print('PASS dual-stack bounded LAN probe: static, DHCP, observed, current prefixes, no WAN/router/broadcast/unseen MAC, fair cycling.')
