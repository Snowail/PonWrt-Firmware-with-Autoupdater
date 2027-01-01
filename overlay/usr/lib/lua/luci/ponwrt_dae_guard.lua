-- Strict safety gate for the first effective DAE traffic routing rule.
-- Native DAE 2.1.3 merger appends children after parent section items (see
-- config/config_merger.go at pinned 0d85246). Thus an unconditional first
-- root routing rule wins over all included routing blocks. We do not guess
-- at custom alias semantics or attempt to rewrite the user's configuration.
local M={}
M.rule='pname(smartdns) -> must_direct'
local function lex(src)
 if type(src)~='string' or #src>524288 or src:find('%z') then return nil end
 local t,i,line={},1,1
 local function add(v,k) t[#t+1]={v=v,k=k,line=line} end
 while i<=#src do
  local c=src:sub(i,i)
  if c=='\n' then line=line+1;i=i+1
  elseif c:match('%s') then i=i+1
  elseif c=='#' then i=src:find('\n',i,true) or #src+1
  elseif c=='"' or c=="'" then
   local q=c;local start=i;i=i+1;local closed=false
   while i<=#src do local v=src:sub(i,i)
    if v=='\\' then i=i+2
    elseif v==q then i=i+1;closed=true;break
    elseif v=='\n' then line=line+1;i=i+1
    else i=i+1 end
   end
   if not closed then return nil end
   add(src:sub(start+1,i-2),'quoted')
  elseif src:sub(i,i+1)=='->' or src:sub(i,i+1)=='&&' or src:sub(i,i+1)=='||' then add(src:sub(i,i+1),'punct');i=i+2
  elseif c:find('[{}(),:!;%[%]]') then add(c,'punct');i=i+1
  else
   local start=i
   while i<=#src do
    local v=src:sub(i,i);local pair=src:sub(i,i+1)
    if v:match('%s') or v=='#' or v=='"' or v=="'" or v:find('[{}(),:!;%[%]]') or pair=='->' or pair=='&&' or pair=='||' then break end
    i=i+1
   end
   if i==start then return nil end
   add(src:sub(start,i-1),'bare')
  end
  if #t>100000 then return nil end
 end
 return t
end
function M.check(src)
 local t=lex(src);if not t then return false,'syntax' end
 local depth,at=0,nil
 for _,x in ipairs(t) do if x.k=='punct' then if x.v=='{' then depth=depth+1 elseif x.v=='}' then depth=depth-1;if depth<0 then return false,'syntax' end end end end
 if depth~=0 then return false,'syntax' end
 depth=0
 for i,x in ipairs(t) do
  if depth==0 and x.k=='bare' and x.v=='routing' and t[i+1] and t[i+1].k=='punct' and t[i+1].v=='{' then
   -- Root routing sections merge in source order. Ignore wholly empty
   -- routing sections but never skip an existing preceding rule.
   if not (t[i+2] and t[i+2].v=='}' and t[i+2].k=='punct') then at=i+2;break end
  end
  if x.k=='punct' then if x.v=='{' then depth=depth+1 elseif x.v=='}' then depth=depth-1;if depth<0 then return false,'syntax' end end end
 end
 if not at then return false,'missing' end
 local function tok(i,v,k) return t[i] and t[i].v==v and (not k or t[i].k==k) end
 -- A fallback is a parameter and has no prior matching precedence. Permit
 -- precisely one plain fallback: direct/must_direct/block/name on a line,
 -- then insist on the first effective rule. Complex variants fail closed.
 if tok(at,'fallback','bare') and tok(at+1,':','punct') and t[at+2] and t[at+2].k=='bare' and t[at+2].v:match('^[%w_.%-]+$') and t[at+3] and t[at+3].line>t[at+2].line then at=at+3 end
 if not tok(at,'pname','bare') or not tok(at+1,'(','punct') then return false,'first_rule' end
 local i,n=at+2,0
 local found=false
 while t[i] do
  local v=t[i];if (v.k~='bare' and v.k~='quoted') or not v.v:match('^[%w_.%-]+$') then return false,'condition' end
  if v.v=='smartdns' then found=true end
  n=n+1;if n>128 then return false,'condition' end
  i=i+1
  if tok(i,')','punct') then break end
  if not tok(i,',','punct') then return false,'condition' end
  i=i+1
 end
 if not found or not tok(i,')','punct') or not tok(i+1,'->','punct') or not tok(i+2,'must_direct','bare') then return false,'condition' end
 local next_=t[i+3]
 if not next_ or not (next_.k=='punct' and next_.v=='}' or next_.line>t[i+2].line and (next_.k=='bare' or next_.v=='!' and next_.k=='punct')) then return false,'condition' end
 return true
end
return M
