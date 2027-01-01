local m=dofile('overlay/usr/lib/lua/luci/ponwrt_multiwan.lua')
local q={enabled=true,mode='failover',carrier_preference=true,links={{interface='wan',device='wan0',carrier='mobile',weight=3,priority=1,health='up',latency=30},{interface='ponwrt_cellular',device='usb0',carrier='unicom',weight=1,priority=2,health='up',latency=20}},rules={}}
local d={mobile={'198.18.0.42/32'},unicom={'198.18.0.43/32'},telecom={'198.18.0.44/32'}}
local function save(n) local f=assert(io.open('/tmp/graphite-mwan-'..n..'.nft','w'));f:write(m.render(q,'br-lan',{'10.0.0.0/8'},d));f:close() end
save('carrier')
q.carrier_preference=false;q.mode='weighted';save('weighted')
q.mode='latency';save('latency')
q.links[2].health='down';save('failed')
