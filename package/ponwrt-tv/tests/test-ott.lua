-- Production pure parser exercised with actual ARM64 Lua 5.1.
local O=dofile(arg[1])
local function rejected(f,...)local ok=pcall(f,...);assert(not ok)end
for _,a in ipairs({"0.0.0.0","10.0.0.1","127.0.0.1","100.64.1.1","169.254.169.254","172.16.1.1","192.168.1.1","192.0.2.1","198.18.1.1","198.51.100.1","203.0.113.1","224.0.0.1","240.0.0.1","255.255.255.255","0177.0.0.1","::1"}) do assert(not O.public4(a),a) end
assert(O.public4("93.184.216.34"))
for _,u in ipairs({
 "http://127.0.0.1/a","http://127.1/a","http://2130706433/a","http://0x7f.0.0.1/a","http://[::1]/a","http://a.lan/a","http://lan/a","http://a.example.net:22/a","http://user:pass@a.example.net/a","ftp://a.example.net/a","http://a.example.net/a#fragment","http://a.example.net/a%0d%0aX","http://a.example.net/a/%2e%2e/x","http://a.example.net/a/%252e/x","http://a.example.net/a/../x","http://a.example.net/a//x","http://a.example.net:080/a","http://a.example.net/a\\b","http://a.example.net/a?x=%00","http://a.example.net/a?x=%","http://a.example.net/a?x=%ff\n"}) do assert(not O.url(u),u) end
local root=assert(O.url("http://ott.example.net:8403/channel/index.m3u8?opaque=1"))
assert(root.kind=="hls" and root.base=="/channel/" and root.port==8403)
assert(O.url("https://OTT.EXAMPLE.NET:443/path/live.ts?x=abc%3D").raw=="https://ott.example.net/path/live.ts?x=abc%3D")
assert(O.resource(root,root,"segment-1.ts").raw=="http://ott.example.net:8403/channel/segment-1.ts")
assert(O.resource(root,root,"/channel/v/media.m3u8"))
-- Approved manifest/redirect URI delegation may change public host or
-- normalize legitimate relative paths; never downgrade, escape URL root,
-- interpret encoded traversal, or authorize private/credential destinations.
assert(O.resource(root,root,"../other.ts").path=="/other.ts")
assert(O.resource(root,root,"/other.ts").path=="/other.ts")
assert(O.resource(root,root,"//edge.example.net:8403/a.ts").origin=="http://edge.example.net:8403")
assert(O.resource(root,root,"http://edge.example.net:8403/channel/x.ts").origin=="http://edge.example.net:8403")
assert(O.resource(root,root,"https://edge.example.net/channel/x.ts").scheme=="https")
assert(O.resource(root,root,"?x=y").raw=="http://ott.example.net:8403/channel/index.m3u8?x=y")
assert(O.resource(root,root,"./part.ts?param=x:y").path=="/channel/part.ts")
for _,r in ipairs({"../../other.ts","/channel/%2fetc/a.ts","/channel/%2e%2e/x","file:///etc/passwd","http://user:pass@edge.example.net/a.ts","http://127.0.0.1/a.ts","https://169.254.169.254/latest/meta-data","http://edge.local/a.ts","http://edge.example.net:22/a"})do assert(not O.resource(root,root,r),r) end
-- Real Jiangsu operator CDN metadata included changing literal public IPv4
-- targets. Bind a literal directly, without asking DNS or broadening routes.
local literal=assert(O.resolve(root,"http://93.184.216.34:8403/edge/stream.ts?x=secret"))
local ip,dev=O.public_target(literal,function(cmd)assert(cmd=="ip -4 route get 93.184.216.34");return "93.184.216.34 dev pppoe-wan src 93.184.216.40\n" end,function(cmd)assert(cmd=="ubus call network.interface.wan status");return {up=true,l3_device="pppoe-wan"} end)
assert(ip=="93.184.216.34" and dev=="pppoe-wan")
local secure=assert(O.url("https://edge.example.net/path/index.m3u8"))
assert(not O.resolve(secure,"http://edge.example.net/a.ts"))
assert(O.resolve(secure,"//new.example.net/a.ts").raw=="https://new.example.net/a.ts")
local signed=assert(O.resolve(root,"https://cdn.example.net/edge/./a/../index?token=abc%3D"))
assert(signed.raw=="https://cdn.example.net/edge/index?token=abc%3D")
local rows,skip=O.m3u('#EXTM3U\n#EXTINF:-1 group-title="中文",合成 A\nhttp://ott.example.net:8403/channel/a.ts\n#EXTINF:-1,组播\nudp://239.1.1.1:1234\n#EXTINF:-1,重复\nhttp://ott.example.net:8403/channel/a.ts\n',function(u)return u:match("^udp://")end)
assert(#rows==1 and rows[1].group=="中文" and skip==1)
rejected(O.m3u,'#EXTM3U\n#EXTINF:-1,A\n#EXTVLCOPT:http-user-agent=x\nhttp://ott.example.net/a\n',function()return false end)
local ln,items=O.manifest("#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:2\n#EXT-X-MEDIA-SEQUENCE:1\n#EXTINF:2.000,\ns1.ts\n#EXTINF:2.000,\n/channel/s2.ts\n#EXT-X-ENDLIST\n",root,root,0)
assert(#items==2 and items[1].kind=="segment" and items[2].url=="http://ott.example.net:8403/channel/s2.ts")
-- Exact witnessed carrier shape: CRLF, EXT-X-PROGRAM-DATE-TIME, and
-- EXTINF decimal with no comma/title. Canonical output is consumable by
-- browsers; opaque resources still derive strictly from the following URI.
local actual='#EXTM3U\r\n#EXT-X-VERSION:4\r\n#EXT-X-TARGETDURATION:10\r\n#EXT-X-MEDIA-SEQUENCE:1\r\n#EXT-X-PROGRAM-DATE-TIME:2026-01-01T00:00:00Z\r\n#EXTINF:10\r\nhttps://edge.example.net/live/fixture-1.ts?opaque=fixture\r\n#EXT-X-PROGRAM-DATE-TIME:2026-01-01T00:00:10Z\r\n#EXTINF:10.5\r\nfixture-2.ts\r\n'
local l2,i2=O.manifest(actual,root,root,0)
assert(#i2==2 and i2[1].kind=="segment" and i2[1].url=="https://edge.example.net/live/fixture-1.ts?opaque=fixture" and i2[2].url=="http://ott.example.net:8403/channel/fixture-2.ts")
assert(table.concat(l2,"\n"):find("#EXTINF:10,\n1",1,true) and table.concat(l2,"\n"):find("#EXTINF:10.5,\n2",1,true))
for _,value in ipairs({"","...","10.2.3","10URI=customer","key=example","NaN","1e9","-10","10\t","10 https://stream.example.net/","10?opaque=x"}) do rejected(O.manifest,"#EXTM3U\n#EXTINF:"..value.."\nfixture.ts\n",root,root,0) end
rejected(O.manifest,"#EXTM3U\n#EXTINF:10\nhttp://127.0.0.1/private.ts\n",root,root,0)
rejected(O.manifest,"#EXTM3U\n#EXTINF:10\n#EXTINF:10\nfixture.ts\n",root,root,0)
local master,variants=O.manifest("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=2000000\nmedia/index.m3u8\n",root,root,0)
assert(#variants==1 and variants[1].kind=="playlist" and variants[1].depth==1)
local _,cdn=O.manifest("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nhttps://new.example.net/channel/extensionless?x=abc%3D\n",root,root,0)
assert(cdn[1].url=="https://new.example.net/channel/extensionless?x=abc%3D" and cdn[1].ref=="https://new.example.net/channel/extensionless?x=abc%3D")
for _,x in ipairs({
 "#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI=\"key\"\n#EXTINF:2,\na.ts\n",
 "#EXTM3U\n#EXT-X-MAP:URI=\"init.mp4\"\n#EXTINF:2,\na.m4s\n",
 "#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,URI=\"https://evil.example.net/a.m3u8\"\n#EXT-X-STREAM-INF:BANDWIDTH=1\nv.m3u8\n",
 "#EXTM3U\n#EXT-X-PRELOAD-HINT:TYPE=PART,URI=\"x.ts\"\n#EXTINF:2,\na.ts\n",
 "#EXTM3U\n#EXTINF:2,\nhttps://127.0.0.1/x.ts\n",
 "#EXTM3U\n#EXTINF:2,\n../../x.ts\n",
 "#EXTM3U\nhttp://ott.example.net:8403/channel/a.ts\n",
 "#EXTM3U\n#EXT-X-BYTERANGE:100@100\n#EXTINF:2,\na.ts\n"}) do rejected(O.manifest,x,root,root,0) end
print("PASS actual ARM64 strict OTT M3U, URL/IPv4/rebinding/traversal/manifest allowlist")
