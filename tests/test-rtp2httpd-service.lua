-- Runs exact service helper under native ARM64 interpreter; private mocked
-- filesystem/ubus/nft plus real native JSON parser. No router/network changes.
local path=assert(arg[1])
local native=require'luci.jsonc'
local rows,files,commands,created,commits={},{},{},{},0
local C={}
function C:foreach(pkg,kind,fn) for _,v in pairs(rows) do if pkg=='udpxy' and (not kind or v['.type']==kind) then fn(v) end end;if pkg=='firewall' then fn({name='iptv',network={'iptv'}}) end end
function C:delete(pkg,name) for i,v in ipairs(rows) do if v['.name']==name then table.remove(rows,i);return true end end end
function C:add(pkg,kind) local v={['.name']='new',['.type']=kind};rows[#rows+1]=v;return 'new' end
function C:set(pkg,name,k,v) for _,s in ipairs(rows) do if s['.name']==name then s[k]=v;return true end end end
function C:commit() commits=commits+1;return true end
package.loaded.uci={cursor=function()return C end}
package.loaded['nixio.fs']={readfile=function(p)return files[p] end,lstat=function(p)return files[p] and {type='reg'} end,rename=function(a,b)files[b]=files[a];files[a]=nil;return true end}
package.loaded.nixio={open=function(p) return {writeall=function(_,v)files[p]=v;return true end,close=function()end} end}
local popen=io.popen;local exit=os.exit
io.popen=function(s) local txt=commands[s:gsub(' 2>/dev/null$','')];return {read=function()return txt end,close=function()end} end
os.exit=function(rc)error('exit:'..rc,0)end
local function run(mode,expect)
 arg[1]=mode;local ok,v=pcall(dofile,path);assert(not ok and v=='exit:'..expect,tostring(v))
end
local function init()
 rows={{['.name']='cfg1',['.type']='udpxy',disabled='0',port='4022',bind='10.0.0.1',source='10.9.0.2'}}
 files={};commits=0
 commands={
  ['ubus -t 3 call network.interface dump']=native.stringify({interface={{interface='lan',up=true,l3_device='br-lan',['ipv4-address']={{address='10.0.0.1'}}},{interface='iptv',up=true,l3_device='pon0.99',['ipv4-address']={{address='10.9.0.2'}}}}}),
  ['nft -j list table inet ponwrt_iptv']=native.stringify({nftables={{chain={hook='input',prio=-6,name='iptv_input'}}}}),
  ['nft -n list chain inet ponwrt_iptv iptv_input']='chain iptv_input {\n ip daddr 10.0.0.1 tcp dport 4022 iifname != { "lo", "br-lan" } counter packets 3 bytes 40 drop\n}',
  ['netstat -lnt']='tcp 0 0 10.0.0.1:4022 0.0.0.0:* LISTEN\n'}
end
init();run('render',0);local cfg=assert(files['/var/run/ponwrt-rtp2httpd.conf']);assert(cfg:find('upstream-interface-multicast = pon0.99',1,true) and cfg:find('10.0.0.1 4022',1,true) and not cfg:find('external-m3u',1,true));run('check',0)
init();rows[1].source='pon0.99';run('render',0)
init();commands['netstat -lnt']='tcp 0 0 0.0.0.0:4022 0.0.0.0:* LISTEN';run('check',1)
init();rows[1].disabled='1';run('render',1)
init();rows[1].bind='0.0.0.0';run('render',1)
init();rows[1].source='wan';run('render',1)
init();commands['nft -n list chain inet ponwrt_iptv iptv_input']=commands['nft -n list chain inet ponwrt_iptv iptv_input']:gsub('drop','accept');run('render',1)
init();commands['nft -n list chain inet ponwrt_iptv iptv_input']=commands['nft -n list chain inet ponwrt_iptv iptv_input']:gsub('drop','ip saddr 10.0.0.0/24 drop');run('render',1)
init();commands['nft -j list table inet ponwrt_iptv']=native.stringify({nftables={{chain={hook='forward',prio=-6,name='iptv_input'}}}});run('render',1)
init();rows[1].bogus='bad';rows[1].max_clients='200';run('migrate',1);assert(#rows==1 and rows[1].disabled=='1' and rows[1].bind=='10.0.0.1' and rows[1].source=='10.9.0.2' and rows[1].port=='4022' and rows[1].graphite_reconfigure=='1' and not rows[1].bogus and commits==1)
init();files['/etc/config/udpxy']='exact';files['/etc/ponwrt-iptv.nft']='guard';files['/etc/ponwrt-iptv-manager/managed.json']=native.stringify({service='udpxy',request={mode='http'},expected={udpxy={data='exact'},nft={data='guard'}},services={udpxy={enabled=true,running=true}}});run('migrate',0);assert(commits==0 and rows[1].disabled=='0')
files['/etc/ponwrt-iptv-manager/pending.json']='pending';run('migrate',1);assert(commits==0)
init();rows={{['.name']='cfg1',['.type']='udpxy',disabled='1',port='4022',respawn='1',verbose='0',status='1'}};run('migrate',1);assert(commits==0 and not rows[1].graphite_reconfigure)
io.popen=popen;os.exit=exit
print('PASS rtp2httpd exact runtime rendering/guard/listener and compatible legacy migration (13 cases)')
