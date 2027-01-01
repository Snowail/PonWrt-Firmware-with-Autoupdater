local m=require'luci.ponwrt_mirror'
local p={{name='lan1',chip='a',ifindex=1},{name='lan2',chip='a',ifindex=2},{name='lan3',chip='b',ifindex=3},{name='lan4',chip='a',ifindex=1}}
assert(m.validpair(p,'lan1','lan2'))
assert(not m.validpair(p,'lan1','lan1'))
assert(not m.validpair(p,'lan1','lan3'))
assert(not m.validpair(p,'lan1','lan4'))
assert(not m.validpair(p,'pon0','lan2'))
assert(not m.validpair(p,'lan1;foo','lan2'))
assert(#m.directions('both')==2 and #m.directions('ingress')==1 and not m.directions('bogus'))
local state={pref=64991,cookie='123',dest='lan2'}
local summary={pref=64991,kind='matchall',protocol='all',chain=0}
local a={kind='mirred',mirred_action='mirror',direction='egress',to_dev='lan2',cookie='123'}
local row={pref=64991,kind='matchall',protocol='all',chain=0,options={handle=1,in_hw=true,actions={a}}}
assert(m.own({summary,row},state)==row)
assert(m.hw(row))
row.options.not_in_hw=true; assert(not m.hw(row));row.options.not_in_hw=nil
assert(m.own({},state)==false)
assert(m.own({summary},state)==nil)
a.cookie='other';assert(m.own({summary,row},state)==nil); a.cookie='123'
a.to_dev='lan3';assert(m.own({summary,row},state)==nil);a.to_dev='lan2'
assert(m.own({summary,row,row},state)==nil)
row.options.handle=2;assert(m.own({summary,row},state)==nil)
assert(m.own(nil,state)==nil)
print('mirror parser and policy: PASS')
