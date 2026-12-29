-- Native OpenWrt per-instance discovery (sanitized 0.9 real router shape).
package.path='overlay/usr/lib/lua/?.lua;'..package.path
local D=require('luci.ponwrt_gameblock_dns')
local cfg='/var/etc/dnsmasq.conf.cfg01411c'
local dir='/tmp/dnsmasq.cfg01411c.d'
local files={}
local function file(p,content,mode,kind)
 files[p]={data=content or '',type=kind or 'reg',uid=0,modedec=mode or 644,nlink=1,modestr=kind=='dir' and 'rwxr-xr-x' or 'rw-r--r--'}
end
file('/tmp','',1777,'dir');files['/tmp'].modestr='rwxrwxrwt'
file('/var','tmp',777,'lnk');file('/var/etc','',755,'dir');file(dir,'',755,'dir')
local raw='conf-file=/etc/dnsmasq.conf\nbind-dynamic\nlocal-service\ninterface=br-lan\ninterface=ztfixture\nconf-dir='..dir..'\nconf-file=/usr/share/dnsmasq/dhcpbogushostname.conf\n'
file(cfg,raw)
-- Actual supervisor and worker have the same generated config, twice in
-- the supervisor argv; an unrelated stale /var/etc file is not running.
file('/proc/8917/cmdline','/usr/sbin/dnsmasq\0-C\0'..cfg..'\0-k\0')
file('/proc/8888/cmdline','/sbin/ujail\0-C\0/usr/share/ujail/dnsmasq.json\0--\0/usr/sbin/dnsmasq\0-C\0'..cfg..'\0-k\0')
file('/var/etc/dnsmasq.conf.stale','conf-dir=/tmp/dnsmasq.stale.d\n')
local F={lstat=function(p)local f=files[p];if f then f.size=#f.data;return f end end,readfile=function(p)return files[p]and files[p].data end,readlink=function(p)return files[p]and files[p].data end}
local function get(pids)return D.discover(F,pids or '8917 8888\n')end
local function bad(fn)assert(not pcall(fn))end
local found=get();assert(found.dir==dir and found.config==cfg and found.local_only)
-- Optional scoped daemon: skip only exact app-owned PID and root files.
file(D.scoped,'test',600);file('/var/run/ponwrt-fwupdate-dnsmasq.pid','9999\n',644)
file('/proc/9999/cmdline','/usr/sbin/dnsmasq\0--conf-file='..D.scoped..'\0')
assert(get('9999 8917 8888').dir==dir)
files['/var/run/ponwrt-fwupdate-dnsmasq.pid'].data='1234\n';bad(function()get('9999 8917 8888')end)
-- Independent native instance and unrecognized config both rejected.
file('/proc/777/cmdline','/usr/sbin/dnsmasq\0-C\0/var/etc/dnsmasq.conf.stale\0');bad(function()get('8917 777')end)
file('/proc/777/cmdline','/usr/sbin/dnsmasq\0-C\0/etc/foreign.conf\0');bad(function()get('8917 777')end)
bad(function()get('8917 12345')end)
for _,path in ipairs({'/tmp/dnsmasq.cfgOTHER.d','/tmp/dnsmasq.cfg01411c.d,*.conf','/etc/anything','/tmp/../etc'})do files[cfg].data='local-service\nconf-dir='..path..'\n';bad(get)end
files[cfg].data=raw..'conf-dir='..dir..'\n';bad(get);files[cfg].data=raw
files[dir].type='lnk';bad(get);files[dir].type='dir';files[dir].modedec=777;bad(get);files[dir].modedec=755
files[cfg].type='lnk';bad(get);files[cfg].type='reg';files[cfg].modedec=666;bad(get);files[cfg].modedec=644
files['/var'].data='/foreign';bad(get);files['/var'].data='tmp'
files[dir]=nil;bad(get);file(dir,'',755,'dir')
file('/tmp/dnsmasq.d','',755,'dir');files[cfg].data=raw:gsub(dir,'/tmp/dnsmasq.d')
assert(get().dir==D.legacy)
local retries=0;assert(D.wait_same(found,function()retries=retries+1;if retries<3 then error('starting')end;return found end,function()end))
assert(retries==3 and not D.wait_same(found,function()return {dir=D.legacy,config=cfg}end,function()error('must not wait on changed instance')end))
print('PASS native per-instance dnsmasq conf-dir discovery: real cfg01411c supervisor/worker, legacy path, scoped PID, stale files, multiple/unknown/symlink/writable rejection')
