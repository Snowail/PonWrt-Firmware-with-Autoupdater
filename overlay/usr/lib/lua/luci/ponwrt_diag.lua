-- Fixed argv; no shell, raw command, listen mode, filenames or arbitrary options.
local M={}
local function ck(v,msg) if not v then error(msg,0) end end
local function valid_host(s,ip)
 ck(type(s)=='string' and #s>=1 and #s<=253 and s:match('^[%w:]') and not s:find('[^%w.:%-]'),'target')
 if s:find(':',1,true) then ck(ip.IPv6(s),'target');return '6' end
 if s:match('^[%d%.]+$') then ck(ip.IPv4(s),'target');return '4' end
 local n=s:gsub('%.$',''); ck(#n>0 and n:sub(-1)~='.' and not n:find('%.%.'),'target')
 for l in n:gmatch('[^.]+') do ck(#l<=63 and l:match('^[A-Za-z0-9]') and l:match('[A-Za-z0-9]$'),'target') end
 return 'name'
end
local bin={ping4='/bin/ping',ping6='/bin/ping6',trace4='/bin/traceroute',trace6='/bin/traceroute6',dig='/usr/bin/dig',iperf='/usr/bin/iperf3'}
function M.args(a,ip)
 local f=a.family local h=a.target
 ck(f=='4' or f=='6','family')
 local kind=valid_host(h,ip);ck(a.tool=='dig' or kind=='name' or kind==f,'family')
 local cmd={'/usr/bin/timeout','-k','1','10'}
 local function add(...) for _,v in ipairs({...}) do cmd[#cmd+1]=v end end
 if a.tool=='ping' then add(bin['ping'..f],'-c','3','-W','2','-w','6',h)
 elseif a.tool=='traceroute' then add(bin['trace'..f],'-n','-m','10','-q','1','-w','1',h)
 elseif a.tool=='dig' then
  ck(kind=='name','name');ck(a.rr=='A' or a.rr=='AAAA' or a.rr=='CNAME' or a.rr=='MX','rr')
  add(bin.dig,'+time=2','+tries=1','+noall','+comments','+answer','-t',a.rr,h)
 elseif a.tool=='iperf3' then
  ck(a.accept==true,'consent')
  ck(type(a.port)=='string' and #a.port<=5 and a.port:match('^[1-9]%d*$') and tonumber(a.port)<=65535,'port')
  ck(a.rate=='10M' or a.rate=='100M' or a.rate=='1G','rate')
  ck(a.direction=='up' or a.direction=='down','direction')
  add(bin.iperf,'-'..f,'-c',h,'-p',a.port,'-t','3','-P','1','-b',a.rate,'--connect-timeout','2500')
  if a.direction=='down' then add('-R') end
 else error('tool',0) end
 return cmd
end
return M
