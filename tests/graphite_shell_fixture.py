"""Use actual Graphite shell markup with the native LuCI class loader.
Only dispatcher values and documented hardware RPCs are fixture data.
"""
import json,re,subprocess
from pathlib import Path
def template_shell(root,env,module,mode='ordinary',theme='dark'):
    raw=(Path(root)/'usr/share/ucode/luci/template/themes/ponwrt/header.ut').read_text()
    html=raw[raw.index('<!DOCTYPE html>'):raw.index('{% if (getuid()')]
    html=html.replace('{{ dispatcher.lang }}','zh-cn').replace('{{ media }}','/luci-static/ponwrt').replace('{{ resource }}','/luci-static/resources')
    html=re.sub(r'\{% if \(dispatched\?\.css\): %\}.*?\{% endif %\}','',html,flags=re.S)
    html=re.sub(r'\{% if \(css\): %\}.*?\{% endif %\}','',html,flags=re.S)
    html=re.sub(r'\{%.*?%\}','',html,flags=re.S);html=re.sub(r'\{\{.*?\}\}','PonWrt',html,flags=re.S)
    html=html.replace('{# PONWRT_UI_VERSION #}','fixture')
    html=re.sub(r'<script src="[^"]+"></script>','',html)
    html=html.replace('data-darkmode="true"','data-darkmode="'+('false' if theme=='light' else 'true')+'"')
    # The shell itself is not mocked. Native LuCI loader instantiates both
    # actual classes; fixture routes supply RPC data only.
    return html+'''<div id="tabmenu" style="display:none"></div><div id="view"></div></div></div></div>
<script src="/luci-static/resources/cbi.js"></script><script src="/luci-static/resources/luci.js"></script>
<script>localStorage.setItem('ponwrt.mode',%s);localStorage.setItem('ponwrt.theme',%s);var L=new LuCI(%s);
document.documentElement.dataset.darkmode=%s;document.addEventListener('luci-loaded',()=>{L.require('menu-ponwrt');L.require(%s);});</script></body></html>'''%(json.dumps(mode),json.dumps(theme),json.dumps(env),json.dumps('true' if theme=='dark' else 'false'),json.dumps(module))
def complete_menu(prior,staged):
    # Match real lexical dispatcher ordering. Prior root is the public test
    # artifact; inherited optional menu records not selected for the new test
    # are removed from this fixture (e.g. Argon).
    prior=Path(prior);staged=Path(staged)
    files={p.name:p for p in (prior/'usr/share/luci/menu.d').glob('*.json') if 'argon' not in p.name}
    files.update({p.name:p for p in (staged/'usr/share/luci/menu.d').glob('*.json')})
    tree={'satisfied':True,'children':{}}
    for _,f in sorted(files.items()):
        for path,spec in json.loads(f.read_text()).items():
            node=tree
            for s in path.split('/'):node=node.setdefault('children',{}).setdefault(s,{'satisfied':True,'children':{}})
            node.update(spec)
    # Only the fixture has unavailable WiFi/legacy paths; do not invent a
    # satisfied hardware capability in screenshots.
    def node(path):
        n=tree
        for k in path.split('/'):n=n.get('children',{}).get(k,{})
        return n
    for path in ('admin/network/wireless','admin/status/wireless','admin/status/channel_analysis','admin/network/switch','admin/network/switch-vlan','admin/status/iptables','admin/status/routes','admin/services/udpxy-native'):
        n=node(path)
        if n:n['satisfied']=False
    return tree

def translations(qemu,rootfs):
    root=Path(rootfs)
    expression='import {load_catalog,change_catalog,get_translations} from "luci.core"; load_catalog("zh-cn",directory); change_catalog("zh-cn"); print("window.TR={"); get_translations((key,val)=>print(sprintf("\\\"%08x\\\":%J,",key,val))); print("};");'
    data=subprocess.check_output([str(qemu),'-L',str(root),str(root/'usr/bin/ucode'),'-L',str(root/'usr/lib/ucode'),'-D','directory='+str(root/'usr/lib/lua/luci/i18n'),'-e',expression])
    assert len(data)>30000
    return data
