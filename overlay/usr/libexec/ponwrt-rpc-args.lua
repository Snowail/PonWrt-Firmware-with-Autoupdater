#!/usr/bin/lua5.1
-- SPDX-License-Identifier: MIT
-- Fixed internal parser for shell-backed RPCs. No command/path arguments,
-- transport session is validated and discarded, never used as authority.
local J=require('luci.jsonc');local R=require('luci.ponwrt_rpc')
local specs={smartdns={status={},probe={}},setup={intro={},status={},mark={state=''}},local_tools={usb_status={},ntp_status={},usb_apply={mode=''},wired_status={},wired_apply={action='',port='',proto='',username='',password='',vlan=''},draft={device='',proto='',apn=''},wol={mac='',zone=''},ntp_set={zone='',enable=''}}}
local spec=specs[arg[1]] and specs[arg[1]][arg[2]]
if not spec or arg[3] then os.exit(1) end
local raw=io.read(4097) or '{}';if raw==''then raw='{}'end
if #raw>4096 or not raw:match('^%s*{') then os.exit(1) end
local ok,a=pcall(J.parse,raw)
if not ok or not R.clean(a,spec)then os.exit(1)end
print(next(a) and J.stringify(a) or '{}')
