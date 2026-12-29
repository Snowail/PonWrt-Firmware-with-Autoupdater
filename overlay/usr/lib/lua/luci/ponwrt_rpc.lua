-- SPDX-License-Identifier: MIT
-- rpcd's HTTP bridge supplies ubus_rpc_session as transport metadata. Native
-- rpcd has already checked authorization; never derive permissions/state from
-- this value. Accept only the actual metadata shape and strict method keys.
local M={}
function M.clean(a,spec)
 if type(a)~='table' or type(spec)~='table' then return nil end
 local sid=a.ubus_rpc_session
 if sid~=nil then
  if type(sid)~='string' or #sid~=32 or sid:find('[^0-9a-fA-F]') then return nil end
  a.ubus_rpc_session=nil
 end
 for k,v in pairs(a)do if spec[k]==nil or type(v)~=type(spec[k]) then return nil end end
 return a
end
return M
