local M,IP=require('luci.ponwrt_dns'),require('luci.ip')
local rows={
 {['.type']='ponwrt-upstream',ip='119.29.29.29'},
 {['.type']='ponwrt-upstream',ip='tls://dns.alidns.com:853'},
 {['.type']='ponwrt-upstream',ip='https://dns.alidns.com/dns-query'},
 {['.type']='ponwrt-upstream',ip='2400:3200::1'},
 {['.type']='ponwrt-rule',kind='forward',domain='example.com',target='https://1.1.1.1/dns-query',enabled='1'}}
local unmarked=M.build({},rows,{},IP,{},false)
local marked=M.build({},rows,{},IP,{},true)
assert(not unmarked:find('-set-mark',1,true))
assert(marked:find('server 119.29.29.29 -bootstrap-dns -set-mark 4194304',1,true))
assert(marked:find('server-tls tls://dns.alidns.com:853 -set-mark 4194304',1,true))
assert(marked:find('server-https https://dns.alidns.com:443/dns-query -set-mark 4194304',1,true))
assert(marked:find('server 2400:3200::1 -bootstrap-dns\n',1,true))
assert(marked:find('server-https https://1.1.1.1:443/dns-query -group ponwrt_1 -exclude-default-group -set-mark 4194304',1,true))
print(marked)
