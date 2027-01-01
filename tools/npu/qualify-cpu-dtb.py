#!/usr/bin/env python3
"""Read-only compiled-DTB CPU profile audit; no live hardware discovery."""
import argparse,hashlib,json,pathlib,re,subprocess
def audit(p):
 t=subprocess.check_output(['dtc','-I','dtb','-O','dts',str(p)],stderr=subprocess.DEVNULL,text=True)
 stack=[]; nodes={}
 for l in t.splitlines():
  l=l.strip()
  if l.endswith('{'):stack.append(l[:-1].strip());nodes['/'.join(stack)]=[]
  elif l.startswith('};'):stack.pop()
  elif stack:nodes['/'.join(stack)].append(l)
 def prop(a,key):return next((x.split(' = ',1)[1].rstrip(';').strip('"') for x in a if x.startswith(key+' = ')),None)
 def vals(v):return [int(x,16) for x in re.findall(r'0x[0-9a-f]+',v or '')]
 byph={prop(a,'phandle'):(path,a) for path,a in nodes.items() if prop(a,'phandle')}
 cpus=[a for path,a in nodes.items() if re.fullmatch('//cpus/cpu@[0-9a-f]+',path) and prop(a,'status')!='disabled']
 assert cpus
 opp=[]; regulators=[]; microvolts=[]; turbo=False
 for cpu in cpus:
  node=byph.get(prop(cpu,'operating-points-v2'),('',[]))
  rates=[]
  for path,a in nodes.items():
   if node[0] and path.startswith(node[0]+'/') and prop(a,'status')!='disabled':
    v=vals(prop(a,'opp-hz')); assert len(v)==2
    rates.append((v[0]<<32)|v[1])
    if prop(a,'opp-microvolt'):microvolts.append(vals(prop(a,'opp-microvolt')))
    turbo |= 'turbo-mode;' in a
  opp.append(sorted(rates)); regulators.append(prop(cpu,'cpu-supply'))
 assert all(x==opp[0] for x in opp),p
 thermal={}
 for path,a in nodes.items():
  if '/thermal-zones/cpu-thermal/trips/' in path and prop(a,'temperature'):
   thermal[prop(a,'type')]=vals(prop(a,'temperature'))[0]
 return {'dtb':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
 'compatible':prop(nodes['/'],'compatible').split('\\0'),'variant':prop(nodes['/'],'variant') or 'standard',
 'cpus':len(cpus),'opp_khz':[x//1000 for x in opp[0]],'voltage_defined':any(regulators) or bool(microvolts),
 'turbo':turbo,'thermal_millic':thermal,'rated_control_source':'dt-opp-runtime-readback' if opp[0] else 'unavailable',
 'overclock_qualified':False}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('bases',nargs='+',type=pathlib.Path);a=ap.parse_args()
 out={}
 for b in a.bases:
  proof=json.load(open(b/'local-v6-base-proof.json'));soc=proof['soc']
  k=next(b.glob(f'ib-check/build_dir/target-*/linux-airoha_{soc}'))
  cfg=(b/'linux.config').read_text()
  for n,v in proof['native_profiles'].items():
   row=audit(k/v['dtb_filename']);assert row['sha256']==v['dtb_sha256']
   row.update(soc=soc,cpu_freq_dt='CONFIG_CPUFREQ_DT=y\n' in cfg,
   active_cpufreq_thermal='CONFIG_CPU_FREQ_THERMAL=y\n' in cfg)
   out[n]=row
 print(json.dumps(out,indent=2,sort_keys=True))
if __name__=='__main__':main()
