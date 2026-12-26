-- SPDX-License-Identifier: MIT
-- Pure, bounded policy compiler. No network access or shell invocation.
local M={}
local profiles={Switch=true,PlayStation=true,Xbox=true,Steam=true,Epic=true,Custom=true}
local modes={update=true,store=true,online=true,all=true}
local function must(v,msg) if not v then error(msg,0) end return v end
function M.mac(s)
 if type(s)~="string" or not s:match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") then return nil end
 s=s:lower();if tonumber(s:sub(1,2),16)%2~=0 or s=="00:00:00:00:00:00" then return nil end
 return s
end
function M.domain(s)
 if type(s)~="string" then return nil end
 s=s:lower()
 if #s>253 or not s:find("%.") or s:find("[^a-z0-9.%-]") or s:find("%.%.") or s:sub(1,1)=="." or s:sub(-1)=="." or s:match("^[%d.]+$") then return nil end
 for label in s:gmatch("[^.]+") do if #label>63 or label:sub(1,1)=="-" or label:sub(-1)=="-" then return nil end end
 return s
end
function M.compile(r)
 must(type(r)=="table" and profiles[r.profile] and modes[r.mode],"无效游戏平台或屏蔽模式")
 local strategy=r.strategy or "nft"
 must(strategy=="nft" or strategy=="dns" or strategy=="dae","无效匹配方式")
 must(type(r.macs)=="table" and #r.macs<=16,"无效 MAC 列表")
 if strategy=="dns" then
  must(r.mode~="all" and #r.macs==0 and r.whole_lan==true,"DNS-only 必须显式选择所有使用本机 DNS 的局域网客户端且仅域名模式")
 else must(#r.macs>=1,"选择 1–16 个直接连接的 LAN 设备") end
 local macs,seen={},{}
 for _,m in ipairs(r.macs) do
  m=must(M.mac(m),"无效单播 MAC 地址")
  if not seen[m] then macs[#macs+1]=m;seen[m]=true end
 end
 local domains={};seen={}
 must(type(r.domains)=="table" and #r.domains<=64,"最多64个域名")
 if r.mode~="all" then
  for _,d in ipairs(r.domains) do
   d=must(M.domain(d),"请输入可验证的完整域名，不含协议、通配符、端口或路径")
   if not seen[d] then domains[#domains+1]=d;seen[d]=true end
  end
  must(#domains>0,"必须指定域名")
 else must(#r.domains==0,"全联网屏蔽不使用域名") end
 if strategy=="dns" then
  return {profile=r.profile,mode=r.mode,strategy=strategy,whole_lan=true,macs=macs,domains=domains}
 end
 if strategy=="dae" then
  must(r.mode~="all","DAE 导出仅支持域名匹配；未捕获流量不能保证屏蔽")
  local rules={}
  for _,m in ipairs(macs) do
   for _,d in ipairs(domains) do rules[#rules+1]="mac('"..m.."') && domain(suffix:"..d..") -> block" end
  end
  return {profile=r.profile,mode=r.mode,strategy=strategy,macs=macs,domains=domains,dae=table.concat(rules,"\n")}
 end
 local src='iifname "br-lan" ether saddr { '..table.concat(macs,", ")..' } '
 local prefix=src..'oifname != "br-lan" '
 local rules={
  'table inet ponwrt_gameblock {',
  ' set gb4 { type ipv4_addr; flags timeout; timeout 10m; size 4096; }',
  ' set gb6 { type ipv6_addr; flags timeout; timeout 10m; size 4096; }',
  ' chain forward { type filter hook forward priority -10; policy accept;'
 }
 if r.mode=="all" then rules[#rules+1]='  '..prefix..'counter drop;'
 else
  rules[#rules+1]='  '..prefix..'ip daddr @gb4 counter drop;'
  rules[#rules+1]='  '..prefix..'ip6 daddr @gb6 counter drop;'
 end
 rules[#rules+1]=' }';rules[#rules+1]='}'
 return {profile=r.profile,mode=r.mode,strategy=strategy,macs=macs,domains=domains,nft=table.concat(rules,"\n").."\n"}
end
return M
