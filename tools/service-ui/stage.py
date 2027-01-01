#!/usr/bin/env python3
"""Repackage verified service UI payloads into actual first-party noarch APK.
Run AFTER upstream DAE/light/remote-access/local-services/menu derivation,
and BEFORE the final ephemeral assembly signing/indexing. Never execute
target package scripts. No new kernel ABI, daemon replacement, or Provides.
"""
import hashlib,json,os,re,shutil,stat,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/'inputs.json').read_text())
NAME,VERSION=LOCK['name'],LOCK['version']
MENU='usr/share/luci/menu.d/'
RES='www/luci-static/resources/'
APP=RES+'view/'
VIEW_IDS={
    'dae/main.js':'dae','ddns/overview.js':'ddns','natmap.js':'natmap','xfrpc.js':'xfrpc',
    'zerotier/config.js':'zerotier','zerotier/interface.js':'ztinfo','upnp/upnp.js':'upnp',
    'p910nd.js':'p910nd','udpxy.js':'udpxy','iptv/config.js':'iptv',
    'iptv/channels.js':'channels','system/ponwrt-usb.js':'usb','ponwrt/wol.js':'wol',
    'network/gameblock.js':'gameblock',
}
LOCAL_FILES=[
    'usr/lib/lua/luci/ponwrt_gameblock.lua','usr/libexec/ponwrt-gameblock.lua',
    'usr/libexec/rpcd/ponwrt.gameblock','usr/libexec/rpcd/ponwrt.local','usr/libexec/ponwrt-iphone-tether','etc/init.d/ponwrt-iphone',
    MENU+'luci-app-ponwrt-gameblock.json',MENU+'luci-app-ponwrt-local.json',MENU+'ponwrt-remote-access.json',
    'usr/share/rpcd/acl.d/luci-app-ponwrt-gameblock.json','usr/share/rpcd/acl.d/luci-app-ponwrt-local.json',
    APP+'network/gameblock.js',APP+'ponwrt/wol.js',APP+'system/ponwrt-usb.js',
]
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(*args,**kwargs):subprocess.run([str(v) for v in args],check=True,**kwargs)
def dump(apk,p):
    return json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(p)]))
def regular(p):
    return p.is_file() and not p.is_symlink()
def files_at(root):
    check(all(not p.is_symlink() for p in root.rglob('*')),'unsupported symlink in '+str(root))
    return {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()}
def put(dest,rel,src,mode=None):
    check(regular(src),f'missing/nonregular source {src}')
    p=dest/rel;p.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,p);p.chmod(mode if mode is not None else stat.S_IMODE(src.stat().st_mode))
    return p
def replace(s,a,b):
    check(s.count(a)==1,'expected one audited source anchor: '+a)
    return s.replace(a,b)
def patch_view(p,id):
    s=p.read_text()
    req="'require ponwrt.services as servicePage';"
    s=replace(s,"'use strict';","'use strict';\n"+req+'\n')
    if id=='iptv':
        # Refresh replaces the complete page, not a detached nested editor.
        s=replace(s,'function renderView(st) {','function renderView(st) {\n\tvar pageRoot;')
        s=replace(s,'if (root.parentNode) root.parentNode.replaceChild(renderView(s), root);',
                     'if (pageRoot && pageRoot.parentNode) pageRoot.parentNode.replaceChild(renderView(s), pageRoot);')
        s=replace(s,'\treturn root;','\treturn pageRoot=servicePage.layout("iptv",root,st);')
        # Four visible task cards operate the original select / request
        # logic. The original value, preview-confirm-rollback remain intact.
        anchor="\tvar mode = control.mode = select('mode', choices, state.mode || 'off');"
        s=replace(s,anchor,anchor+"""
        mode.hidden=true;
        var modeHints={
            off:['关闭','通过现有宽带观看单播'],
            bridge:['机顶盒专口','专用 VLAN 桥接'],
            direct:['原生组播','局域网直接接收 IPTV'],
            http:['HTTP 转播','手机、电视独立客户端']
        };
        var modeCards=E('div',{'class':'pg-iptv-choices'});
        choices.forEach(function(choice) {
            var hints=modeHints[choice.value], b=E('button',{'type':'button','class':'btn pg-iptv-choice',
              'data-mode':choice.value,'aria-pressed':String(mode.value===choice.value),
              'disabled':!L.hasViewPermission()||null},[E('strong',{},hints[0]),E('small',{},hints[1])]);
            b.addEventListener('click',function(){
                if(!L.hasViewPermission())return;
                mode.value=choice.value;mode.dispatchEvent(new Event('change'));
                modeCards.querySelectorAll('button').forEach(function(el){el.setAttribute('aria-pressed',String(el.dataset.mode===mode.value));});
            });
            modeCards.append(b);
        });
""")
        s=replace(s,"E('h3', {}, [_('IPTV mode')]), field('Mode', mode),","E('h3', {}, [_('IPTV mode')]), mode, modeCards,")
        s=replace(s,"var pendingBox = E('div', { 'class': 'cbi-section' });","var pendingBox = E('div', { 'class': 'cbi-section','data-pg-iptv-pending':'' });")

    else:
        marker='return service.View.extend(' if id=='dae' else 'return view.extend('
        declaration='const nativeServiceView = '+marker[len('return '):]
        s=replace(s,marker,declaration)
        check(s.rstrip().endswith(');'),f'{id} is no longer a single class export')
        s=s.rstrip()+f'\nreturn servicePage.wrap(nativeServiceView, "{id}");\n'
    if id in ('xfrpc','zerotier'):
        # Use actual service RPC instances and a local DOM ref (initial
        # rendering can occur before the node is attached to document).
        # Disabled is not an error; rejected RPC is 'unavailable', not off.
        start=s.index('function getServiceStatus()');end=s.index('const nativeServiceView = view.extend(',start)
        native=s[start:end]
        check('callServiceList' in native and 'renderStatus' in native,'unexpected native service status renderer')
        replacement='''function getServiceStatus(){
 return callServiceList(SERVICE).then(res=>{
  if(!res||typeof res!=='object'||Array.isArray(res))return null;
  const entry=res[SERVICE];
  return entry?Object.values(entry.instances||{}).some(i=>i&&i.running===true):false;
 }).catch(()=>null);
}
function serviceStatusNode(){
 const n=E('p',{id:'service_status',role:'status'},_('Collecting data…'));
 const refresh=()=>getServiceStatus().then(r=>n.replaceChildren(E('span',
  {'class':r===true?'pg-service-running':'pg-service-neutral'},
  TITLE+' · '+(r===null?'状态不可用':r?'运行中':'未运行'))));
 refresh();L.Poll.add(refresh,5);return n;
}
'''.replace('SERVICE',repr(id)).replace('TITLE',repr('ZeroTier' if id=='zerotier' else 'FRP 客户端'))
        s=s[:start]+replacement+s[end:]
        start=s.index('s.render=function(');end=s.index('s=m.section(form.NamedSection,',start)
        native=s[start:end]
        check('getServiceStatus' in native and 'service_status' in native,'unexpected native live status section')
        status="s.render=function(){return E('div',{'class':'cbi-section',id:'status_bar'},[serviceStatusNode()]);};\n"
        s=s[:start]+status+s[end:]
    if id=='wol':
        s=replace(s,"table=E('div')","table=E('div',{'class':'pg-wol-table'})")
    if id=='gameblock':
        # The first-party Chinese view need not display repeated English
        # labels on every control. Keep the underlying strings/logic for
        # non-Chinese locales where these bilingual labels were useful.
        pairs=[
          ('快速开关','Quick toggle'),('已停用','Disabled'),('规则已启用','Enabled'),
          ('规则已存在，兼容性待验证','Rule present; compatibility unavailable'),
          ('需撤销或检查','Recovery needed'),('状态读取失败','Status unavailable'),
          ('已保存规则读取失败，请重新设置','Saved policy unavailable'),
          ('上次确认的 DNS-only 规则','Last confirmed DNS-only policy: '),
          ('先预览规则并启用一次，之后即可一键切换。','No confirmed preset. Preview and enable once.'),
          ('一键停用当前规则','Disable'),('一键启用已确认规则','Enable saved policy'),
          ('操作失败','Operation failed'),
        ]
        s=replace(s,"const nativeServiceView = view.extend(","const zhUI=/^zh/i.test(document.documentElement.lang||'');\nconst nativeServiceView = view.extend(")
        for zh,en in pairs:
            old=zh+' / '+en
            # In dynamic prefix strings the suffix colon and space are
            # already supplied by the old English part.
            prefix=zh+('：' if en.endswith(': ') else '')
            full="'"+old+"'"
            if full in s:s=s.replace(full,"(zhUI?"+repr(prefix)+":"+repr(old)+")")
        anchor="  [select,strategy,whole,mode,macs,domains].forEach"
        s=replace(s,anchor,"  toggle.classList.add('cbi-button-action');\n"+anchor)
        old=' / Confirm first use; later reuse the same policy with safety checks. Reboot clears both.'
        s=s.replace(old,'')
    if id=='upnp':
        s=replace(s,"function handleDelRule(num,ev){","function handleDelRule(num,ev){if(!L.hasViewPermission())return;")
        anchor="'class':'btn cbi-button-remove','click':"
        check(s.count(anchor)==2,'UPnP initial vs polled delete buttons changed')
        s=s.replace(anchor,"'class':'btn cbi-button-remove','disabled':!L.hasViewPermission()||null,'click':")
    p.write_text(s);p.chmod(0o644);run('node','--check',p)
def patch_dae(payload):
    # No legacy UI package can enter the integrated image through the DAE
    # self-upgrade helper. Preserve authenticated engine/geodata upgrade,
    # status, locking, service reload, and logs.
    p=payload/'usr/libexec/daeuniverse-pkg'
    s=p.read_text()
    s=replace(s,'dae|honk) return 0 ;;','dae) return 0 ;;')
    s=replace(s,'''dae|honk|luci-app-dae|luci-app-honk|luci-lib-daeuniverse)
			return 0 ;;
		luci-i18n-daeuniverse-zh-cn|luci-i18n-daeuniverse-zh-tw)
			return 0 ;;''','''dae) return 0 ;;''')
    s=replace(s,'''set -- "$app" "luci-app-$app" luci-lib-daeuniverse \\
			luci-i18n-daeuniverse-zh-cn luci-i18n-daeuniverse-zh-tw \\
			v2ray-geoip v2ray-geosite''','set -- "$app" v2ray-geoip v2ray-geosite')
    check('luci-app-' not in s and 'luci-lib-' not in s and 'luci-i18n-' not in s,'legacy DAE UI upgrade target')
    p.write_text(s);run('sh','-n',p)
    p=payload/(RES+'daeuniverse/service.js')
    s=p.read_text()
    s=replace(s,"'dae','honk','luci-app-dae','luci-app-honk','luci-lib-daeuniverse','luci-i18n-daeuniverse-zh-cn','luci-i18n-daeuniverse-zh-tw','v2ray-geoip','v2ray-geosite'","'dae','v2ray-geoip','v2ray-geosite'")
    s=replace(s,"(await Promise.all([this.queryPackages('dae'),this.queryPackages('honk')])).flat()","await this.queryPackages('dae')")
    s=replace(s,"const textarea=E('textarea',{'spellcheck':'false'","const textarea=E('textarea',{'readonly':!L.hasViewPermission()||null,'spellcheck':'false'")
    s=replace(s,"handleSaveFiles(){const dirty=","handleSaveFiles(){if(!L.hasViewPermission())return Promise.reject(new Error(_('Permission denied')));const dirty=")
    s=replace(s,"async handleUpgrade(packages){this.checkButton.disabled=true;","async handleUpgrade(packages){if(!L.hasViewPermission())return;this.checkButton.disabled=true;")
    s=replace(s,"const toggle=this.toggleButton;toggle.style.display='';","const toggle=this.toggleButton;toggle.disabled=!L.hasViewPermission();this.restartButton.disabled=!L.hasViewPermission();toggle.style.display='';")
    s=replace(s,"handleServiceAction(action){const question=","handleServiceAction(action){if(!L.hasViewPermission())return;const question=")
    s=replace(s,"'class':'btn cbi-button cbi-button-save','click':ui.createHandlerFn(this,'handleSaveFiles')","'class':'btn cbi-button cbi-button-save','disabled':!L.hasViewPermission()||null,'click':ui.createHandlerFn(this,'handleSaveFiles')")
    s=replace(s,"'class':'btn cbi-button-action','click':()=>this.handleUpgrade(","'class':'btn cbi-button-action','disabled':!L.hasViewPermission()||null,'click':()=>this.handleUpgrade(")

    p.write_text(s);run('node','--check',p)
def migrate(root,source_roots,files,work):
    """Build from independently extracted, authenticated source APK roots.
    Check every runtime file against exact previous image final payload hash.
    Overlay already contains reviewed <original -> hardened> transformations.
    """
    payload=work/'payload';payload.mkdir()
    records={}; runtime={}
    for name,spec in LOCK['packages'].items():
        orig=source_roots[name]
        check(files_at(orig)==set(spec['files']),f'changed payload inventory {name}')
        for rel,meta in spec['files'].items():
            if rel.startswith('lib/apk/packages/'):continue # old package list metadata, not runtime
            src=(files/rel) if (files/rel).exists() else orig/rel
            check(regular(src) and sha(src)==meta['sha256'],f'unreviewed final bytes: {name} {rel}')
            # The only old ZeroTier default unconditionally removes firewall.zerotier
            # and a ucitrack row. Running it after a keep-config upgrade can destroy
            # the user's custom rule. Suppress it; existing identities/config remain.
            # Locale registration consolidated below. No other UCI defaults removed.
            if rel=='etc/uci-defaults/40_luci-zerotier' or rel.startswith('etc/uci-defaults/luci-i18n-'):
                continue
            check(rel not in runtime,'duplicate runtime ownership '+rel)
            put(payload,rel,src,int(meta['mode'],8));runtime[rel]=name
        records[name]={'version':spec['version'],'arch':spec['arch'],'license':spec['license'],
            'depends':spec['depends'],'origin':spec['origin']}
    for rel in LOCAL_FILES:
        check(rel not in runtime,'duplicate local ownership '+rel)
        src=files/rel;put(payload,rel,src);runtime[rel]='ponwrt-local-source'
    # No destructive default migration is needed. Register the same locale
    # without replacing the user's current language/theme.
    locale='etc/uci-defaults/53-ponwrt-ui-services-language'
    p=payload/locale;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text("#!/bin/sh\nuci set luci.languages.zh_cn='简体中文 (Simplified Chinese)'\nuci commit luci\nexit 0\n")
    p.chmod(0o755);runtime[locale]='ponwrt-local-source'
    put(payload,RES+'ponwrt/services.js',HERE/'services.js',0o644)
    runtime[RES+'ponwrt/services.js']='ponwrt-local-source'
    put(payload,RES+'ponwrt/services.css',HERE/'services.css',0o644)
    runtime[RES+'ponwrt/services.css']='ponwrt-local-source'
    for view,id in VIEW_IDS.items():
        patch_view(payload/(APP+view),id)
    patch_dae(payload)
    for filename,h in LOCK['licenses'].items():
        source=HERE/'licenses'/filename;check(sha(source)==h,'license text changed '+filename)
        rel='usr/share/licenses/'+NAME+'/'+filename;put(payload,rel,source,0o644);runtime[rel]='upstream-license'
    source_manifest='usr/share/licenses/'+NAME+'/SOURCES.json'
    p=payload/source_manifest;p.write_text(json.dumps(LOCK['corresponding_sources'],ensure_ascii=False,indent=2)+'\n')
    p.chmod(0o644);runtime[source_manifest]='ponwrt-local-source'
    allfiles=files_at(payload)
    check(allfiles==set(runtime),'incomplete migration inventory')
    # Local view file ACLs stay under their original names. Legacy route
    # URLs/aliases are intact and the bundle explicitly conflicts with the old
    # UI packages so their files cannot replace these integrated modules.
    attestation={
        'name':NAME,'version':VERSION,'packages':records,
        'depends':LOCK['depends'],
        'ownership':{rel:{'source':runtime[rel],'installed_sha256':sha(payload/rel),
                    'mode':format(stat.S_IMODE((payload/rel).stat().st_mode),'04o')}
              for rel in sorted(runtime)},
        'suppressed_defaults':['etc/uci-defaults/40_luci-zerotier'],
        'translations':'original per-application .lmo files, unified language registration',
        'backend_unchanged_except':['usr/libexec/daeuniverse-pkg'],
        'replacement_ui_packages':sorted(LOCK['packages']),
        'old_legacy_ui_provides':[],
    }
    att=payload/'usr/share/ponwrt/service-ui.json';att.parent.mkdir(parents=True,exist_ok=True)
    att.write_text(json.dumps(attestation,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    att.chmod(0o644)
    # Save final exact derived bytes for cache hashing and static access
    # checks. These copies are identical to files owned by the new APK.
    for rel in files_at(payload):
        put(files,rel,payload/rel)
    return payload,attestation
POST='''#!/bin/sh
[ "${IPKG_NO_SCRIPT}" = "1" ] && exit 0
[ -s "${IPKG_INSTROOT}/lib/functions.sh" ] || exit 0
. "${IPKG_INSTROOT}/lib/functions.sh"
export root="${IPKG_INSTROOT}"
export pkgname="'''+NAME+'''"
add_group_and_user
default_postinst
[ -n "${IPKG_INSTROOT}" ] || {
 rm -f /tmp/luci-indexcache.*
 rm -rf /tmp/luci-modulecache/
 /etc/init.d/rpcd reload 2>/dev/null
}
exit 0
'''
PRE='''#!/bin/sh
[ -s "${IPKG_INSTROOT}/lib/functions.sh" ] || exit 0
. "${IPKG_INSTROOT}/lib/functions.sh"
export root="${IPKG_INSTROOT}"
export pkgname="'''+NAME+'''"
default_prerm
'''
def package(ib,files,feed,work):
    base=ib/'packages';host=ib/'staging_dir/host';apk=host/'bin/apk'
    work.mkdir();sources={}
    for name,spec in LOCK['packages'].items():
        filename=name+'-'+spec['version']+'.apk'
        candidates=[p for p in (feed/filename,base/filename) if regular(p)]
        check(candidates,'missing verified source APK '+name)
        source=candidates[0]; d=dump(apk,source);i=d['info']
        check((i['name'],i['version'],i['arch'])==(name,spec['version'],spec['arch']),'source identity mismatch '+name)
        check(i.get('depends',[])==spec['depends'] and i.get('license','')==spec['license'],'source dependency/license mismatch '+name)
        # The caller has already verified the enclosing IB archive + the
        # downloaded, signed packages (light/DAE/IPTV) with pinned hashes.
        # Reject unknown extra maintainer hook types rather than losing them.
        check(set(d['scripts'])=={'post-install','pre-deinstall','post-upgrade'},'unexpected maintainer hooks '+name)
        dest=work/'sources'/name;dest.mkdir(parents=True)
        run(apk,'--allow-untrusted','extract','--no-chown','--destination',dest,source)
        sources[name]=dest
    payload,att=migrate(base,sources,files,work)
    lst=payload/'lib/apk/packages'/f'{NAME}.list';lst.parent.mkdir(parents=True,exist_ok=True)
    lst.write_text('\n'.join('/'+p for p in sorted(files_at(payload)))+'\n')
    paths=[]
    for kind,src in (('post-install',POST),('post-upgrade',POST.replace('#!/bin/sh\n','#!/bin/sh\nexport PKG_UPGRADE=1\n',1)),('pre-deinstall',PRE)):
        f=work/(kind+'.sh');f.write_text(src);paths.extend(['-s',f'{kind}:{f}'])
    deps=LOCK['depends']+['!'+pkg+'>=0' for pkg in sorted(LOCK['packages'])]
    # Block duplicate optional translation variants of the old package
    # interfaces whenever explicitly selected as old package dependencies.
    args=[str(apk),'mkpkg','-I',f'name:{NAME}','-I',f'version:{VERSION}','-I','arch:noarch',
          '-I','depends:'+' '.join(deps),'-I','description:PonWrt Graphite integrated network and hardware services',
          '-I','license:GPL-3.0-or-later AND Apache-2.0 AND MIT','-I',f'origin:{NAME}',
          '-I','url:https://github.com/Snowail/PonWrt-Graphite']
    out=feed/f'{NAME}-{VERSION}.apk';check(not out.exists(),'duplicate bundle')
    run(host/'bin/fakeroot','--',*args,*paths,'-F',payload,'-o',out,
        env=dict(os.environ,STAGING_DIR_HOST=str(host)))
    d=dump(apk,out);i=d['info']
    check((i['name'],i['version'],i['arch'])==(NAME,VERSION,'noarch'),'new package identity')
    check(set(i['depends'])==set(deps) and not i.get('provides'),'new package dependencies or false Provides')
    for row in d['paths']:
        for ent in [row]+row.get('files',[]):
            acl=ent['acl']; check(acl['user']=='root' and acl['group']=='root' and not (acl['mode']&0o022),'unsafe bundle ownership')
    for p in (work/'removed.txt',work/'pin.txt'):check(not p.exists(),'unexpected prior result')
    (work/'removed.txt').write_text('\n'.join(sorted(LOCK['packages']))+'\n')
    (work/'pin.txt').write_text(NAME+'='+VERSION+'\n')
    (work/'owned.txt').write_text('\n'.join(sorted(files_at(payload)))+'\n')
    print('PASS integrated package:',NAME,VERSION,len(LOCK['packages']),'legacy packages merged;',
          i['installed-size'],'bytes; real dependencies preserved, no alias Provides')
def main():
    ib,files,feed,work=(Path(v).resolve() for v in sys.argv[1:])
    package(ib,files,feed,work)
if __name__=='__main__':main()
