-- SPDX-License-Identifier: MIT
-- Pure console firmware policy compiler. The same effective DNS list is used
-- by the global drop-in and the isolated selected-device resolver.
local G=require('luci.ponwrt_gameblock')
local M={}
M.order={'PlayStation','Switch','Xbox','Steam','Epic'}
M.port=53553
M.presets={
 PlayStation={firmware={},expanded={},tests={'get.net.playstation.net','post.net.playstation.net','ena.net.playstation.net','status.playstation.com'}},
 Switch={firmware={'sun.hac.lp1.d4c.nintendo.net'},expanded={'sun.hac.lp1.d4c.nintendo.net'},tests={'ctest.cdn.nintendo.net','ctest-dl-lp1.cdn.nintendo.net','ctest-ul-lp1.cdn.nintendo.net','api.hac.lp1.ctest.srv.nintendo.net','ctest.p01.ctest.srv.nintendo.net','ctest-ipv6.p01.ctest.srv.nintendo.net','ctest-dl.p01.lp1.ctest.srv.nintendo.net','ctest-ul.p01.lp1.ctest.srv.nintendo.net','api.p01.lp1.ctest.srv.nintendo.net'}},
 Xbox={firmware={},expanded={},tests={}},
 Steam={firmware={},expanded={'steamdeck-images.steamos.cloud'},tests={}},
 Epic={firmware={},expanded={},tests={}}
}
-- Documented regional fXX01 metadata namespaces, separate from dXX01
-- firmware binaries. See docs-gameblock-firmware.md for source and limits.
for _,generation in ipairs({'ps3','ps4','ps5','psp2'})do
 local regions=generation=='psp2' and {'jp','us','au','uk','eu','kr','sa','tw','ru','mx','cn'} or {'au','br','cn','eu','hk','jp','kr','mx','ru','sa','tw','uk','us'}
 for _,region in ipairs(regions)do
  local d='f'..region..'01.'..generation..'.update.playstation.net'
  table.insert(M.presets.PlayStation.firmware,d)
  table.insert(M.presets.PlayStation.expanded,d)
 end
end
-- Direct official system-software download hosts (not shared game CDNs).
for _,d in ipairs({'dus01.ps3.update.playstation.net','pc.ps4.update.playstation.net','pc.ps5.update.playstation.net','dsa01.psv.update.playstation.net','djp01.ps4.update.playstation.net','dus01.ps5.update.playstation.net'})do table.insert(M.presets.PlayStation.expanded,d)end
local function must(v,msg)if not v then error(msg,0)end return v end
local function copy(a)local t={};for _,v in ipairs(a)do t[#t+1]=v end;return t end
local function array(t,max)
 must(type(t)=='table' and #t<=max,'列表超出限制')
 for k in pairs(t)do must(type(k)=='number' and k>=1 and k%1==0 and k<=#t,'无效列表')end
 return t
end
local function keys(t,allowed)
 must(type(t)=='table','无效配置')
 for k in pairs(t)do must(allowed[k],'未知配置字段')end
end
local function add(t,seen,x)if not seen[x]then t[#t+1]=x;seen[x]=true end end
local function domains(t,max)
 local out,seen={},{};for _,v in ipairs(array(t,max))do add(out,seen,must(G.domain(v),'请输入完整域名，不含通配符、路径或 IP'))end
 table.sort(out);return out
end
local function inside(d,s)return d==s or d:sub(-#s-1)=='.'..s end
M.inside=inside
function M.defaults()
 local rows={};for _,p in ipairs(M.order)do rows[#rows+1]={profile=p,enabled=false,approved=false,level='firmware',domains=copy(M.presets[p].firmware)}end
 return {version=1,revision=0,scope='global',devices={},allow={},rows=rows}
end
-- Strict parser; never interpolate request strings directly as nft tokens.
local function selector(s,ip)
 if type(s)~='string' or #s>64 then return nil end
 local mac=G.mac(s);if mac then return mac,'mac' end
 if s:find('[^0-9a-fA-F:.]') then return nil end
 local is6=s:find(':',1,true)~=nil
 local a=is6 and ip.IPv6(s) or ip.IPv4(s)
 if not a then return nil end
 local out=a:string()
 if type(out)~='string' or out:find('[^0-9a-fA-F:.]') then return nil end
 if is6 then if out=='::' or out=='::1' or out:match('^ff') or out:match('^::ffff:') then return nil end
 else
  local first=tonumber(out:match('^(%d+)%.'));if not first or first==0 or first==127 or first>=224 then return nil end
  if out~=s then return nil end
 end
 return out,is6 and 'ip6' or 'ip'
end
function M.compile(c,ip,rule_version)
 rule_version=rule_version or 2
 must(rule_version==1 or rule_version==2,"无效规则数据版本")
 keys(c,{version=true,revision=true,scope=true,devices=true,allow=true,rows=true})
 must(c.version==1 and type(c.revision)=='number' and c.revision>=0 and c.revision%1==0 and c.revision<9007199254740991,'无效配置版本')
 must(c.scope=='global' or c.scope=='devices','无效屏蔽范围')
 local devices,dset,types={}, {},{}
 for _,v in ipairs(array(c.devices,16))do
  local d,t=selector(v,ip);must(d,'请输入单播 MAC 或完整 IPv4/IPv6 地址')
  add(devices,dset,d);types[d]=t
 end
 table.sort(devices)
 local allow=domains(c.allow,32);local rows,seen={},{}
 for _,r in ipairs(array(c.rows,5))do
  keys(r,{profile=true,enabled=true,approved=true,level=true,domains=true})
  must(M.presets[r.profile] and not seen[r.profile] and type(r.enabled)=='boolean' and (r.approved==nil or type(r.approved)=='boolean'),'无效游戏平台')
  must(r.level=='firmware' or r.level=='expanded' or r.level=='platform','无效屏蔽强度')
  seen[r.profile]={profile=r.profile,enabled=r.enabled,approved=r.approved==true,level=r.level,domains=domains(r.domains,64)}
 end
 for _,p in ipairs(M.order)do rows[#rows+1]=must(seen[p],'缺少游戏平台')end
 local block,bset,pass,aset={}, {},{},{}
 local builtin={}
 local oldtests={PlayStation={'status.playstation.com'},Switch={'ctest.cdn.nintendo.net','ctest-ipv6.cdn.nintendo.net','ctest-dl-lp1.cdn.nintendo.net','ctest-ul-lp1.cdn.nintendo.net'}}
 for _,profile in ipairs(M.order)do
  local tests=M.presets[profile].tests
  if #tests>0 then builtin[#builtin+1]={profile=profile,domains=copy(tests)}end
  if rule_version==2 then for _,d in ipairs(tests)do add(pass,aset,d)end end
 end
 for _,d in ipairs(allow)do add(pass,aset,d)end
 local count=0
 for _,r in ipairs(rows)do
  if r.enabled then
   must(#r.domains>0,'此平台尚无固件域名；先完善规则')
   count=count+1
   if rule_version==1 then for _,d in ipairs(oldtests[r.profile]or{})do add(pass,aset,d)end end
   for _,d in ipairs(r.domains)do add(block,bset,d)end
  end
 end
 must(#block<=128,'启用的域名最多 128 条')
 must(count==0 or c.scope~='devices' or #devices>0,'请先绑定目标游戏设备')
 table.sort(pass);table.sort(block)
 -- Ancestor allow always wins, irrespective of platform. Child allow is
 -- rendered as a more-specific default-upstream rule (tested with dnsmasq).
 local effective={}
 for _,d in ipairs(block)do
  local omit=false
  for _,a in ipairs(pass)do if inside(d,a)then omit=true;break end end
  if not omit then effective[#effective+1]=d end
 end
 must(count==0 or #effective>0,'允许域名已覆盖全部启用规则')
 local lines={}
 for _,d in ipairs(effective)do lines[#lines+1]='local=/'..d..'/';lines[#lines+1]='address=/'..d..'/#'end
 for _,a in ipairs(pass)do
  for _,d in ipairs(effective)do if inside(a,d)then lines[#lines+1]='server=/'..a..'/#';break end end
 end
 local dns=table.concat(lines,'\n');if dns~='' then dns=dns..'\n'end
 local cfg={version=1,revision=c.revision,scope=c.scope,devices=devices,allow=allow,rows=rows}
 local rules={'table inet ponwrt_fwupdate {',' chain dns_local {','  type nat hook prerouting priority -105; policy accept;'}
 if c.scope=='devices' and #effective>0 then
  for _,d in ipairs(devices)do
   local field=types[d]=='mac' and 'ether saddr' or types[d]..' saddr'
   rules[#rules+1]='  iifname "br-lan" fib daddr type local '..field..' '..d..' meta l4proto { tcp, udp } th dport 53 redirect to :'..M.port
  end
 end
 rules[#rules+1]=' }';rules[#rules+1]='}'
 return {config=cfg,count=count,domains=effective,allow=pass,builtin=builtin,rule_version=rule_version,dns=dns,nft=table.concat(rules,'\n')..'\n'}
end
function M.suggest(profile,level,catalog)
 local p=must(M.presets[profile],'无效游戏平台')
 if level=='firmware' or level=='expanded' then return copy(p[level]) end
 must(level=='platform','无效屏蔽强度')
 local broad=must(catalog(profile).domains,'GeoSite 数据暂不可用')
 local out,seen={},{}
 for _,d in ipairs(broad)do add(out,seen,d)end
 for _,d in ipairs(p.expanded)do
  local covered=false;for _,v in ipairs(out)do if inside(d,v)then covered=true;break end end
  if not covered then add(out,seen,d)end
 end
 return out
end
function M.scoped_conf(plan,user,pid)
 return 'port='..M.port..'\ninterface=br-lan\nbind-dynamic\nno-resolv\nno-hosts\ncache-size=0\nserver=127.0.0.1#53\nno-dhcp-interface=br-lan\nuser='..user..'\npid-file='..pid..'\n'..plan.dns
end
return M
