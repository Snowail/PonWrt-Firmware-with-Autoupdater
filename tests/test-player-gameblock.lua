-- SPDX-License-Identifier: MIT
local root=arg[1] or "."
package.path=root.."/package/ponwrt-iptv-ui/root/usr/lib/lua/?.lua;"..root.."/overlay/usr/lib/lua/?.lua;"..package.path
local P=require("luci.ponwrt_iptv_playlist")
local G=require("luci.ponwrt_gameblock")
local function fails(f,...) assert(not pcall(f,...)) end
local raw='#EXTM3U\r\n#EXTINF:-1 group-title="地方",频道一\r\nudp://@239.1.2.3:1234\r\n#EXTINF:-1,频道二\nrtp://224.0.0.2:65535'
local rows=P.parse(raw)
assert(#rows==2 and rows[1].group=="地方" and rows[2].channel=="rtp/224.0.0.2:65535")
assert(P.export(rows,"http://10.0.0.1:4022"):find("http://10.0.0.1:4022/udp/239.1.2.3:1234",1,true))
local function m3u(url) return "#EXTM3U\n#EXTINF:-1,channel\n"..url end
for _,url in ipairs({"ftp://example.com/media","https://user:password@example.com/live","https://bad..example/live","http://example.com:65536/live","http://example.com/live%0a","https://example.com/live%zz","https://[::1]:0/live","http://192.0.2.00/live","udp://127.0.0.1:1234","udp://240.0.0.1:1234","udp://239.0.0.1:0","udp://239.0.0.1:65536","udp://239.0.00.1:1234","udp://239.0.0.1:1234/path","udp://239.0.0.1:1234?x","udp://239.0.0.1:1234\n#EXTVLCOPT:http-referrer=x","udp://239.0.0.1:1234\r","udp://@user:password@239.1.2.3:1234","rtp://[ff02::1]:123"}) do fails(P.parse,m3u(url)) end
for _,raw in ipairs({"","not playlist","#EXTM3U\n#EXTINF:-1,foo","#EXTM3U\n#EXT-X-STREAM-INF:abc\nhttps://example.com/script","#EXTM3U\n#EXTINF:-1,<script>\nudp://239.0.0.1:1234","#EXTM3U\n#EXTINF:-1,foo\n#EXTINF:-1,bar\nudp://239.0.0.1:1234"}) do fails(P.parse,raw) end
local ott="https://example.test/live/channel.m3u8?token=a%20b&x=2"
local mixed=raw.."\n#EXTINF:-1 group-title=\"OTT, group\",Example HTTP\n"..ott.."\n#EXTINF:-1,Example IPv6\nHTTP://[2001:db8::2]:8080/live"
local mr=P.parse(mixed)
assert(#mr==4 and mr[1].kind=="multicast" and mr[3].kind=="https" and mr[3].url==ott and mr[3].group=="OTT, group")
assert(mr[4].kind=="http" and mr[4].url=="HTTP://[2001:db8::2]:8080/live")
local counts=P.counts(mr);assert(counts.multicast==2 and counts.http==1 and counts.https==1)
local public=P.public_rows(mr);assert(public[1].channel and not public[3].url and not public[3].channel and public[3].kind=="https")
local direct=P.export(mr,nil);local relay=P.export(mr,"http://10.0.0.1:4022")
assert(direct:find(ott,1,true) and relay:find(ott,1,true))
assert(direct:find("udp://@239.1.2.3:1234",1,true) and relay:find("http://10.0.0.1:4022/udp/239.1.2.3:1234",1,true))
assert(not P.export(P.parse('#EXTM3U x-tvg-url="https://example.test/epg.xml"\n#EXTINF:-1 tvg-logo="https://example.test/logo.png",Name\n'..ott),nil):find("epg.xml",1,true))
fails(P.parse,m3u("https://example.test/"..string.char(192,128)))
fails(P.parse,m3u("https://example.test/"..string.rep("x",4096)))
fails(P.parse,"#EXTM3U\n"..string.rep("#EXTINF:-1,Example\nhttps://example.test/live\n",501))
assert(P.same_subnet("10.0.0.99","10.0.0.1",24))
assert(not P.same_subnet("10.0.1.99","10.0.0.1",24))
assert(not P.same_subnet("10.0.0.1","10.0.0.1",24))
assert(not P.same_subnet("::1","10.0.0.1",24))
assert(P.private4("192.168.1.1") and P.private4("172.31.1.1") and not P.private4("172.32.1.1") and not P.private4("127.0.0.1"))
for _,mac in ipairs({"00:00:00:00:00:00","01:aa:bb:cc:dd:ee","ff:ff:ff:ff:ff:ff","22:aa:bb:cc:dd:ee; drop","22:aa:bb:cc:dd:xx"}) do assert(not G.mac(mac)) end
for _,d in ipairs({"*.steamcontent.com","http://example.com","example.com/path","example.com:53","127.0.0.1","bad..example","-bad.example","example.com; flush ruleset"}) do assert(not G.domain(d)) end
local policy=G.compile({profile="Steam",mode="update",macs={"22:AA:BB:CC:DD:EE","22:aa:bb:cc:dd:ee"},domains={"SteamContent.com","steamcontent.com"}})
assert(#policy.macs==1 and #policy.domains==1)
assert(policy.nft:find('iifname "br-lan" ether saddr { 22:aa:bb:cc:dd:ee } oifname != "br-lan" ip daddr @gb4 counter drop',1,true))
assert(policy.nft:find('ip6 daddr @gb6 counter drop',1,true))
assert(not policy.nft:find("flush",1,true))
local all=G.compile({profile="Switch",mode="all",macs={"22:aa:bb:cc:dd:ee"},domains={}})
assert(all.nft:find('oifname != "br-lan" counter drop',1,true))
fails(G.compile,{profile="Custom",mode="all",macs={},domains={}})
fails(G.compile,{profile="Custom",mode="all",macs={"22:aa:bb:cc:dd:ee"},domains={"example.com"}})
fails(G.compile,{profile="Custom",mode="store",macs={"22:aa:bb:cc:dd:ee"},domains={}})
print("PASS playlist 31 cases; gameblock compiler 20 cases (strict input, scoped dual stack, rollback ownership)")
local dns=G.compile({profile="Epic",mode="store",strategy="dns",whole_lan=true,macs={},domains={"www.epicgames.com"}})
assert(dns.strategy=="dns" and dns.whole_lan and dns.nft==nil and #dns.macs==0)
fails(G.compile,{profile="Epic",mode="store",strategy="dns",whole_lan=false,macs={},domains={"www.epicgames.com"}})
fails(G.compile,{profile="Epic",mode="store",strategy="dns",whole_lan=true,macs={"22:aa:bb:cc:dd:ee"},domains={"www.epicgames.com"}})
fails(G.compile,{profile="Epic",mode="all",strategy="dns",whole_lan=true,macs={},domains={}})
print("PASS DNS-only whole-LAN explicitly confirmed; no MAC/route block pretence")
local dae=G.compile({profile="Steam",mode="store",strategy="dae",macs={"22:aa:bb:cc:dd:ee"},domains={"steamcontent.com"}})
assert(dae.dae=="mac('22:aa:bb:cc:dd:ee') && domain(suffix:steamcontent.com) -> block" and not dae.nft)
fails(G.compile,{profile="Steam",mode="all",strategy="dae",macs={"22:aa:bb:cc:dd:ee"},domains={}})
print("PASS DAE explicit export only")
