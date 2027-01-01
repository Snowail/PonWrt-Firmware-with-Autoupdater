-- SPDX-License-Identifier: MIT
-- Only the verified primary xPON identity options; no calibration/board data.
local M={}
local function need(ok,err) if not ok then error(err,0) end end
local function val(s,k) local v=s[k];need(v==nil or type(v)=='string','registration_config');return v or '' end
local function ascii(v,max) return type(v)=='string' and #v<=max and not v:find('[^ -~]') end
local function serial(v) return #v==16 and not v:find('[^%x]') or #v==12 and v:sub(1,4):match('^[A-Za-z0-9]+$') and not v:sub(5):find('[^%x]') end
local function registration(v)
 -- Native ponctl accepts a bare printable string as text, or an explicit
 -- text: / hex: prefix. Add text: so user strings beginning with reserved
 -- keywords are interpreted literally by the native identity parser.
 if v:match('^hex:') then return #v==76 and not v:sub(5):find('[^%x]') and v or nil end
 if v:match('^text:') then return #v>5 and ascii(v:sub(6),36) and v or nil end
 return #v>0 and ascii(v,36) and 'text:'..v or nil
end
local known={['']=true,gpon=true,xgpon=true,xgspon=true,['epon-1g']=true,['epon-10g-1g']=true,['epon-10g-10g']=true}
-- Intersect the pinned driver's MAC and optical frontend capability tables.
-- GPON is not implemented by the MAC; only 10G EPON modes offered by the
-- native UI are exposed. Do not infer capabilities from the current link alone.
local frontends={['airoha,en7572']={'','xgpon','xgspon','epon-10g-1g','epon-10g-10g'},['airoha,paged-bosa']={'','xgpon','epon-10g-1g'}}
function M.capabilities(F)
 local function text(p)
  local v=F.readfile(p);return type(v)=='string' and #v<=256 and v or ''
 end
 local root='/sys/firmware/devicetree/base/soc';local mac=root..'/ethernet@1fb64000'
 local compat=text(mac..'/compatible')
 if compat~='airoha,an7581-xpon-mac\0' and compat~='airoha,an7583-xpon-mac\0' then return nil end
 local ph=text(mac..'/optical-front-end');if #ph~=4 or ph=='\0\0\0\0' then return nil end
 local nodes,count={},0
 local function visit(path,depth)
  count=count+1;if count>1024 then return false end
  if text(path..'/phandle')==ph or text(path..'/linux,phandle')==ph then nodes[#nodes+1]=path end
  if depth==0 then return true end
  local iter=F.dir(path);if not iter then return false end
  for n in iter do
   if n~='.' and n~='..' and n:match('^[%w,._+@%-]+$') then
    local p=path..'/'..n;local st=F.lstat(p)
    if st and st.type=='dir' and not visit(p,depth-1) then return false end
   end
  end
  return true
 end
 if not visit(root,5) or #nodes~=1 then return nil end
 local modes
 for c in text(nodes[1]..'/compatible'):gmatch('([^%z]+)') do if frontends[c] then modes=frontends[c];break end end
 if not modes then return nil end
 local boot=text(mac..'/airoha,default-line-mode'):gsub('%z$','');if boot=='' then boot='xgpon' end
 local cmdline=F.readfile('/proc/cmdline') or '';if #cmdline>4096 then return nil end
 for name in cmdline:gmatch('%S+') do local v=name:match('^xpon%.mode=(.+)$');if v then boot=v end end
 if not known[boot] or boot=='' then return nil end
 local ok=false;for _,m in ipairs(modes) do if m==boot then ok=true end end
 -- Retaining an unsupported driver default is possible on a legacy config;
 -- do not offer selecting it anew.
 if not ok then local t={};for _,m in ipairs(modes) do if m~='' then t[#t+1]=m end end;modes=t end
 return {modes=modes,default_mode=boot}
end
local function identify(rows,requested,cap)
 local x,b,seen=nil,nil,0
 for _,s in ipairs(rows) do
  if s['.type']=='xpon' and s.device=='pon0' then need(not x,'registration_config');x=s end
 end
 need(x and x['.name']=='line0','registration_config')
 local configured=val(x,'mode');need(known[configured],'registration_config')
 local mode=requested~=nil and requested or configured;need(known[mode],'registration_optical_mode')
 local effective=mode=='' and cap and cap.default_mode or mode
 local epon=effective:match('^epon%-')~=nil
 local typ=epon and 'oam' or 'omci'
 for _,s in ipairs(rows) do
  if s['.type']==typ and s.line==x['.name'] then need(not b,'registration_config');b=s end
 end
 need(b and b['.name']==(epon and 'line0_oam' or 'line0_omci') and b.device==(epon and 'oam0' or 'omci0'),'registration_config')
 local loid=not epon or val(b,'operator')=='ctc'
 return x,b,mode,not epon,loid
end
local function profile(rows,capable,mode,cap)
 local x,b,mode,sn,loid=identify(rows,mode,cap)
 local s={ok=true,mode=mode,serial_supported=sn,loid_supported=loid,
  has_serial=sn and val(x,'serial_number')~='',has_registration=sn and val(x,'registration_id')~='',
  has_loid=loid and val(b,'loid')~='',has_loid_password=loid and val(b,'loid_password')~=''}
 local mode=sn and val(b,'auth_mode') or ''
 s.mode_selectable=capable==true and sn and loid
 s.explicit=s.mode_selectable and (mode=='loid' or mode=='password')
 s.group=s.explicit and (mode=='loid' and 'loid' or 'serial') or s.has_loid and 'loid' or sn and 'serial' or loid and 'loid' or 'none'
 return s
end
function M.status(rows,capable,cap)
 local s=profile(rows,capable,nil,cap);s.optical_modes={};s.profiles={}
 for _,m in ipairs(cap and cap.modes or {}) do
  local ok,p=pcall(profile,rows,capable,m,cap)
  if ok then s.optical_modes[#s.optical_modes+1]=m;s.profiles[m=='' and 'auto' or m]=p end
 end
 return s
end
function M.plan(rows,a,capable,cap)
 local x,b,mode,sn,loid=identify(rows,nil,cap)
 local original=mode;local requested=a.optical_mode
 if requested~=nil then
  need(type(requested)=='string' and known[requested],'registration_optical_mode')
  if requested~=original then
   local allowed=false;for _,m in ipairs(cap and cap.modes or {})do if requested==m then allowed=true end end
   need(allowed,'registration_optical_mode');x,b,mode,sn,loid=identify(rows,requested,cap)
  end
 end
 -- Blank fields are never writes. New credential groups alone choose the
 -- native authentication mode; common SN and optical-mode-only edits do not.
 local allowed={serial=sn,registration=sn,loid=loid,loid_password=loid}
 local fields={serial={'line0','serial_number',x},registration={'line0','registration_id',x},loid={b['.name'],'loid',b},loid_password={b['.name'],'loid_password',b}}
 local sets={}
 if mode~=original then sets[#sets+1]={'line0','mode',mode} end
 for _,k in ipairs({'serial','registration','loid','loid_password'}) do
  local supplied=a[k];need(supplied==nil or type(supplied)=='string','registration_value')
  local value=supplied or ''
  if value~='' then
   need(allowed[k],'registration_group')
   if k=='serial' then need(serial(value),'registration_serial')
   elseif k=='registration' then value=registration(value);need(value,'registration_password')
   else need(ascii(value,k=='loid' and 24 or 12),'registration_value') end
   local f=fields[k]
   if value~=val(f[3],f[2]) then sets[#sets+1]={f[1],f[2],value} end
  end
 end
 local password=(a.registration or '')~=''
 local loid_entered=(a.loid or '')~='' or (a.loid_password or '')~=''
 if loid_entered then need((a.loid or '')~='' or val(b,'loid')~='','registration_loid_required') end
 if sn and loid and (password or loid_entered) then
  need(capable==true,'registration_mode_unavailable')
  -- Both newly supplied groups use native legacy/unset mode, which sends
  -- both saved credentials. Switching never deletes an inactive credential.
  local auth=password and loid_entered and '' or password and 'password' or 'loid'
  if auth~=val(b,'auth_mode') then sets[#sets+1]={b['.name'],'auth_mode',auth} end
 end
 return sets
end
return M
