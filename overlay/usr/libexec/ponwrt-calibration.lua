#!/usr/bin/lua5.1
-- SPDX-License-Identifier: MIT
local J=require("luci.jsonc")
local spec={modelBackup={ack="String"},modelStart={ack="String"},modelDownload={token="String",which="String",offset=0},modelChunk={token="String",which="String",offset=0,hex="String"},modelPreview={token="String",model="String",serial="String",mac="String",confirmed=true,direct=true},modelCommit={token="String",phrase="String",confirmed=true,direct=true},legacyStart={ack="String",target="String"},legacyDownload={token="String",offset=0},legacyChunk={token="String",which="String",offset=0,hex="String"},legacyPreview={token="String",model="String",serial="String",mac="String",confirmed=true,direct=true},legacyCommit={token="String",phrase="String",confirmed=true,direct=true},status={},backup={ack="String"},register={ack="String"},start={target="String"},download={token="String",which="String",offset=0},chunk={token="String",which="String",offset=0,hex="String"},preview={token="String"},commit={token="String",phrase="String",confirmed=true}}
if arg[1]=="list" then local out=J.stringify(spec);out=out:gsub('("status"%s*:%s*)%[%]','%1{}');print(out);return end
if not spec[arg[1]] then os.exit(1) end
local ok,result=pcall(function()
 local buf=io.read(17001) or "{}";if #buf>17000 then error("request_size",0) end
 local a=J.parse(buf);if not require("luci.ponwrt_rpc").clean(a,spec[arg[1]]) then error("request",0) end
 local S=require("luci.ponwrt_cal_storage")
 if arg[1]:match("^model") then return require("luci.ponwrt_cal_generic").call(arg[1],a) end
 if arg[1]=="status" then
  local p=require("luci.ponwrt_cal_generic_storage").profile()
  if p.profile~=S.profile then return require("luci.ponwrt_cal_generic").status() end
 end
 return require("luci.ponwrt_cal_flow").call(S,J,arg[1],a)
end)
if not ok then result={ok=false,error=(type(result)=="string" and #result<48 and result:match("^[a-z_]+$")) or "operation_failed"} end
print(J.stringify(result))
