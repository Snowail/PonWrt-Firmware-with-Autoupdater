#!/usr/bin/env python3
"""Minimal pure menu routing changes. Native views, ACLs, UCI and scripts unchanged."""
import copy, hashlib, json, os
from pathlib import Path
HERE=Path(__file__).resolve().parent
MENU='usr/share/luci/menu.d/'
LOCK=HERE/'inputs.json'
PON='admin/network/pon'; OPTICAL='admin/pon'; IPTV='admin/network/iptv'
OLD_UDP='admin/services/udpxy'; UDP_VIEW='/www/luci-static/resources/view/iptv/config.js'

def load():
    data=json.loads(LOCK.read_text())
    receipt=os.environ.get('PONWRT_NATIVE_COMPONENT_RECEIPT')
    if receipt:
        selected=json.loads(Path(receipt).read_text())['packages']['luci-app-pon']
        assert selected['version']=='0.1.0-r4'
        data['packages']['luci-app-pon']['version']=selected['version']
    return data
def encode(v):return (json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def alias(target,dep):return {'action':{'type':'alias','path':target},'depends':copy.deepcopy(dep),'firstchild_ineligible':True}
def derive(pon,udp):
    expected={PON,PON+'/status',PON+'/config',PON+'/hardware',PON+'/diagnostics'}
    check(set(pon)==expected,'unreviewed PON routing')
    parent=copy.deepcopy(pon[PON]); gate=parent['depends']
    check(parent['action']=={'type':'firstchild'} and gate=={'acl':['luci-app-pon'],'uci':{'pon':True}},'unexpected PON parent')
    # Structural optical category also contains an independent read-only setup
    # guide, whose ACL must not depend on PON configuration permissions.
    # Every native child retains the original ACL/UCI gate below; the old
    # PON root still opens its original status page, not the setup guide.
    parent.update(title='光猫',order=15,depends={'fs':[{'/etc/config/pon':'file'},
        {'/www/luci-static/resources/view/system/ponwrt-setup.js':'file','/usr/libexec/rpcd/ponwrt.setup':'executable'}]})
    p={OPTICAL:parent,PON:alias(OPTICAL+'/status',gate)}
    for tab,label in [('status','光猫状态'),('config','PON 配置'),('hardware','硬件身份'),('diagnostics','光猫诊断')]:
        orig=copy.deepcopy(pon[PON+'/'+tab]);check(orig['action']=={'type':'view','path':'pon/'+tab},'unexpected PON view '+tab)
        dep=copy.deepcopy(gate);dep.update(orig.get('depends',{}));orig.update(title=label,depends=dep)
        p[OPTICAL+'/'+tab]=orig;p[PON+'/'+tab]=alias(OPTICAL+'/'+tab,dep)
    check(set(udp)=={OLD_UDP},'unreviewed udpxy routes');old=copy.deepcopy(udp[OLD_UDP]);dep=old['depends']
    check(old['action']=={'type':'view','path':'udpxy'} and dep=={'acl':['luci-app-udpxy'],'fs':{'/etc/config/udpxy':'file'}},'unexpected udpxy menu')
    # Its former direct URL still dispatches the native view. A separate visible
    # fallback exists only when the unified IPTV UI is missing. The advanced tab
    # has its own original ACL, not the manager ACL, and isn't jointly saved.
    old.pop('title',None);old['firstchild_ineligible']=True
    advanced=copy.deepcopy(udp[OLD_UDP]);advanced.update(title='高级 HTTP 转播（udpxy）',order=20)
    advanced['depends']['fs'][UDP_VIEW]='file'
    fallback=alias(OLD_UDP,dep);fallback.pop('firstchild_ineligible');fallback['title']='udpxy 高级转播';fallback['depends']['fs'][UDP_VIEW]='absent'
    return {MENU+'luci-app-pon.json':p,MENU+'luci-app-udpxy.json':{OLD_UDP:old,IPTV+'/advanced':advanced,'admin/services/udpxy-native':fallback}}

def verify(root,manifest):
    lock=load();rows=dict(l.split(' - ',1) for l in manifest.read_text().splitlines())
    for pkg,spec in lock['packages'].items():check(rows.get(pkg)==spec['version'],'incorrect menu owner '+pkg)
    keys=set();seen={}
    for rel,h in lock['menu_sha256'].items():
        p=root/rel;check(p.is_file() and not p.is_symlink() and sha(p)==h and (p.stat().st_mode&0o777)==0o644,'incorrect installed menu '+rel)
        keys.update(json.loads(p.read_text()))
    for p in (root/MENU).glob('*.json'):
        for k in json.loads(p.read_text()):
            if k in keys:check(k not in seen,'duplicate layout route '+k);seen[k]=p.name
    check(set(seen)==keys,'missing layout route')
    print('PASS optical, IPTV and USB navigation exact hash, package owner, no route duplicates')
