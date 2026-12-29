#!/usr/bin/env python3
"""Compare native model map against all actual exported kernel DTBs (no device access)."""
from pathlib import Path
import argparse,json,re,subprocess
p=argparse.ArgumentParser()
p.add_argument('--matrix',type=Path,required=True)
p.add_argument('--rootfs',type=Path,required=True)
a=p.parse_args()
root=Path(__file__).resolve().parents[1]
lua=a.rootfs/'usr/bin/lua5.1'
script='package.path='+json.dumps(str(root/'overlay/usr/lib/lua/?.lua')+';')+'..package.path; for _,p in pairs(require("luci.ponwrt_cal_models").models) do local x=p.identity;print(table.concat({p.profile,p.soc,p.board,p.model,p.variant or "-",p.storage,p.size,p.parent,p.compat:gsub("%z",","),x.sn[1],x.sn[2],x.mac[1],x.mac[2],x.cal[1],x.cal[2]},"|")) end'
rows={}
for line in subprocess.check_output(['qemu-aarch64-static','-L',str(a.rootfs),str(lua),'-e',script],text=True).splitlines():
 r=line.split('|');assert len(r)==15,r;rows[r[0]]=r
assert len(rows)==19
count=0
def run(*args):return subprocess.check_output([str(x) for x in args],text=True).strip()
for soc in ['an7581','an7583']:
 base=a.matrix/f'local-v09-base-all-{soc}'
 proof=json.loads((base/'local-v6-base-proof.json').read_text());kdir,=(base/'ib-check').glob(f'build_dir/target-*/linux-airoha_{soc}')
 for profile,r in proof['native_profiles'].items():
  n,chip,board,model,variant,storage,size,parent,compat,*fields=rows[profile]
  dt=kdir/r['dtb_filename'];size=int(size);parent=int(parent)
  assert chip==soc and model==r['dtb_model']==run('fdtget',dt,'/','model')
  assert board==r['dtb_compatible'][0] and compat.rstrip(',').split(',')==list(','.join(r['dtb_compatible']).split(',')) # comma vendor separator retained
  got=subprocess.run(['fdtget',str(dt),'/','variant'],capture_output=True,text=True)
  assert (got.stdout.strip() if not got.returncode else '-')==variant
  dts=run('dtc','-q','-I','dtb','-O','dts',dt)
  for pair,tag in zip(zip(map(int,fields[0::2]),map(int,fields[1::2])),['pon-serial','mac','calibration']):
   found=[]
   for m in re.finditer(r'(?m)^\s*([a-zA-Z0-9_-]+)@[0-9a-f]+\s*\{([^{}]*?)\}',dts,re.S):
    label,body=m.groups()
    if tag not in label:continue
    if q:=re.search(r'reg\s*=\s*<([0-9a-fx]+)\s+([0-9a-fx]+)>',body):
     found.append(tuple(int(x,16) for x in q.groups()))
   assert pair in found,(profile,tag,pair,found)
  if storage=='mtd':
   assert profile=='nokia_xg-040g-mf' and size==262144
   for lab,offset in [('bosa',0x51c0000),('ri',0x5200000)]:
    x=re.search(r'partition@([0-9a-f]+)\s*\{\s*label = "'+lab+r'";\s*reg = <([0-9a-fx]+)\s+([0-9a-fx]+)>;',dts)
    assert x and int(x[2],16)==offset and int(x[3],16)==size
  else:
   x=re.search(r'partition@20000\s*\{\s*label = "ubi";\s*reg = <([0-9a-fx]+)\s+([0-9a-fx]+)>;',dts);assert x and int(x[1],16)==0x20000 and int(x[2],16)==parent
   if profile.startswith(('nokia_','fiberhome_hg5380a','fiberhome_hg5580a')):
    assert 'volname = "bosa";' in dts and 'volname = "ri";' in dts
   else:assert 'volname = "factory";' in dts
  count+=1
assert count==19
print('PASS 19 profile map against exact native DTBs: board/SoC/model/variant, partition labels and offsets, optical calibration and physical identity NVMEM cells')
