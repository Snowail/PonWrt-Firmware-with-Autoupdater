-- Exact production Lua configuration/mutation boundaries in a synthetic
-- root-only file/UCI/service fixture. No real files, secrets or service starts.
local root=(arg[0]:match('^(.*)/tests/') or '.')..'/overlay'
package.path=root..'/usr/lib/lua/?.lua;'..package.path
local G=require('luci.ponwrt_dae_guard')
local C='/etc/dae/config.dae';local D='/var/run/ponwrt-doona'
local original='global {\n pprof_port: 0\n}\nrouting {\n pname(smartdns) -> must_direct\n fallback: direct\n}\n'
local stock=[=[# PonWrt safe starting point. DAE stays disabled on installation.
# Add your own LAN/WAN interface selection, upstreams and nodes before enabling.
global {
  tproxy_port: 12345
  tproxy_port_protect: true
  auto_config_kernel_parameter: false
  disable_waiting_network: true
  pprof_port: 0
}
routing {
  fallback: direct
}
]=]
local fresh=[=[# PonWrt / DAE 2.1.3 中文入门配置
# 本模板仅用于新装默认配置，DAE 默认不启动。保留升级时自己的配置。
# 当前没有绑定 LAN/WAN 网卡，没有订阅、节点，也没有代理规则。
# 官方完整示例：https://github.com/daeuniverse/dae/blob/v2.1.3/example.dae
#
# 第一步：确认 LAN 和 WAN 接口名称。普通主路由一般为 br-lan；
# PPPoE 拨号可用 wan_interface: auto 自动识别实际出口（例如 pppoe-wan）。
# 先确认实际接口和硬件转发兼容性，再去掉需要的注释；不建议盲目同时绑定。
global {
  tproxy_port: 12345
  tproxy_port_protect: true
  auto_config_kernel_parameter: false
  disable_waiting_network: true
  pprof_port: 0
  # lan_interface: br-lan
  # wan_interface: auto
}
#
# 第二步：有合法代理节点或订阅后再启用。下方是格式占位符，
# 全部为注释，当前不会发送任何请求。不要公开自己的订阅地址或凭据。
# subscription {
#   my_sub: 'https://example.invalid/subscription'
# }
# node {
#   node1: '此处填自己的合规节点 URI'
# }
# group {
#   proxy {
#     filter: subtag(my_sub)    # 选择该订阅里的节点
#     # filter: name(node1)     # 或选择上面命名的节点
#     policy: min_moving_avg    # 平滑平均延迟择优
#     # policy: fixed(0)        # 固定第一个可用节点
#   }
# }
#
# 第三步：按从上到下的顺序匹配，先匹配到的规则优先。
# SmartDNS 自身的所有出站流量必须 must_direct，不能仅匹配 DNS 53，
# 否则 DoT/DoH 等也可能被 DAE 再次拦截形成循环。请保留第一条。
# PonWrt 的普通 DNS 路径：终端 -> dnsmasq -> SmartDNS -> 上游；
# 本地域名仍由 dnsmasq 服务。不要把 DAE DNS 上游反向指回这个链路
# 并重复捕获同一轮查询，额外 DNS 分流只在明白其用途时配置。
routing {
  pname(smartdns) -> must_direct
  # dip(geoip:private) -> must_direct   # 私网、局域网设备直接连接
  # dip(geoip:cn) -> direct             # 国内目的 IP
  # domain(geosite:cn) -> direct        # 国内域名
  # domain(example.org) -> proxy        # 某个域名使用代理组
  # sip(192.168.1.0/24) -> direct       # 某一来源网段
  # dport(123) -> must_direct           # NTP 保持直接
  # mac('02:00:00:00:00:01') -> direct  # 某一局域网终端（示意 MAC）
  # pname(curl) -> direct               # 路由器本机某个程序
  fallback: must_direct
  # 调试确认节点、DNS、直连与 PPE/NPU 转发均正常后，只有这时才
  # 把上面的 fallback 改成 proxy；不要在没有配置代理组时使用 proxy。
}
]=]
local f={[C]=original,['/usr/share/ponwrt/dae-default.dae']=fresh};local modes={[C]=600};local dirs={['/etc/dae']=755}
local jsonfiles={};local running=false;local panelrunning=false;local panelauto=false;local faildaestart=false;local daestarts=0;local gate=true;local capwrite=false;local failsvc=false;local writes=0;local indata,outdata
local function stats(p)
 if dirs[p]then return {uid=0,type='dir',modedec=dirs[p]}end
 if f[p]then return {uid=0,type='reg',modedec=modes[p]or 600,nlink=1,size=#f[p]}end
end
package.preload['nixio']=function()return {}end
package.preload['nixio.fs']=function()return {
 lstat=stats,stat=function(p,k)if p=='/usr/share/doona/index.html'or p=='/usr/libexec/ponwrt-doona-stunnel'then return 'reg'end;local s=stats(p);return k=='type' and s and s.type or s end,
 mkdir=function(p,m)dirs[p]=tonumber(m);return true end,
 readfile=function(p)return f[p]end,
 writefile=function(p,v)f[p]=v;writes=writes+1;return true end,
 chmod=function(p,m)modes[p]=tonumber(m);return true end,
 unlink=function(p)f[p]=nil;return true end,
 rename=function(a,b)f[b]=f[a];modes[b]=modes[a];f[a]=nil;return true end
}end
package.preload['luci.jsonc']=function()return {parse=function(s)
 if jsonfiles[s]then return jsonfiles[s] elseif s=='IN'then return indata elseif s=='LAN'then return {ok=true,addr='10.0.0.1',cidr='10.0.0.0/24'}
 elseif s=='CAP'then return {resources={config={writable=capwrite}}}
 elseif s=='DISCOVERY'then return {name='daeuniverse/native',auth={mode='token'}}end
 end,stringify=function(v)outdata=v;if v.id and v.state then local key='JOB-'..v.id..'-'..v.state;jsonfiles[key]=v;return key end;return 'OUT'end}end
package.preload.uci=function()return {cursor=function()return {get=function(_,conf,sec,k)
 if conf=='dae'then return k=='config_file' and C or '0' elseif k=='cert'then return '/etc/ponwrt-tls/leaf-'..string.rep('a',32)..'/server.crt'elseif k=='key'then return '/etc/ponwrt-tls/leaf-'..string.rep('a',32)..'/server.key'end
 end}end}end
package.preload.ubus=function()return {connect=function()return {call=function(_,o,m,a)return {dae={instances={instance={running=running}}},['ponwrt-doona']={instances={instance={running=panelrunning}}}}end,close=function()end}end}end
package.preload['luci.sys']=function()return {process={exec=function(argv,out,err)
 local cmd=argv[5]
 if cmd=='/usr/libexec/ponwrt-tls-control'then
  if argv[6]=='redirect-check'then return {code=gate and 0 or 1}else out('LAN')end
 elseif cmd=='/usr/bin/dae'then assert(G.check(f[argv[8]]));assert(argv[6]=='validate' and argv[7]=='-c' and argv[8]:sub(-4)=='.dae')
 elseif cmd=='/etc/init.d/ponwrt-doona'then if argv[6]=='start' and failsvc then return {code=1}end;if argv[6]=='enabled'then return {code=panelauto and 0 or 1}elseif argv[6]=='enable'then panelauto=true elseif argv[6]=='disable'then panelauto=false elseif argv[6]=='start'then panelrunning=true elseif argv[6]=='stop'then panelrunning=false end
 elseif cmd=='/usr/bin/curl'then
  local target=argv[#argv]
  if target:find('capabilities',1,true)then assert(f[D..'/curl.conf'] and not table.concat(argv,' '):find(string.rep('01',32),1,true));out('CAP')
  else out('DISCOVERY')end
 elseif cmd=='/usr/sbin/nft'then
  if argv[6]=='-f'then assert(f[argv[7]]:find('10.0.0.0/24',1,true))elseif argv[6]=='-nn'then out('iifname 9528 10.0.0.0/24 drop')end
 elseif cmd=='/etc/init.d/dae'then if argv[6]=='start'then daestarts=daestarts+1;if faildaestart then faildaestart=false;return {code=1}end end;running=argv[6]=='start'
 elseif cmd=='/bin/sleep'then
 else error('unexpected '..tostring(cmd))end
 return {code=0}
end}}end
local providedio,providedarg,providedprint,providedexit=io,arg,print,os.exit
local function call(m,a)
 indata=a or {};outdata=nil;arg={[1]=m};if m=='panel_worker'then arg[2]=a.method;arg[3]=a.id end;io={
 read=function()return 'IN'end,
 open=function(p)if p=='/dev/urandom'then return {read=function(_,n)return string.rep(string.char(1),n)end,close=function()end}end end
 }
 print=function(s)assert(s=='OUT')end
 local exitcode=nil;os.exit=function(code)exitcode=code;error('exit-fixture',0)end
 local ok,e=pcall(dofile,root..'/usr/libexec/ponwrt-doona.lua')
 io,arg,print,os.exit=providedio,providedarg,providedprint,providedexit
 if exitcode~=nil then return exitcode end
 if m=='panel_worker'then assert(ok,e);return true end
 assert(ok,e);assert(outdata);return outdata
end
local s=call('status');assert(s.ok and s.installed and s.supported and not s.configured and not s.ready and not s.token)
assert(call('enable',{accept=false}).error=='consent');assert(f[C]==original and writes==0)
f[C]=original..'api # comment\n{\n config_write: true\n}\n';assert(not call('status').supported and call('enable',{accept=true}).error=='custom');assert(writes==0)
f[C]=original..'include {\n x.dae\n}\n';assert(not call('status').supported and call('enable',{accept=true}).error=='custom');assert(writes==0)
f[C]=original;gate=false;assert(call('enable',{accept=true}).error=='https');assert(f[C]==original and writes==0)
gate=true;failsvc=true;assert(call('enable',{accept=true}).error=='service');assert(f[C]==original);failsvc=false
assert(call('enable',{accept=true,ubus_rpc_session=string.rep('a',32)}).ok)
local managed=f[C];assert(managed:find("listen: '127.0.0.1:9527'",1,true) and managed:find('config_write: false',1,true) and managed:find("allow_origins: 'https://router.lan:9528'",1,true))
s=call('status');assert(s.configured and not s.token)
assert(call('token',{accept=false}).error=='consent');assert(call('token',{accept=true}).token==string.rep('01',32))
running=true;assert(call('disable',{accept=true}).error=='stop_dae')
capwrite=true;assert(call('prepare')==1 and not f[D..'/stunnel.conf'])
capwrite=false;assert(call('prepare')==0);assert(f[D..'/stunnel.conf']:find('accept = 10.0.0.1:9528',1,true) and f[D..'/stunnel.conf']:find('connect = 127.0.0.1:9527',1,true));assert(not f[D..'/curl.conf'])
assert(call('probe')==0)
running=false;assert(call('disable',{accept=true}).ok and f[C]==original)
assert(call('token',{accept=true}).error=='disabled')
assert(call('status',{extra=true}).error=='invalid')
f[C]=stock;assert(call('status').stock and not call('status').supported and not call('status').guard_ok);assert(call('service_start',{accept=true}).error=='smartdns' and not running);assert(call('repair_default')==0 and f[C]==fresh and f[C..'.ponwrt-stock-backup']==stock);assert(call('status').supported and call('status').guard_ok and not call('status').stock);assert(call('repair_default')==0 and f[C]==fresh);f[C]=stock..'# modified\n';assert(call('repair_default')==0 and f[C]==stock..'# modified\n');f[C]=original
assert(call('service_start',{accept=false}).error=='consent');assert(call('service_start',{accept=true}).running and running);assert(call('service_stop',{accept=true}).running==false and not running)
-- Inspect the protected worker directly; mocks don't simulate a real fork.
local function panel(method,id)assert(call('panel_worker',{method=method,id=tostring(id)}));return call('status').job end
local first=daestarts;running=true;panelauto=false;panelrunning=false;f[C]=original
assert(panel('runtime_start',1).state=='done' and running and panelrunning and not panelauto and daestarts==first+1)
local after=daestarts;assert(panel('auto_enable',2).state=='done' and panelauto and panelrunning and daestarts==after)
assert(panel('runtime_stop',3).state=='done' and not panelrunning and panelauto and running)
assert(panel('runtime_start',4).state=='done' and panelrunning and panelauto and daestarts==after)
assert(panel('auto_disable',5).state=='done' and not panelauto and panelrunning and running and daestarts==after)
assert(panel('runtime_stop',6).state=='done' and not panelrunning and running)
f[C]=original;failsvc=true;local fail=panel('runtime_start',7);assert(fail.state=='error' and fail.error=='service' and f[C]==original and running and not panelrunning and not panelauto);failsvc=false
faildaestart=true;fail=panel('auto_enable',8);assert(fail.state=='error' and f[C]==original and running and not panelauto)
gate=false;fail=panel('auto_enable',9);assert(fail.state=='error' and fail.error=='https' and f[C]==original and running);gate=true
running=false;assert(panel('runtime_start',10).error=='dae_off');assert(panel('auto_enable',11).state=='done' and panelauto and not panelrunning and not running)
assert(panel('auto_disable',12).state=='done' and not panelauto and not running)
assert(call('runtime_start',{accept=false}).error=='consent')
print('PASS actual Lua worker independent runtime and boot preferences, first API setup restarts only running DAE, HTTPS and consent gates, restore config/service on failures')
print('PASS exact ARM64 Doona default off, explicit consent, custom/include refusal, managed TLS gate, atomic rollback, private token, effective config_write false, LAN bind and disable')
