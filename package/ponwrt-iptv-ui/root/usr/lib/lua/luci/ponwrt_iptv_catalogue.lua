-- SPDX-License-Identifier: Apache-2.0
-- Curated source pointers only. No channel URLs or remote assets are bundled.
-- Reviewed 2026-12-29–30; repo code/list license is separate from programme rights.
local P=require("luci.ponwrt_iptv_playlist")
local M={}
M.entries={
 {id="catalog-bj-cu-relay",title="北京联通 · 组播转播模板",region="北京",isp="联通",delivery="local_proxy",url="https://raw.githubusercontent.com/hex-ci/IPTV/main/beijing-unicom.m3u",reference="https://github.com/hex-ci/IPTV/blob/7ea7c66bfaa505864ab8a84b72375a7a4a51dd11/beijing-unicom.m3u",repo="hex-ci/IPTV",license="MIT",source_commit="7ea7c66bfaa505864ab8a84b72375a7a4a51dd11",observed_rows=189,verified="2026-12-29",relay_prefix="http://192.168.1.1:5140/"},
 {id="catalog-bj-cu",title="北京联通 · 原生组播",region="北京",isp="联通",delivery="multicast",url="https://raw.githubusercontent.com/qwerttvv/Beijing-IPTV/master/IPTV-Unicom-Multicast.m3u",reference="https://github.com/qwerttvv/Beijing-IPTV/blob/e34cdab48b3d65a293ffd8ed6b4dbfb10d439ba3/IPTV-Unicom-Multicast.m3u",repo="qwerttvv/Beijing-IPTV",license="CC0-1.0",source_commit="e34cdab48b3d65a293ffd8ed6b4dbfb10d439ba3",observed_rows=135,verified="2026-12-29"},
 {id="catalog-bj-cm",title="北京移动 · 原生组播",region="北京",isp="移动",delivery="multicast",url="https://raw.githubusercontent.com/qwerttvv/Beijing-IPTV/master/IPTV-Mobile-Multicast.m3u",reference="https://github.com/qwerttvv/Beijing-IPTV/blob/e34cdab48b3d65a293ffd8ed6b4dbfb10d439ba3/IPTV-Mobile-Multicast.m3u",repo="qwerttvv/Beijing-IPTV",license="CC0-1.0",source_commit="e34cdab48b3d65a293ffd8ed6b4dbfb10d439ba3",observed_rows=135,verified="2026-12-29"},
 {id="catalog-cq-cu-relay",title="重庆联通 · 组播转播模板",region="重庆",isp="联通",delivery="local_proxy",url="https://raw.githubusercontent.com/1715173329/CQCU-IPTV/master/cqcu-multicast-udpxy.m3u",reference="https://github.com/1715173329/CQCU-IPTV/blob/a68829c1693467a8fede5147a2810c8e3b227997/cqcu-multicast-udpxy.m3u",repo="1715173329/CQCU-IPTV",license="CC-BY-SA-4.0",source_commit="a68829c1693467a8fede5147a2810c8e3b227997",observed_rows=153,verified="2026-12-29",relay_prefix="http://immortalwrt.lan:4022/"},
 {id="catalog-cq-cu",title="重庆联通 · 原生组播",region="重庆",isp="联通",delivery="multicast",url="https://raw.githubusercontent.com/1715173329/CQCU-IPTV/master/cqcu-multicast.m3u",reference="https://github.com/1715173329/CQCU-IPTV/blob/a68829c1693467a8fede5147a2810c8e3b227997/cqcu-multicast.m3u",repo="1715173329/CQCU-IPTV",license="CC-BY-SA-4.0",source_commit="a68829c1693467a8fede5147a2810c8e3b227997",observed_rows=153,verified="2026-12-29"},
 {id="jsyd",title="江苏移动 · 单播",region="江苏",isp="移动",delivery="carrier_ott_hls",url="https://raw.githubusercontent.com/cicivi/jsyd-iptv/main/m3u/iptv.m3u8",reference="https://github.com/cicivi/jsyd-iptv/blob/4fd270b0b25ae9d0d577b5a8b807c780181ce4c5/m3u/iptv.m3u8",repo="cicivi/jsyd-iptv",license="GPL-2.0",source_commit="4fd270b0b25ae9d0d577b5a8b807c780181ce4c5",observed_rows=210,verified="2026-12-29"},
 {id="catalog-tj-cu-1",title="天津联通 · 组播转播模板 1",region="天津",isp="联通",delivery="local_proxy",url="https://raw.githubusercontent.com/hex-ci/IPTV/main/tianjin-unicom-1.m3u",reference="https://github.com/hex-ci/IPTV/blob/7ea7c66bfaa505864ab8a84b72375a7a4a51dd11/tianjin-unicom-1.m3u",repo="hex-ci/IPTV",license="MIT",source_commit="7ea7c66bfaa505864ab8a84b72375a7a4a51dd11",observed_rows=131,verified="2026-12-29",relay_prefix="http://192.168.68.8:5140/"},
 {id="catalog-tj-cu-2",title="天津联通 · 组播转播模板 2",region="天津",isp="联通",delivery="local_proxy",url="https://raw.githubusercontent.com/hex-ci/IPTV/main/tianjin-unicom-2.m3u",reference="https://github.com/hex-ci/IPTV/blob/7ea7c66bfaa505864ab8a84b72375a7a4a51dd11/tianjin-unicom-2.m3u",repo="hex-ci/IPTV",license="MIT",source_commit="7ea7c66bfaa505864ab8a84b72375a7a4a51dd11",observed_rows=131,verified="2026-12-29",relay_prefix="http://192.168.31.8:5140/"},
 {id="catalog-bj-ct",title="北京电信 · 原生组播",region="北京",isp="电信",delivery="multicast",url="https://raw.githubusercontent.com/OpenGG/bj-telecom-iptv/master/docs/iptv-multicast.m3u",reference="https://github.com/OpenGG/bj-telecom-iptv/blob/9b0b521397804f8e868f785243399778859ac637/docs/iptv-multicast.m3u",repo="OpenGG/bj-telecom-iptv",license="GPL-3.0",source_commit="9b0b521397804f8e868f785243399778859ac637",observed_rows=148,verified="2026-12-30",source_updated="2020-01-30",line_test_pending=true},
 {id="catalog-sc-cd-ct",title="四川成都电信 · 原生组播",region="四川",isp="电信",delivery="multicast",url="https://raw.githubusercontent.com/buildyuan/iptv/main/dx.txt",reference="https://github.com/buildyuan/iptv/blob/d024e86d083726ac47aa2a5043847fb8802e5d63/dx.txt",repo="buildyuan/iptv",license="MIT",source_commit="d024e86d083726ac47aa2a5043847fb8802e5d63",observed_rows=243,verified="2026-12-30",source_updated="2026-12-23",line_test_pending=true,format="genre_txt"},
}
local by_id={}
for _,s in ipairs(M.entries) do by_id[s.id]=s end
function M.get(id) return type(id)=="string" and by_id[id] or nil end
function M.file(s)
 if type(s)=="string" then s=M.get(s) end
 if type(s)~="table" or M.get(s.id)~=s or s.id=="jsyd" then return nil end
 return "subscription-"..s.id..".json"
end
function M.public(s)
 local out={}
 for k,v in pairs(s) do if k~="relay_prefix" and k~="format" then out[k]=v end end
 return out
end
-- Strict relay template adaptation: only the reviewed literal placeholder
-- authority/path is transformed. Store canonical multicast, never foreign
-- relay or arbitrary HTTP addresses. Existing relay export supplies our LAN.
-- A fixed reviewed source publishes UTF-8, comma-separated group/name and
-- multicast URI rows. Convert its legacy TXT into normal M3U, using the same
-- strict IPv4 multicast validation and the canonical parser for all fields.
-- Never apply this adapter to custom sources, an arbitrary URL, or HTTP rows.
local function genre_txt(raw)
 raw=raw:gsub("^\239\187\191",""):gsub("\r\n","\n")
 local rows,group={},nil
 for line in (raw.."\n"):gmatch("([^\n]*)\n") do
  if line~="" then
   assert(#line<=8192 and not line:find("\r",1,true))
   local name,uri=line:match("^(.+),([^,]+)$")
   assert(name and uri)
   if uri=="#genre#" then
    -- Validate group immediately even if it has no following channel.
    assert(#name<=100 and name~="" and P.export({{name="group",group=name,kind="multicast",channel="udp/239.0.0.1:1234"}},nil))
    group=name
   else
    assert(group and #rows<500)
    local ch=P.channel(uri)
    assert(ch)
    rows[#rows+1]={name=name,group=group,kind="multicast",channel=ch}
   end
  end
 end
 assert(#rows>0)
 return P.export(rows,nil)
end
function M.normalize(s,raw)
 assert(s and s.id~="jsyd" and type(raw)=="string" and #raw<=262144)
 if s.format=="genre_txt" then
  assert(M.get(s.id)==s and s.id=="catalog-sc-cd-ct")
  raw=genre_txt(raw)
 end
 if s.relay_prefix then
  raw=raw:gsub("\r\n","\n")
  local prefix=s.relay_prefix
  raw=raw:gsub("([^\n]+)",function(line)
   if line:sub(1,1)=="#" or line:sub(1,3)=="\239\187\191" then return line end
   assert(line:sub(1,#prefix)==prefix)
   local proto,addr=line:sub(#prefix+1):match("^(%a+)/([%d%.]+:%d+)$")
   assert(proto and (proto=="udp" or proto=="rtp") and P.channel(proto.."://@"..addr))
   return proto.."://@"..addr
  end)
 end
 local rows=P.parse(raw)
 for _,r in ipairs(rows) do assert(r.kind=="multicast" and r.channel) end
 return P.export(rows,nil),rows
end
function M.stored(s,raw)
 assert(s and s.id~="jsyd")
 local rows=P.parse(raw)
 for _,r in ipairs(rows) do assert(r.kind=="multicast" and r.channel) end
 return rows
end
return M
