-- SPDX-License-Identifier: MIT
local M={}
function M.sha256(data)
 local n=require('nixio');local r,w=n.pipe();local r2,w2=n.pipe()
 if not r or not w or not r2 or not w2 then return nil end
 local pid=n.fork();if not pid then r:close();w:close();r2:close();w2:close();return nil end
 if pid==0 then
  w:close();r2:close()
  if not n.dup(r,n.stdin) or not n.dup(w2,n.stdout) then os.exit(1) end
  r:close();w2:close();n.exec('/bin/busybox','sha256sum');os.exit(127)
 end
 r:close();w2:close();local written=0
 while written<#data do local count=w:write(data:sub(written+1));if not count or count<=0 then break end;written=written+count end
 w:close()
 local pieces={} local length=0
 while length<96 do local x=r2:read(96-length);if not x or #x==0 then break end;pieces[#pieces+1]=x;length=length+#x end
 r2:close();local _,why,code=n.waitpid(pid)
 if written~=#data or why~='exited' or code~=0 then return nil end
 local h=table.concat(pieces):match('^([0-9a-f]+)%s+%-');return h and #h==64 and h or nil
end
return M
