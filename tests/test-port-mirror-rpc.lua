-- Run with real ARM64 Lua/Nixio/JSON and simulated only TC + physical ports.
-- QA_DIR must be an isolated, root-owned empty temporary directory.
local fs=require'nixio.fs'
local nx=require'nixio'
local j=require'luci.jsonc'
local m=require'luci.ponwrt_mirror'
local base=assert(os.getenv'QA_DIR')
assert(fs.lstat(base,'type')=='dir' and fs.lstat(base,'uid')==0)
local dir=base..'/mirror'
local script=assert(fs.readfile('overlay/usr/libexec/rpcd/ponwrt.mirror'))
script=script:gsub('^#![^\n]*','')
script=assert(script:gsub("'/tmp/ponwrt%-mirror'","'"..dir.."'"):gsub("'/sbin/tc'","'/bin/sh'"))
m.supported=function() return true end
m.ports=function() return {{name='lan1',chip='chip',ifindex=1},{name='lan2',chip='chip',ifindex=2},{name='lan3',chip='other',ifindex=3}} end
local tc={ingress={},egress={}}
local added=0
local nocap=false
local fail_egress=false
local function direction(s) if s:find(' ingress ',1,true) or s:find(' ingress$',1) then return 'ingress' end return 'egress' end
package.loaded['luci.sys']={
 exec=function(cmd)
  if cmd:find('qdisc show',1,true) then return '[{"kind":"clsact"}]' end
  local d=cmd:match('filter show dev lan1 (%a+)')
  assert(d and tc[d],cmd)
  return #tc[d]>0 and j.stringify(tc[d]) or '[]'
 end,
 call=function(cmd)
  local d=direction(cmd)
  if cmd:find('filter add',1,true) then
   if nocap or fail_egress and d=='egress' then return 1 end
   local cookie=assert(cmd:match('cookie ([0-9a-f]+)'))
   tc[d]={{pref=64991,kind='matchall',protocol='all',chain=0},
    {pref=64991,kind='matchall',protocol='all',chain=0,options={handle=1,in_hw=true,actions={{kind='mirred',mirred_action='mirror',direction='egress',to_dev='lan2',cookie=cookie}}}}}
   added=added+1
   return 0
  elseif cmd:find('filter del',1,true) then tc[d]={};return 0 end
  error(cmd)
 end
}
local function rpc(method,params)
 local reader,printer=io.read,print
 local output
 io.read=function() return params and j.stringify(params) or '{}' end
 print=function(s) output=s end
 arg={'call',method}
 local ok,err=pcall(assert(loadstring(script)))
 io.read,print=reader,printer
 assert(ok,err);assert(output)
 return assert(j.parse(output))
end
-- Assert the wire-level JSON, not just Lua-decoded empty tables: rpcd
-- only registers methods whose signature is a JSON object.
local printer,out=print,nil
print=function(v) out=v end
arg={'list'};assert(loadstring(script))();print=printer
assert(out=='{"status":{},"start":{"source":"String","dest":"String","direction":"String","confirm":"String"},"stop":{}}',out)
local request={source='lan1',dest='lan2',direction='both',confirm='mirror-own-network'}
local r=rpc('status');assert(r.ok and r.available and not r.active and r.state=='disabled')
assert(fs.lstat(dir,'modedec')==700 and fs.lstat(dir..'/lock','modedec')==600)
local d=request.dest;request.dest='lan3';assert(rpc('start',request).error=='invalid');request.dest=d
r=rpc('start',request);assert(r.ok and r.active and r.state=='hardware' and added==2)
assert(fs.lstat(dir..'/state','modedec')==600 and fs.lstat(dir..'/state','nlink')==1)
assert(not fs.lstat(dir..'/pending'))
assert(rpc('start',request).error=='active')
r=rpc('stop');assert(r.ok and not r.active and not fs.lstat(dir..'/state'))
assert(#tc.ingress==0 and #tc.egress==0)
nocap=true;r=rpc('start',request);assert(r.error=='hardware' and not fs.lstat(dir..'/state'));nocap=false
fail_egress=true;r=rpc('start',request);assert(r.error=='hardware' and #tc.ingress==0 and not fs.lstat(dir..'/state'));fail_egress=false
-- Wrong ownership of the filter must preserve journal and not delete it.
r=rpc('start',request);assert(r.ok)
local previous=tc.ingress[2].options.actions[1].cookie;tc.ingress[2].options.actions[1].cookie='wrong'
r=rpc('stop');assert(r.error=='cleanup' and fs.lstat(dir..'/state') and #tc.ingress==2)
tc.ingress[2].options.actions[1].cookie=previous
r=rpc('stop');assert(r.ok and not r.active)
-- Refuse a symlink state; never read or replace it.
assert(fs.symlink('/dev/null',dir..'/state'))
r=rpc('status');assert(r.error=='state')
assert(fs.lstat(dir..'/state','type')=='lnk')
assert(fs.unlink(dir..'/state'))
assert(fs.unlink(dir..'/lock') and fs.rmdir(dir))
print('ARM64 native nixio + rpc state and cleanup tests: PASS')
