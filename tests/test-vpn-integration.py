#!/usr/bin/env python3
"""Pinned native WireGuard package/ACL/menu integration; no image generation."""
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

repo=Path(__file__).resolve().parent.parent
ib=Path(sys.argv[1]).resolve()
apk=ib/'staging_dir/host/bin/apk'
spec=importlib.util.spec_from_file_location('services_stage',repo/'tools/basic-services/stage.py')
stage=importlib.util.module_from_spec(spec);spec.loader.exec_module(stage)
retained={};owners={}
name,archive=stage.wireguard_provider(apk,ib/'packages',retained,owners)
assert name=='luci-proto-wireguard'
assert name in stage.DEPS and 'luci-lib-uqr' in stage.DEPS and 'wireguard-tools' in stage.DEPS
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    native=root/'native';native.mkdir()
    subprocess.run([str(apk),'--allow-untrusted','extract','--no-chown','--destination',str(native),str(archive)],check=True,stdout=subprocess.DEVNULL)
    path='usr/share/luci/menu.d/luci-proto-wireguard.json'
    prior=json.loads((native/path).read_text())
    files=root/'staged'
    result=stage.wireguard_menu(apk,archive,name,files,owners,set(stage.BASIC_FILES+stage.LOCAL_FILES))
    updated=json.loads((files/path).read_text())
    assert result[path]['owner']==name and result[path]['sha256']==stage.sha(files/path)
    prior['admin/status/wireguard']['action']['path']='ponwrt/wireguard-status'
    assert prior==updated
    acl=json.loads((native/'usr/share/rpcd/acl.d/luci-wireguard.json').read_text())['luci-proto-wireguard']
    assert acl['read']['ubus']['luci.wireguard']==['getWgInstances']
    assert {'generateKeyPair','generatePsk','getPublicAndPrivateKeyFromPrivate'}==set(acl['write']['ubus']['luci.wireguard'])
    basic=json.loads((repo/'overlay/usr/share/luci/menu.d/ponwrt-basic-services.json').read_text())
    vpn='admin/ponwrt/basic/services/remote-access/vpn'
    assert basic[vpn]['title']=='VPN'
    assert basic[vpn]['depends']=={'acl':['luci-proto-wireguard','luci-mod-network-config'],'uci':{'network':True,'firewall':True},'fs':{'/usr/bin/wg':'executable'}}
    assert basic[vpn]['order']>basic['admin/ponwrt/basic/services/remote-access/zerotier']['order']
    f=files/'routes.json'; f.write_text(json.dumps(basic|updated))
    subprocess.run(['node','-e',r"""
const assert=require('node:assert/strict'),fs=require('node:fs');
const r=new Function('baseclass',fs.readFileSync(process.argv[1],'utf8'))({extend:x=>x});
const menu=JSON.parse(fs.readFileSync(process.argv[2]));const tree={satisfied:true,children:{}};
for(const [path,entry] of Object.entries(menu)){
 let p=tree;for(const k of path.split('/'))p=(p.children[k]??={satisfied:true,children:{}});
 Object.assign(p,entry);
}
let b='admin/ponwrt/basic/services/remote-access/vpn',p='admin/status/wireguard';
assert.equal(r.target(tree,'ordinary',p),b);assert.equal(r.target(tree,'pro',b),p);
assert(r.isBasic(b));assert(!r.isBasic(p));assert(r.visible(tree,b)&&r.visible(tree,p));
r.lookup(tree,b).satisfied=false;
assert(!r.visible(tree,b));assert.notEqual(r.target(tree,'ordinary',p),b);
""",str(repo/'overlay/www/luci-static/resources/ponwrt/routes.js'),str(f)],check=True)
print('PASS signed WireGuard provider, native ownership/ACL, Basic VPN route, and mode navigation')
