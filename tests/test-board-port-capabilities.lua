-- Run with actual Lua/jsonc. Board runtime and config read-only fixtures.
local m=require'luci.ponwrt_board_ports'
local j=require'luci.jsonc'
local f=assert(io.open('overlay/usr/share/ponwrt/board-ports.json'));local matrix=j.parse(f:read('*a'));f:close()
assert(matrix.schema=='graphite-board-port-capabilities-v1' and #matrix.profiles==19)
local seen={}
for _,p in ipairs(matrix.profiles) do
 local key=p.board..':'..p.variant;assert(not seen[key]);seen[key]=true
 local F={readfile=function(path)
  if path=='/tmp/sysinfo/board_name' then return p.board..'\n' end
  if path=='/proc/device-tree/variant' then return p.variant~='standard' and p.variant..'\0' or nil end
 end}
 local q=m.profile(F,{model={id=p.board}},matrix);assert(q==p)
 assert(p.management_port=='lan1' and not m.wan2(p,'lan1') and p.wan2_max==1 and p.usb_wan2 and p.aggregation.supported==false)
 local actual={}
 for _,port in ipairs(p.ports) do
  assert(not actual[port.device]);actual[port.device]=port
  if port.medium=='usb-alias' or port.medium=='sfp' then assert(not m.wan2(p,port.device) and m.auxiliary(p,port.device)) end
 end
 for _,pair in ipairs(p.mirror.pairs) do assert(pair.source~=pair.dest and pair.dest~='lan1' and actual[pair.source].domain=='integrated-dsa' and actual[pair.dest].domain=='integrated-dsa' and m.mirror(p,pair.source,pair.dest)) end
 if p.profile=='fiberhome_an4475-g2' then assert(m.wan2(p,'lan5') and not m.auxiliary(p,'lan5') and actual.lan5.dsa_index==4)
 else assert(not m.wan2(p,'lan5')) end
 if p.board=='gemtek,xg2010g' then assert(#p.mirror.pairs==0 and actual.lan1.nominal_mbps==10000 and actual.lan2.nominal_mbps==10000) end
 if p.board=='fiberhome,hg5585f-cu' then assert(actual.lan1.nominal_mbps==1000 and m.mirror(p,'lan1','lan2') and not m.mirror(p,'lan2','lan1')) end
end
assert(not m.profile({readfile=function()end},{model={id='unknown'}},matrix))
assert(not m.profile({readfile=function()return 'bad' end},{model={id='nokia,xg-040g-md-ubi'}},matrix))
print('Board capability matrix: 19 profiles, variants, management, WAN2, mirror pairs, aggregation qualification PASS')
