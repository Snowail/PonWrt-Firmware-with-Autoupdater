-- SPDX-License-Identifier: MIT
-- Canonical per-board static capabilities. Runtime ownership and link checks
-- remain the responsibility of each consumer; this never probes or writes.
local M={}
local function parse(s)
 local ok,j=pcall(require,'luci.jsonc');if not ok then return nil end
 local good,v=pcall(j.parse,s or '');return good and v or nil
end
function M.profile(F,board,matrix)
 board=board or parse(F.readfile('/etc/board.json'))
 matrix=matrix or parse(F.readfile('/usr/share/ponwrt/board-ports.json'))
 if type(board)~='table' or type(matrix)~='table' or matrix.schema~='graphite-board-port-capabilities-v1' or type(matrix.profiles)~='table' then return nil end
 local name=type(board.model)=='table' and board.model.id
 local runtime=F.readfile('/tmp/sysinfo/board_name')
 runtime=runtime and runtime:match('^%s*(.-)%s*$')
 if not name then name=runtime end
 if type(name)~='string' or (runtime and runtime~='' and runtime~=name) then return nil end
 local variant=F.readfile('/proc/device-tree/variant')
 variant=variant and variant:gsub('%z',''):match('^%s*(.-)%s*$') or 'standard'
 if variant=='' then variant='standard' end
 for _,p in ipairs(matrix.profiles) do if p.board==name and p.variant==variant then return p end end
 return nil
end
function M.port(p,name)
 for _,x in ipairs(p and p.ports or {}) do if x.device==name then return x end end
end
function M.wan2(p,name)
 local x=M.port(p,name)
 return x and x.wan2_candidate==true and x.management~=true or false
end
function M.auxiliary(p,name)
 local x=M.port(p,name)
 return x and x.variant_only==true and (x.medium=='usb-alias' or x.medium=='sfp') or false
end
function M.mirror(p,source,dest)
 for _,x in ipairs(p and p.mirror and p.mirror.pairs or {}) do if x.source==source and x.dest==dest then return true end end
 return false
end
return M
