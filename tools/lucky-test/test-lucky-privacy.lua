-- Run on exact target ARM64 Lua/Nixio via qemu, or a real OpenWrt image.
-- Only test path, fixture ownership (non-root build runner), and closed-source
-- core query are adapted; full production M.base/caching/mode checks execute.
local audit, root, upstream, module, fixture = arg[1], arg[2], arg[3], arg[4], arg[5]
-- With no upstream or fixture, the same harness runs against the actual
-- assembled rootfs in CI; the private test root must already exist.
module = module or audit.."/overlay/usr/lib/lua/luci/lucky_core.lua"
local fs, n, json = require "nixio.fs", require "nixio", require "luci.jsonc"
local realstat = fs.lstat
local uid = realstat(root).uid
local foreign, race, basedir
fs.lstat = function(path)
 local s, why, detail = realstat(path)
 if s and s.uid == uid then s.uid = 0 end
 if s and path == foreign then s.uid = 12345 end
 if s and race and path == basedir .. "/lucky_base.lkcf" then
  race = race + 1
  if race == 3 then s.modedec=777; s.modestr="rwxrwxrwx" end
 end
 return s, why, detail
end
local function read(path)
 local f=assert(io.open(path,"rb")); local d=f:read("*a"); f:close(); return d
end
local function write(path,d)
 local f=assert(io.open(path,"wb")); assert(f:write(d)); assert(f:close())
end
local function remove(path)
 local s=realstat(path)
 if not s then return end
 if s.type=="dir" then
  for name in fs.dir(path) do if name ~= "." and name ~= ".." then remove(path.."/"..name) end end
  assert(fs.rmdir(path))
 else assert(fs.unlink(path)) end
end
local target, work, bin = root.."/config", root.."/work", root.."/binary"
remove(target); remove(work); fs.unlink(bin)
assert(fs.mkdir(target,"700")); assert(fs.mkdir(work,"700")); write(bin,"binary-fixture"); assert(fs.chmod(bin,"755"))
basedir=target
local base=target.."/lucky_base.lkcf"
local admin=target.."/admin.toml"
local actual=fixture and read(fixture) or string.rep("synthetic-legacy-fixture",600)
local m, calls, realquery=0,0,false
local function query(path,workdir,args)
 calls=calls+1
 assert(path==bin and args[1]=="-baseConfInfo")
 local snapshot=args[3].."/lucky_base.lkcf"
 assert(realstat(args[3]).modedec==700 and realstat(snapshot).modedec==600)
 assert(read(snapshot)==read(basedir.."/lucky_base.lkcf"))
 if realquery then
  local p=assert(io.popen("'"..audit.."/x86-asset/lucky' -baseConfInfo -cd '"..args[3].."' 2>/dev/null","r"))
  local out=p:read("*a"); p:close()
  return json.parse(out) or json.parse(out:match("\n(%s*{.*})%s*$") or "")
 end
 -- Model the core rewriting the *snapshot* during a read. It must never
 -- affect the original file or leak its password fields into the cache.
 write(snapshot,"rewritten")
 return {BaseConfigure={AdminWebListenPort=16601,SafeURL="",AllowInternetaccess=false,AdminPassword="not-for-cache"}}
end
local function build(path)
 local source=read(path)
 source=source:gsub('"/usr/bin/lucky"', '"'..bin..'"')
 source=source:gsub('"/tmp/lucky_base_info"', '"'..work..'/cache"')
 source=source:gsub('"/tmp/lucky_core_info"', '"'..work..'/info"')
 source=source:gsub("local function base_directory%(%)%s.-M.config_directory =", "local function base_directory() return select(2, ...)() end\nM.config_directory =")
 -- Lua 5.1 doesn't allow vararg in nested function, bind outer callback.
 source=source:gsub("local function base_directory%(%) return select%(2, %.%.%.%)%(%) end", "local dir_provider = select(2, ...); local function base_directory() return dir_provider() end")
 source=source:gsub("local function query%(path, work, args%).-local function probe","local query = ...\nlocal function probe")
 return assert(loadstring(source))(query,function() return basedir end)
end
local old=upstream and upstream~="" and build(upstream)
m=build(module)
local function reject(label, instance)
 local c=calls
 assert(not pcall((instance or m).base,work,remove),label)
 assert(c==calls,label.." invoked query")
 print("PASS reject "..label)
end
local function accept(label)
 local original=read(base); local mode=realstat(base).modedec
 local v=m.base(work,remove)
 assert(v.BaseConfigure.AdminWebListenPort==16601,label)
 assert(read(base)==original and realstat(base).modedec==mode,label.." changed live file")
 assert(not read(work.."/cache"):find("AdminPassword",1,true),label.." leaked password")
 print("PASS accept "..label)
end
reject("absent")
assert(not realstat(base))
write(base,""); assert(fs.chmod(base,"666")); reject("empty")
write(base,actual); assert(fs.chmod(base,"666"))
if old then reject("original firmware exact legacy mode",old) end
accept("legacy 0666 in private 0700 directory")
accept("cached refresh")
if fixture then
 fs.unlink(work.."/cache"); realquery=true
 accept("actual official Lucky 3.5.0 -baseConfInfo query")
 realquery=false
end
assert(fs.chmod(target,"755")); reject("public directory plus 0666")
assert(fs.chmod(target,"770")); reject("writable directory")
assert(fs.chmod(target,"700")); foreign=target; reject("foreign directory owner"); foreign=nil
foreign=base; reject("foreign file owner"); foreign=nil
assert(fs.chmod(root,"777")); reject("writable ancestor"); assert(fs.chmod(root,"700"))
foreign=root; reject("foreign ancestor"); foreign=nil
assert(fs.chmod(base,"777")); reject("unexpected mode")
assert(fs.chmod(base,"600")); accept("root-only mode remains supported")
assert(fs.chmod(base,"666")); fs.unlink(base); assert(fs.symlink(bin,base)); reject("symlink base")
assert(fs.unlink(base)); assert(fs.link(bin,base)); reject("hardlinked base")
assert(fs.unlink(base)); write(base,string.rep("X",1024*1024+1)); assert(fs.chmod(base,"666")); reject("oversize")
write(base,actual); assert(fs.chmod(base,"666")); write(admin,"private admin fixture"); assert(fs.chmod(admin,"666")); reject("administrator mode 0666 still forbidden"); assert(fs.unlink(admin))
write(target.."/.admin.commit","incomplete"); reject("admin commit marker"); assert(fs.unlink(target.."/.admin.commit"))
write(target.."/.admin.boot","incomplete"); reject("admin recovery marker"); assert(fs.unlink(target.."/.admin.boot"))
race=0; reject("mode changed during snapshot"); race=nil
-- Recreate the inode as the core can do when saving a setting.
write(target.."/new", actual); assert(fs.chmod(target.."/new","666")); assert(fs.rename(target.."/new",base)); accept("atomic replacement to 0666")
print("ALL LUCKY CONFIG PRIVACY REGRESSIONS PASSED")
