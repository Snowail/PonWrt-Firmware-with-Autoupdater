#!/usr/bin/env python3
"""Derive four independent native LuCI tab routes, preserve untitled aliases.
No new ACLs, JS, screens, RPCs or configuration writes.
"""
import hashlib,json,copy
from pathlib import Path
HERE=Path(__file__).resolve().parent
LOCK=HERE/'inputs.json'
PARENT='admin/services/remote-access'
MENU='usr/share/luci/menu.d/'
ACL='usr/share/rpcd/acl.d/'
VIEW='www/luci-static/resources/view/'
APPS={
    'ddns':('admin/services/ddns','DDNS 动态域名',10,'/usr/bin/ddns','ddns/overview'),
    'natmap':('admin/services/natmap','NATMap',20,'/usr/bin/natmap','natmap'),
    'xfrpc':('admin/services/xfrpc','xfrpc',30,'/usr/bin/xfrpc','xfrpc'),
    'zerotier':('admin/vpn/zerotier','ZeroTier',40,'/usr/bin/zerotier-one','zerotier/config'),
}
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def menu_path(name):return MENU+'luci-app-'+name+'.json'
def acl_path(name):return ACL+'luci-app-'+name+'.json'
def generate(original):
    """Map per-package original menus into per-package new menus. Keeping
    ownership prevents a removed package's menu from claiming another app."""
    out={};alternatives=[]
    for app,(old,title,order,binary,view) in APPS.items():
        original_menu=original[app];old_parent=original_menu[old]
        expected={old} if app!='zerotier' else {old,old+'/config',old+'/interface'}
        check(set(original_menu)==expected,'unreviewed upstream menu routes '+app)
        dep=copy.deepcopy(old_parent['depends'])
        check(dep['acl']==['luci-app-'+app],'unexpected ACL '+app)
        dep['fs']={binary:'executable','/'+VIEW+view+'.js':'file','/'+acl_path(app):'file'}
        if app=='zerotier':
            check(dep.get('uci')=={'zerotier':True},'ZeroTier UCI condition changed')
            dep['fs']['/etc/config/zerotier']='file'
        alternatives.append(dep['fs'])
        new=PARENT+'/'+app
        def alias(target,depends):
            # Untitled aliases are callable but excluded by LuCI getChildren.
            # The dispatcher re-resolves the target ACL; preserve the old gate too.
            return {'action':{'type':'alias','path':target},'depends':copy.deepcopy(depends),'firstchild_ineligible':True}
        v=copy.deepcopy(old_parent);v.update(title=title,order=order,depends=dep)
        data={new:v,old:alias(new,dep)}
        if app=='zerotier':
            check(v['action']=={'type':'firstchild'},'ZeroTier parent changed')
            for tab,label in [('config','配置'),('interface','接口信息')]:
                node=copy.deepcopy(original_menu[old+'/'+tab])
                check(node['action']=={'type':'view','path':'zerotier/'+tab},'ZeroTier native view changed')
                td=copy.deepcopy(dep)
                td['fs']['/'+VIEW+'zerotier/'+tab+'.js']='file'
                node.update(title=label,depends=td)
                data[new+'/'+tab]=node
                data[old+'/'+tab]=alias(new+'/'+tab,td)
        else:
            check(v['action']=={'type':'view','path':view},'native view changed '+app)
        out[menu_path(app)]=data
    # Filesystem OR avoids an orphan category when all four packages are absent.
    # No union ACL on the parent: firstchild enforces each child's own ACL.
    out[MENU+'ponwrt-remote-access.json']={PARENT:{
        'title':'远程访问','order':59,'action':{'type':'firstchild'},
        'depends':{'fs':alternatives}}}
    return out
def encode(value):return (json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
def write(files,original):
    out=generate(original);lock=json.loads(LOCK.read_text())
    for rel,data in out.items():
        encoded=encode(data);check(hashlib.sha256(encoded).hexdigest()==lock['menu_sha256'][rel],'generated remote menu hash mismatch '+rel)
        p=files/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(encoded);p.chmod(0o644)
    return out
