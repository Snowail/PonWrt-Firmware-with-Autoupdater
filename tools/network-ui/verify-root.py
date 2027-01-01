#!/usr/bin/env python3
"""Verify final offline rootfs V5 network module and original Professional routes."""
from pathlib import Path
import json,sys,stat
from stage import LOCK,RES,LOCAL_PATHS,need,sha,readfile,apply_native_receipt

def owners(root):
 db=readfile(root/'lib/apk/db/installed').read_text();by_file={};by_pkg={}
 for block in db.split('\n\n'):
  p=None;d='';meta={};paths=set()
  for line in block.splitlines():
   if len(line)<2 or line[1]!=':':continue
   k,v=line[0],line[2:]
   if k=='P':p=v
   elif k=='F':d=v.strip('/')
   elif k=='R':
    rel=(d+'/' if d else '')+v;by_file.setdefault(rel,set()).add(p);paths.add(rel)
   elif k in ('V','A','D','p'):meta[k]=v
  if p:by_pkg[p]=(meta,paths)
 return by_pkg,by_file

def verify(root,manifest,work):
 apply_native_receipt()
 att=json.loads(readfile(work/'attestation.json').read_text());name,version=LOCK['name'],LOCK['version'];need(att['package']==name and att['version']==version and att['native_packages']==LOCK['packages'],'bad attestation');entries={l.split()[0]:l.split()[-1] for l in readfile(manifest).read_text().splitlines() if l.strip()};pkgs,own=owners(root)
 need(entries.get(name)==version and name in pkgs,'network module missing');meta,owned=pkgs[name];need(meta['V']==version and meta['A']==LOCK['arch'] and not meta.get('p') and not any(x.startswith('!') for x in meta.get('D','').split()),'module metadata drift')
 for p,s in LOCK['packages'].items():need(entries.get(p)==s['version'] and p in pkgs,'native Professional package missing '+p)
 expected=set(LOCAL_PATHS);need(expected==set(att['files']) and expected<=owned,'module ownership set mismatch')
 for rel,v in att['files'].items():
  p=readfile(root/rel);need(own.get(rel)=={name} and sha(p)==v['sha256'] and oct(stat.S_IMODE(p.stat().st_mode))==v['mode'],'installed payload drift '+rel)
 # Native editor/action files must remain original-package-owned, not copied
 # into Basic UI. Intentional same-owner PON hardening/ZeroTier patch handled
 # and checked by aggregate assembly; this module does not change these bytes.
 for pkg,base,views in [('luci-mod-network','network',['interfaces','dhcp','dns','routes','wireless','switch','switch-vlan']),('luci-mod-status','status',['routesj','routes','nftables','iptables']),('luci-app-firewall','firewall',['zones','forwards','rules','snats','ipsets','custom']),('luci-app-pon','pon',['config','hardware','diagnostics','status'])]:
  for v in views:
   rel=RES+'view/'+base+'/'+v+'.js';need(own.get(rel)=={pkg} and readfile(root/rel),'native view missing or wrong owner '+rel)
 basic=json.loads(readfile(root/'usr/share/luci/menu.d/luci-app-ponwrt-basic-network.json').read_text());need(set(basic)=={'admin/ponwrt/basic/network/'+n for n in ('wan','lan','dns','firewall')},'unexpected Basic routes')
 for r,s in basic.items():need(s['action']['path']=='ponwrt/basic/network/'+r.split('/')[-1] and s['depends']['acl'],'Basic route ACL/action drift '+r)
 for acl,obj,rd,wr in [('luci-app-ponwrt-basic-wan','ponwrt.wanvlan',['registration_status','basic_status','dial_status','basic_preview','bridge_status','bridge_preview'],['registration_save','basic_apply','bridge_apply','confirm','rollback']),('luci-app-ponwrt-wanvlan','ponwrt.wanvlan',['status','preview'],['apply','confirm','rollback']),('luci-app-ponwrt-diagnostics','ponwrt.diagnostics',['tools'],['run','vlan_observe','vlan_probe'])]:
  t=json.loads(readfile(root/('usr/share/rpcd/acl.d/'+acl+'.json')).read_text())[acl];need(t['read']['ubus'][obj]==rd and t['write']['ubus'][obj]==wr,'guarded methods/permissions drift '+acl)
 probe=json.loads(readfile(root/'usr/share/rpcd/acl.d/luci-app-ponwrt-dns.json').read_text())['luci-app-ponwrt-dns'];need(probe['write']['ubus']=={'ponwrt.smartdns':['probe']},'SmartDNS probe ACL drift')
 print('PASS V5 Basic/shared module ownership, native Professional packages, exact guarded ACL and separate route paths')
if __name__=='__main__':verify(*map(Path,sys.argv[1:]))
