#!/usr/bin/lua5.1
local J,D,F = require('luci.jsonc'),require('luci.ponwrt_diag'),require('nixio.fs')
local function main(m,a)
 if type(a)~='table' then error('invalid',0) end
 if a.ubus_rpc_session~=nil then
  local x=a.ubus_rpc_session
  if type(x)~='string' or #x~=32 or not x:match('^%x+$') then error('invalid',0) end
  a.ubus_rpc_session=nil
 end
 local allowed=m=='run' and {tool=true,target=true,family=true,rr=true,port=true,rate=true,direction=true,accept=true} or {}
 for k in pairs(a) do if not allowed[k] then error('invalid',0) end end
 if m=='tools' then
  local out={}
  for k,v in pairs({ping='/bin/ping',ping6='/bin/ping6',traceroute='/bin/traceroute',traceroute6='/bin/traceroute6',dig='/usr/bin/dig',iperf3='/usr/bin/iperf3'}) do
   out[k]=F.access(v,'x') and F.access('/usr/bin/timeout','x') or false
  end
  return {ok=true,tools=out}
 end
 assert(m=='run')
 local argv=D.args(a,require('luci.ip'))
 if not F.access(argv[1],'x') or not F.access(argv[5],'x') then error('missing',0) end
 local chunks,total,truncated={},0,false
 local function collect(s)
  if total<12288 then local part=s:sub(1,12288-total);chunks[#chunks+1]=part;total=total+#part;if #s>#part then truncated=true end
  else truncated=true end
 end
 local res=require('luci.sys').process.exec(argv,collect,collect,false)
 local str=table.concat(chunks):gsub('[^\032-\126\n\t]','?')
 return {ok=true,code=res.code or -1,output=str,truncated=truncated}
end
local ok,result=pcall(function()
 local raw=io.read(2049) or ''
 if #raw>2048 then error('invalid',0) end
 local a=raw=='' and {} or J.parse(raw);return main(arg[1],a)
end)
local msg=not ok and tostring(result) or ''
print(J.stringify(ok and result or {ok=false,error=msg:match('^[%w_]+$') and msg or 'internal'}))
