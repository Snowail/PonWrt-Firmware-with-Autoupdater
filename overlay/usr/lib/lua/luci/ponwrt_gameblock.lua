-- SPDX-License-Identifier: MIT
-- Pure, bounded policy compiler. No network access or shell invocation.
local M={}
local profiles={Switch=true,PlayStation=true,Xbox=true,Steam=true,Epic=true,Custom=true}
local modes={update=true,store=true,online=true,platform=true,all=true}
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
-- Only reviewed platform-owned service suffixes are imported. The groups
-- also contain game microsites, publishers, developer tools and CDN tenants.
-- These are not equivalent to a console service, so don't import them.
local groups={
 Switch={name="NINTENDO",roots={"nintendo.com","nintendo.net","nintendo.co.jp","nintendo.co.kr","nintendo.com.hk","nintendo.tw","nintendo.eu","nintendo.co.uk","nintendoswitch.com","nintendoswitch.net","nintendoswitch.cn","nintendoswitch.com.cn","nintendonetwork.net","nintendostore.com","nintendo3ds.com","nintendodsi.com"}},
 PlayStation={name="PLAYSTATION",roots={"playstation.com","playstation.net","playstationnetwork.com","sonyentertainmentnetwork.com"}},
 Xbox={name="XBOX",roots={"xbox.com","xboxlive.com","xboxlive.cn","xboxservices.com","xbox360.com","xboxone.com","xboxgamepass.com","gamepass.com","xboxplayanywhere.com"}},
 Steam={name="STEAM",roots={"steampowered.com","steamcontent.com","steamcommunity.com","steamstatic.com","steamusercontent.com","steamgames.com","steamserver.net","steamchina.com","steam-api.com","steam-chat.com","steamconnecttest.com"}},
 Epic={name="EPICGAMES",roots={"epicgames.com","epicgamescdn.com","eac-cdn.com","easy.ac","easyanticheat.net","egdownload.fastly-edge.com"}}
}
-- Protobuf reader for V2Ray GeoSiteList. Bounded seeks skip all unrelated
-- group payloads; no full database allocation, no regex evaluation.
local function varint(f,limit)
 local value,scale=0,1
 for i=1,5 do
  must(f:seek() < limit,"Invalid GeoSite length")
  local b=must(f:read(1),"Truncated GeoSite"):byte()
  value=value+(b%128)*scale
  if b<128 then must(value<=4294967295,"Invalid GeoSite varint");return value end
  scale=scale*128
 end
 error("Invalid GeoSite varint",0)
end
local function fields(f,limit,fn)
 while f:seek()<limit do
  local key=varint(f,limit);local wt=key%8;local id=math.floor(key/8)
  must(id>0,"Invalid GeoSite field")
  if wt==0 then
   if fn(id,wt,varint(f,limit),nil)==false then must(f:seek("set",limit)==limit,"Invalid GeoSite position");return end
  elseif wt==2 or wt==1 or wt==5 then
   local length=wt==2 and varint(f,limit) or wt==1 and 8 or 4
   local start=f:seek();local stop=start+length
   must(stop<=limit,"Invalid GeoSite field length")
   if fn(id,wt,length,stop)==false then must(f:seek("set",limit)==limit,"Invalid GeoSite position");return end
   must(f:seek()<=stop and f:seek("set",stop)==stop,"Invalid GeoSite position")
  else error("Invalid GeoSite wire type",0) end
 end
 must(f:seek()==limit,"Invalid GeoSite size")
end
function M.catalog(path,profile)
 local group=must(groups[profile],"请选择受支持的游戏平台")
 local f=must(io.open(path,"rb"),"GeoSite 暂不可用")
 local ok,result=pcall(function()
  local size=must(f:seek("end"),"Invalid GeoSite size")
  must(size>0 and size<=32*1024*1024 and f:seek("set",0)==0,"Invalid GeoSite size")
  local match,domainset,total=0,{},0
  local allowed={}
  for _,d in ipairs(group.roots)do allowed[d]=true end
  fields(f,size,function(id,wt,len,stop)
   if id~=1 then return end
   must(wt==2,"Invalid GeoSite group")
   local first=f:seek();local category
   fields(f,stop,function(i,w,l)
    if i==1 then must(w==2 and l>0 and l<=96 and not category,"Invalid GeoSite category");category=must(f:read(l),"Truncated GeoSite");if category~=group.name then return false end end
   end)
   if category~=group.name then return end
   match=match+1;must(match==1,"Duplicate GeoSite category")
   must(f:seek("set",first)==first,"Invalid GeoSite position")
   fields(f,stop,function(i,w,l,end_)
    if i~=2 then return end
    must(w==2 and l>0 and l<=65536,"Invalid GeoSite domain record")
    total=total+1;must(total<=2048,"GeoSite group too large")
    local typ,value
    fields(f,end_,function(j,k,z)
     if j==1 then must(k==0 and typ==nil,"Invalid GeoSite domain type");typ=z
     elseif j==2 then
      must(k==2 and value==nil,"Invalid GeoSite domain value")
      if z>0 and z<=253 then value=must(f:read(z),"Truncated GeoSite domain") else value=false end
     end
    end)
    -- RootDomain=2; Plain/Regex/Full would change matching semantics.
    if typ==2 and value and allowed[value] and M.domain(value)==value then domainset[value]=true end
   end)
  end)
  must(match==1,"GeoSite 未包含此平台")
  local out={};for _,d in ipairs(group.roots)do if domainset[d]then out[#out+1]=d end end
  must(#out>0,"GeoSite 未包含已核对的平台服务域名")
  return {category=group.name,mode="platform",domains=out,total=total}
 end)
 f:close()
 if not ok then error(result,0)end
 return result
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
