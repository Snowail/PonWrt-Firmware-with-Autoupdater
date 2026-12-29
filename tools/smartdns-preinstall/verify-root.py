#!/usr/bin/env python3
"""Offline rootfs verification for optional SmartDNS (no execution)."""
from pathlib import Path
import sys,json,hashlib,re
LOCK=json.loads(Path(__file__).with_name('inputs.json').read_text())
def need(x,m):
 if not x:raise RuntimeError(m)
def verify(root,manifest):
 entries={l.split()[0]:l.split()[-1] for l in manifest.read_text().splitlines() if l.strip()}
 for p in LOCK['packages']:need(entries.get(p['name'])==p['version'],'SmartDNS package version mismatch '+p['name'])
 for rel,h in LOCK['native_payload'].items():
  p=root/rel;need(p.is_file() and not p.is_symlink(),'missing '+rel)
  if rel=='etc/config/smartdns':
   h=LOCK['neutral_config_sha256'];need(p.stat().st_mode&0o777==0o600,'unsafe SmartDNS config mode')
  need(hashlib.sha256(p.read_bytes()).hexdigest()==h,'native SmartDNS file drift '+rel)
 default=(root/'etc/config/smartdns').read_text()
 for k,v in {'enabled':'0','port':'6053','auto_set_dnsmasq':'0','old_auto_set_dnsmasq':'0','bind_device':'1','bind_device_name':'br-lan','ipv6_server':'1','tls_server':'0','doh_server':'0'}.items():need(re.search(r"(?m)^\s*option\s+"+k+r"\s+['\"]?"+re.escape(v)+r"['\"]?\s*$",default),'unsafe default '+k)
 need((root/'etc/rc.d/S19smartdns').is_symlink(),'native SmartDNS enabled boot trigger missing; config guard must stay disabled')
 db=(root/'lib/apk/db/installed').read_text()
 for p in LOCK['packages']:need(re.search(r'(?m)^P:'+re.escape(p['name'])+r'$',db),'native owner missing '+p['name'])
 print('PASS exact SmartDNS native payload, neutral bound alternate port, no automatic DNS takeover, all package owners')
if __name__=='__main__':verify(*map(Path,sys.argv[1:]))
