#!/usr/bin/env python3
"""V5 first-party Basic/shared network UI only. Restore native Professional
packages and ownership; no copied native form schemas, conflicts or provides.
Usage: stage.py IB FILES LOCAL_FEED WORKDIR
"""
from pathlib import Path
import hashlib,json,os,shutil,stat,subprocess,sys
REPO=Path(__file__).resolve().parents[2]
LOCK=json.loads((REPO/'tools/network-ui/inputs.json').read_text())
RES='www/luci-static/resources/'
LOCAL_PATHS=[RES+'ponwrt/network-page.js',RES+'ponwrt/network.css',RES+'ponwrt/wan-vlan.js',RES+'ponwrt/basic/wan.js',RES+'ponwrt/basic/registration.js',RES+'ponwrt/basic/config.js',RES+'ponwrt/basic/access.js',RES+'ponwrt/basic/bridge.js',RES+'ponwrt/basic/dns-model.js',RES+'ponwrt/basic/firewall-model.js',RES+'ponwrt/basic/lan-model.js',RES+'ponwrt/basic/terminals-model.js',RES+'ponwrt/basic/topology-model.js',RES+'ponwrt/topology-editor.js',RES+'ponwrt/topology.css','usr/libexec/rpcd/ponwrt.topology','usr/lib/lua/luci/ponwrt_topology.lua','usr/lib/lua/luci/ponwrt_neighbor_probe.lua','usr/lib/lua/luci/ponwrt_device_accounting.lua','lib/upgrade/keep.d/ponwrt-topology','usr/libexec/rpcd/ponwrt.guest','usr/share/ponwrt/guest-guard.nft',RES+'view/ponwrt/terminals.js','etc/config/ponwrt_terminals','usr/libexec/rpcd/ponwrt.terminals','usr/share/luci/menu.d/luci-app-ponwrt-terminals.json','usr/share/rpcd/acl.d/luci-app-ponwrt-terminals.json',
 *[RES+'view/ponwrt/basic/network/'+n+'.js' for n in ('wan','lan','dns','firewall','multiwan')],RES+'view/ponwrt/optical-status.js',RES+'view/ponwrt/connection-diagnostics.js',RES+'view/system/ponwrt-setup.js',RES+'ponwrt/setup-notice.js',
 *['usr/share/luci/menu.d/'+n+'.json' for n in ('luci-app-ponwrt-basic-network','luci-app-ponwrt-diagnostics','luci-app-ponwrt-setup','luci-app-ponwrt-multiwan-menu')],
 *['usr/share/rpcd/acl.d/'+n+'.json' for n in ('luci-app-ponwrt-basic-wan','luci-app-ponwrt-wanvlan','luci-app-ponwrt-diagnostics','luci-app-ponwrt-setup','luci-app-ponwrt-dns')],
 *['usr/libexec/rpcd/ponwrt.'+n for n in ('diagnostics','wanvlan','setup','smartdns')],'usr/libexec/ponwrt-diagnostics.lua','usr/libexec/ponwrt-wanvlan.lua',
 *['usr/lib/lua/luci/'+n+'.lua' for n in ('ponwrt_diag','ponwrt_vlan_observe','ponwrt_wanplan','ponwrt_basic_wan','ponwrt_registration','ponwrt_basic_bridge','ponwrt_wan_digest')],
 'etc/uci-defaults/96-ponwrt-smartdns','etc/ponwrt-smartdns-empty.resolv','etc/ponwrt-smartdns-failclosed.conf','etc/init.d/ponwrt-dns','etc/hotplug.d/iface/90-ponwrt-dns','usr/libexec/ponwrt-dns-sync','usr/libexec/ponwrt-dns-adopt','usr/lib/lua/luci/ponwrt_dns.lua','etc/uci-defaults/91-ponwrt-lldp','etc/uci-defaults/94-ponwrt-first-setup','lib/upgrade/keep.d/ponwrt-first-setup',
 RES+'view/ponwrt/switch-ports.js',RES+'ponwrt/switch-ports.css',RES+'ponwrt/switch-status.js','usr/lib/lua/luci/ponwrt_switch.lua','usr/lib/lua/luci/ponwrt_board_ports.lua','usr/libexec/ponwrt-board-port-profile','usr/share/ponwrt/board-ports.json',
 'usr/share/luci/menu.d/luci-app-ponwrt-switch-ports.json','usr/share/rpcd/acl.d/luci-app-ponwrt-switch-ports.json',
 RES+'ponwrt/port-mirror.js','usr/lib/lua/luci/ponwrt_mirror.lua','usr/libexec/rpcd/ponwrt.mirror',
 'usr/lib/lua/luci/ponwrt_multiwan.lua','usr/lib/lua/luci/ponwrt_mwan_ethernet_ppe.lua','usr/lib/lua/luci/ponwrt_mwan_ethernet_runtime.lua','usr/lib/lua/luci/ponwrt_mwan_managed.lua','usr/lib/lua/luci/ponwrt_mwan_managed_store.lua','etc/init.d/ponwrt-multiwan-preflight','usr/libexec/ponwrt-multiwan-engine','usr/libexec/ponwrt-multiwan-loop','etc/hotplug.d/iface/96-ponwrt-mwan-ppe','usr/libexec/rpcd/ponwrt.multiwan','etc/config/ponwrt_multiwan','lib/upgrade/keep.d/ponwrt-multiwan',*['usr/share/ponwrt/multiwan/'+n for n in ('mobile.cidr','unicom.cidr','telecom.cidr','LICENSE','SOURCE')],'etc/init.d/ponwrt-multiwan','etc/uci-defaults/97-ponwrt-multiwan','usr/share/rpcd/acl.d/luci-app-ponwrt-multiwan.json','usr/share/luci/menu.d/luci-app-ponwrt-mirror.json','usr/share/rpcd/acl.d/luci-app-ponwrt-mirror.json']
def need(v,m):
 if not v:raise ValueError(m)
def readfile(p):
 need(p.is_file() and not p.is_symlink(),'missing/unsafe payload '+str(p));return p
def sha(p):return hashlib.sha256(readfile(p).read_bytes()).hexdigest()
def copy_file(src,out,rel):
 p=readfile(src/rel);q=out/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,q);q.chmod(0o755 if stat.S_IMODE(p.stat().st_mode)&0o111 else 0o644);return q

def apply_native_receipt():
 receipt=os.environ.get('PONWRT_NATIVE_COMPONENT_RECEIPT')
 if receipt:
  revised=json.loads(Path(receipt).read_text())['packages']
  for name,version in [('luci-app-pon','0.1.0-r4'),('luci-i18n-pon-zh-cn','26.272.21110~cce9d75-r1')]:
   record=revised[name];need(record['version']==version,'native component version drift '+name)
   LOCK['packages'][name].update(version=version,sha256=record['sha256'])
 return revised if receipt else None

def stage(ib,files,feed,work):
 host=(ib/'staging_dir/host').resolve();apk=readfile(host/'bin/apk');fakeroot=readfile(host/'bin/fakeroot');work.mkdir(parents=True,exist_ok=False);payload=work/'payload';payload.mkdir();feed.mkdir(parents=True,exist_ok=True)
 # Keep original packages at exact verified ABI versions; do not copy their
 # manifests, source views, translations, helpers or ACLs into this APK.
 revised=apply_native_receipt();receipt=bool(revised)
 for name,spec in LOCK['packages'].items():
  if receipt and name in ('luci-app-pon','luci-i18n-pon-zh-cn'):
   p=readfile(Path(revised[name]['archive']))
   need(p.parent.resolve() in (feed.resolve(),(ib/'packages').resolve()),'unapproved native component archive path '+name)
  else:p=readfile(ib/'packages'/(name+'-'+spec['version']+'.apk'))
  need(sha(p)==spec['sha256'],'native package differs '+name)
  info=json.loads(subprocess.check_output([apk,'adbdump','--format','json',p]))['info'];need((info['name'],info['version'],info['arch'])==(name,spec['version'],spec['arch']),'native package metadata drift '+name)
 for rel in LOCAL_PATHS:
  p=copy_file(files,payload,rel)
  if rel.endswith('.js'):subprocess.run(['node','--check',p],check=True)
 # Fail if an obsolete V3 wrapper was staged by a stale overlay.
 for rel in [RES+'ponwrt/task-form.js',*[RES+'view/ponwrt/'+n+'.js' for n in ('broadband','optical-config','optical-hardware','optical-diagnostics','network-interfaces','network-lan','network-dns','firewall-zones')],'usr/share/luci/menu.d/zz-ponwrt-network.json','usr/share/luci/menu.d/luci-app-ponwrt-broadband.json']:
  need(not (files/rel).exists(),'obsolete V3 frontend still staged '+rel)
 name,version=LOCK['name'],LOCK['version'];out=feed/(name+'-'+version+'.apk');deps=LOCK['depends']
 subprocess.run([fakeroot,'--',apk,'mkpkg','-I','name:'+name,'-I','version:'+version,'-I','arch:'+LOCK['arch'],'-I','depends:'+' '.join(deps),'-I','description:PonWrt V5 Basic network and shared optical/diagnostics/wizard UI','-I','license:MIT','-I','origin:'+name,'-I','url:https://github.com/Snowail/PonWrt-Graphite','-F',payload,'-o',out],check=True,env={**os.environ,'STAGING_DIR_HOST':str(host)})
 archive=json.loads(subprocess.check_output([apk,'adbdump','--format','json',out]));info=archive['info'];need((info['name'],info['version'],info['arch'])==(name,version,LOCK['arch']) and set(info['depends'])==set(deps) and not info.get('provides') and not any(d.startswith('!') for d in info['depends']),'bad package metadata')
 expected={p.relative_to(payload).as_posix():{'sha256':sha(p),'mode':oct(stat.S_IMODE(p.stat().st_mode))} for p in sorted(payload.rglob('*')) if p.is_file()};owned=set()
 def acl(node,where):
  a=node.get('acl',{});mode=a.get('mode');need(a.get('user')=='root' and a.get('group')=='root' and isinstance(mode,int) and not mode&0o022,'unsafe ownership '+where)
 for directory in archive['paths']:
  dirname=directory.get('name','');acl(directory,dirname or '/')
  for f in directory.get('files',[]):
   rel=(dirname+'/' if dirname else '')+f['name'];need(rel not in owned,'duplicate '+rel);owned.add(rel);acl(f,rel)
 need(owned==set(expected)==set(LOCAL_PATHS),'payload ownership mismatch')
 for rel in sorted(owned):copy_file(payload,files,rel)
 (work/'owned.txt').write_text('\n'.join(sorted(owned))+'\n');(work/'pin.txt').write_text(name+'='+version+'\n');(work/'removed.txt').write_text('');(work/'retained.txt').write_text('\n'.join(k+'='+v['version'] for k,v in sorted(LOCK['packages'].items()))+'\n');(work/'native-overrides.json').write_text('{}\n');(work/'attestation.json').write_text(json.dumps({'package':name,'version':version,'arch':LOCK['arch'],'unsigned_sha256':sha(out),'native_packages':LOCK['packages'],'files':expected},indent=2)+'\n')
 print('PASS V5 Basic/shared network APK; all native Professional owners retained, no duplicate paths or fake provides')
if __name__=='__main__':stage(*map(Path,sys.argv[1:]))
