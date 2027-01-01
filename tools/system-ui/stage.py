#!/usr/bin/env python3
"""V4: independent basic system views; native professional package owners remain.
Only exact pinned upstream sources and existing safety patches are used.
"""
import argparse, hashlib, json, pathlib, subprocess, tempfile
from status import stage as stage_pro_status
VERSION='26.302.04020~df794c7'
PIN='df794c7'
VIEW='www/luci-static/resources/view/'
APK_SHA={'luci-mod-status':'8092c0c82a67f84450cff2b32d61a936ca51b09f2a450036b0cb4a6ce7a33527','luci-mod-system':'d8573108a634b6eebf9bc24d331a90869466fc140b91c49d9ea8b73d0550f78e','luci-app-package-manager':'79434589dd3e77ad419a55696159cf28a2e304a229a937638c9485f8248d708b'}
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def exact(s,a,b):
    check(s.count(a)==1,'Pinned source anchor changed: '+a[:70]);return s.replace(a,b,1)
def flash(s):
    # The new UI never bypasses actual image compatibility/size/sysupgrade checks.
    a="if ((!is_valid || is_too_big || res[2].code != 0) && is_forceable) {"
    j=s.index(a);k=s.index("body.push(E('div', { 'class': 'right' }",j)
    s=s[:j]+"""if (!is_valid || is_too_big || res[2].code != 0) {
             cntbtn.disabled = true;
             body.push(E('p', {'class':'alert-message danger'}, _('The firmware validation failed. Flashing is blocked.')));
            }
            """+s[k:]
    a="opts.force[0].addEventListener('change', function(ev) {"
    j=s.index(a);k=s.index("opts.keep[0].addEventListener",j)
    s=s[:j]+s[k:]
    s=exact(s,"if (opts[key][0].checked == opts[key][1])","if (key !== 'force' && opts[key][0].checked == opts[key][1])")
    s=exact(s,"var attach = function (node) {","var attach = function (node) {\n        node.classList.add('pg-native-flash');\n        node.prepend(E('link',{rel:'stylesheet',href:L.resource('ponwrt/maintenance.css')+'?v='+encodeURIComponent(L.env.resource_version||'3')}));")
    return s
def pkg(s):
    s=exact(s,"function handlePkg(ev)\n{","function handlePkg(ev)\n{\n    if (isReadonlyView || !L.hasViewPermission()) return Promise.resolve();")
    # APK signed feeds and a user-uploaded signed APK are supported; the runtime
    # helper rejects arbitrary URL, force flags, bulk upgrades and protected core changes.
    s=exact(s,"\t\tif (cmd === 'remove')\n\t\t\targv.push('--force-removal-of-dependent-packages')","\t\t/* PonWrt: required-package removal is never forced. */")
    s=exact(s,"\t\tif (owr && owr.checked)\n\t\t\targv.push('--force-overwrite');","\t\t/* PonWrt: overlapping package files must never be forced. */")
    s=s.replace("'Package name or URL…'","'Package name…'")
    # Disable the obsolete overwrite option rather than leaving a no-op checkbox.
    # Native action onclick remains wired but command validation is enforced by helper.
    check("'id': 'overwrite-cb'" in s,'Overwrite option anchor changed')
    j=s.index("'id': 'overwrite-cb',");j=s.rfind("E('p', [",0,j)
    k=s.index("E('div', { 'class': 'right' }",j)
    # Remove the obsolete checkbox paragraph, with its enclosing controls div.
    s=s[:j]+"''\n\t\t]),\n\t\t"+s[k:]
    # Prevent URL in the UI too. Native helper is the actual boundary.
    a="else if (name_or_url.indexOf('/') !== -1) {"
    check(s.count(a)==1,'Manual install anchor changed')
    j=s.index(a);k=s.index("\n\telse if",j+len(a))
    s=s[:j]+a+"\n\t\twarning = E('p', {}, _('Use a configured signed repository or upload a signed APK.'));\n\t\tinstall = '';\n\t}"+s[k:]
    # Native render used a bare animation-frame callback which could fire
    # before the asynchronously arranged Graphite view mounted. Keep catalog
    # initialization exactly once, at the actual mounted DOM entry point.
    a="requestAnimationFrame(function() {\n\t\t\tupdateLists(listData)\n\t\t});"
    b="""let frames=0;
        function waitForPackageLayout() {
            if (document.getElementById('packages')) { updateLists(listData); return; }
            if (++frames < 240) requestAnimationFrame(waitForPackageLayout);
        }
        requestAnimationFrame(waitForPackageLayout);"""
    s=exact(s,a,b)
    s=exact(s,"E('style', { 'type': 'text/css' }, [ css ]),","E('style', { 'type': 'text/css' }, [ css ]),\n            E('link',{rel:'stylesheet',href:L.resource('ponwrt/maintenance.css')+'?v='+encodeURIComponent(L.env.resource_version||'3')}),")
    s=exact(s,"const view = E([], [","const view = E('div', {'class':'pg-native-packages'}, [")
    s=exact(s,"const mount = L.toArray(data[0].filter(function(m) { return m.mount === '/' || m.mount === '/overlay' }))\n\t\t\t\t.sort(function(a, b) { return a.mount > b.mount })[0] || { size: 0, free: 0 };",
        "const mount = overlay || data[0].find(m => m.mount === '/') || { size: 0, free: 0 };")
    return s

BASIC='www/luci-static/resources/view/ponwrt/basic/system/'
MENU='usr/share/luci/menu.d/'
RESTORE_NAMES=['sshkeys','startup','crontab','plugins','reboot']
# Security-specific exceptions: retain signed package and firmware guards,
# actual native system NTP bindings and existing protected repository public
# key manager; not generic copies of the V3 maintenance pages.
NATIVE_RETAIN=['luci-mod-system','luci-mod-status','luci-app-package-manager','luci-i18n-package-manager-zh-cn','luci-app-ponwrt-update']
def remove_between(s,a,b):
    check(s.count(a)==1 and s.count(b)==1,'basic source anchor changed: '+a[:70])
    start=s.index(a);end=s.index(b,start+len(a));return s[:start]+s[end:]
def remove_theme(s):
    return remove_between(s,"o = s.taboption('language', form.ListValue, '_mediaurlbase'","o = s.taboption('language', form.Flag, '_tablefilters'")
def basic_flash(s, pro=False):
    # The same original image validation, upload, reset, backup, restore,
    # confirmation, reconnect and online updater callbacks remain. Advanced
    # raw-MTD export, sysupgrade.conf editing and bootloader backup are Pro-only.
    s=exact(s,"m.tabbed = true;","m.tabbed = false;")
    # Map.save() calls renderContents directly, not render(). Reapply the
    # shared cards on every native redraw; retain selected advanced tab.
    s=exact(s,"var _ponwrtOrigRender = m.render.bind(m);\nm.render = function () {",
        "var _ponwrtOrigRender = m.renderContents.bind(m);\nvar pgMaintTab = 0;\nm.renderContents = function () {\n    const previousHeading = m.root?.querySelector(':scope > .pg-page-header');")
    s=exact(s,"var r = _ponwrtOrigRender();\n\treturn (r && typeof r.then === 'function') ? r.then(attach) : attach(r);",
        """var r = _ponwrtOrigRender();
    return Promise.resolve(r).then(attach).then(function(node){
        const rawTitle=node.querySelector(':scope > h2');
        if(previousHeading && rawTitle)rawTitle.replaceWith(previousHeading);
        return node;
    });""")
    s=exact(s,"node.classList.add('pg-native-flash');","node.classList.add('pg-native-flash','pg-basic-flash');")
    if not pro:
        s=remove_between(s,"const mtdblocks = [];","o = s.option(form.SectionValue, 'actions', form.NamedSection, 'actions', 'actions', _('Flash new firmware image')")
        s=remove_between(s,"s = m.section(form.NamedSection, 'config', 'config', _('Configuration')","return m.render();")
    # Shared layout. Keep the very same status cell nodes, schedule
    # selector and command buttons with original callbacks (do not clone
    # or rebind a native control). Both modes use this layout.
    s=exact(s,"'require view';","'require view';\n'require ponwrt.maintenance as pgBasic';")
    s=exact(s,"var progress = E('span', {}, '读取中…'), timer;",'''var progress = E('span', {}, '读取中…'), timer;
        var jobBadge = pgBasic.statusBadge('正在读取','unknown');
        var meter = E('progress', {max:100,hidden:true,'aria-label':'固件下载进度'});
        var meterText = E('span', {});
        var meterRow = E('div', {'class':'pg-basic-update-meter','hidden':true},[meter,meterText]);
        function updateBasicProgress(job,label) {
            const p=job?.phase;
            jobBadge.dataset.tone=p==='ready'?'good':p==='failed'||p==='interrupted'?'warn':'unknown';
            jobBadge.querySelector('span').textContent=label||'状态未知';
            const measured=job&&['downloading','retrying','verifying','ready','failed','interrupted'].includes(p)&&
                Number.isSafeInteger(job.bytes)&&Number.isSafeInteger(job.total)&&job.total>0&&job.bytes>=0&&job.bytes<=job.total;
            meterRow.hidden=meter.hidden=!measured;
            if(measured){
                const percent=100*job.bytes/job.total;
                meter.value=percent;meterText.textContent=Math.floor(percent)+'%';
            }else{meter.removeAttribute('value');meterText.textContent='';}
        }
        ''')
    s=exact(s,"btnDownload.disabled = isReadonlyView || busy;", "updateBasicProgress(j,labels[j.phase]);\n            btnDownload.disabled = isReadonlyView || busy;")
    s=exact(s,"progress.textContent = '读取下载状态失败：' + err.message;", "progress.textContent = '读取下载状态失败：' + err.message;\n            updateBasicProgress(null,'状态不可用');")
    # Remove only the injected table construction in the independent Basic
    # source, not native m.render, refreshJob, refreshRestore or operations.
    s=remove_between(s,"var box = E('div', { 'class': 'cbi-section', 'id': 'ponwrt-update' }","var attach = function (node) {")
    a="var attach = function (node) {"
    b='''function fact(label,value) {
            return E('div',{'class':'pg-basic-update-fact'},[E('small',{},label),value]);
        }
        function actionRow(...buttons){return E('div',{'class':'pg-basic-update-actions'},buttons);}
        var box = E('div', {'class':'pg-basic-update','id':'ponwrt-update'}, [
          pgBasic.card(pgBasic.taskTitle('download','固件更新'),
              '定时检查可在后台下载新版本；校验通过后仍需单独确认刷写。',
              [
                E('div',{'class':'pg-basic-update-versions'},[
                    fact('当前版本',current),fact('最新版本',latest)
                ]),
                E('div',{'class':'pg-basic-update-check'},[E('small',{},'版本检查'),status]),
                E('div',{'class':'pg-basic-update-progress'},[
                    E('div',{'class':'pg-basic-update-state'},[E('small',{},'下载与校验'),jobBadge]),
                    progress,meterRow
                ]),
                actionRow(btnCheck,btnNotes,btnDownload,btnFlash)
              ]),
          E('div', {'class':'pg-basic-update-support'}, [
            pgBasic.card(pgBasic.taskTitle('settings','更新设置'),null,[
              E('div',{'class':'pg-basic-update-setting'},[fact('GitHub 代理',proxyCell),btnProxy]),
              E('div',{'class':'pg-basic-update-setting'},[E('small',{},'固件检查频率'),cells[4][1]])
            ]),
            pgBasic.card(pgBasic.taskTitle('box','软件包恢复'), '在刷写确认窗口选择是否恢复额外软件包。',
              [restoreStatus,actionRow(btnRestoreRetry)])
          ])
        ]);
        var attach = function (node) {'''
    s=exact(s,a,b)
    s=exact(s,"node.appendChild(box);",'''const firstSection = node.querySelector(':scope > .cbi-section');
        node.insertBefore(box, firstSection);
        // Decorate the existing native SectionValue tasks, keeping their
        // section hierarchy, event-bound controls, dependencies and ACL intact.
        if(firstSection){
          firstSection.classList.add('pg-basic-flash-actions');
          for(const task of firstSection.querySelectorAll('.cbi-value > .cbi-section')){
            const icon=task.querySelector('[data-name="dl_backup"]')?'download':
                       task.querySelector('[data-name="restore"]')?'shield':
                       task.querySelector('[data-name="sysupgrade"]')?'box':'box';
            task.classList.add('pg-basic-flash-task');
            const h=task.querySelector(':scope > h3,:scope > legend');
            if(h)h.replaceChildren(pgBasic.taskTitle(icon,h.textContent));
          }
        }''')
    # Pro uses the exact same update and backup cards. Move original MTD
    # SectionValue and configuration nodes (not clones) to two local tabs.
    if pro:s=exact(s,"o.rows = 30;","o.rows = 12;")
    advanced=(pathlib.Path(__file__).parent/'flash-pro-tabs.js').read_text() if pro else ''
    s=exact(s,"var uboot = ponwrtUbootCard();\n\t\tnode.appendChild(uboot.node);\n\t\tuboot.refresh();",advanced)
    return s
def load_source(apk,base,n,root):
    p=base/(n+'-'+VERSION+'.apk')
    check(p.is_file() and not p.is_symlink(),'missing locked APK '+n)
    check(hashlib.sha256(p.read_bytes()).hexdigest()==APK_SHA[n],'pinned APK hash mismatch '+n)
    info=json.loads(subprocess.check_output([apk,'adbdump','--format','json',str(p)]))['info']
    check((info['name'],info['version'],info['arch'])==(n,VERSION,'aarch64_cortex-a53' if n=='luci-mod-status' else 'noarch'),'pinned APK metadata mismatch '+n)
    subprocess.run([apk,'--allow-untrusted','extract','--no-chown','--destination',str(root),str(p)],check=True)
def write(f,rel,s):
    p=f/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s);p.chmod(0o644)
def writejs(f,rel,s):
    write(f,rel,s)
    subprocess.run(['node','-e',"new Function(require('fs').readFileSync(process.argv[1],'utf8'))",str(f/rel)],check=True)
def move_mount_route(menu):
    old='admin/system/mounts'
    new='admin/system/usb/mounts'
    original=menu[old]
    check(original['action']=={'type':'view','path':'system/mounts'} and
          original['depends']=={'acl':['luci-mod-system-mounts'],'fs':{'/sbin/block':'executable'}},
          'native mount route gate changed')
    check(new not in menu,'native USB mount route collision')
    direct=json.loads(json.dumps(original));direct['order']=30
    # A direct view keeps dispatchpath under USB and all native tabs. An
    # untitled reverse alias keeps saved old URLs usable, never a second menu.
    menu[new]=direct
    oldspec=json.loads(json.dumps(original));oldspec.pop('title',None)
    oldspec['action']={'type':'alias','path':new};oldspec['firstchild_ineligible']=True
    menu[old]=oldspec
    return menu
def storage_acl(acl):
    read=acl['luci-mod-system-mounts']['read']['ubus']
    check('ponwrt.storage' not in read and set(read['luci'])=={'getMountPoints','getBlockDevices'},'native mount RPC gate changed')
    read['ponwrt.storage']=['inventory']
    return acl

def stage(apk,base,files,pin):
    check(pin.startswith(PIN),'unsupported LuCI source pin')
    f=pathlib.Path(files);base=pathlib.Path(base)
    with tempfile.TemporaryDirectory() as td:
      root=pathlib.Path(td)
      for n in ('luci-mod-system','luci-app-package-manager','luci-mod-status'):
        load_source(apk,base,n,root)
      # Keep the old owner menus and ACLs exactly; no fabricated first-child
      # hub, no repackaging or unconditional third-party deny/compat route.
      menu=json.loads((root/(MENU+'luci-mod-system.json')).read_text())
      check(menu['admin/system/admin']['action']=={'type':'firstchild'},'native administration route changed')
      # Allow only actual existing native ACL and fs conditions on basic routes.
      # Parent basic/system group is from shell. Security intentionally uses
      # the original admin parent gate, then exact child scope.
      routes={}
      def route(suffix,source,title,view):
        row=json.loads(json.dumps(source));row.update(title=title,action={'type':'view','path':'ponwrt/basic/system/'+view})
        routes['admin/ponwrt/basic/system/'+suffix]=row
      route('general',menu['admin/system/system'],'系统与时间','general')
      # Direct parent dispatch to first satisfied native-gated task, no duplicate hub.
      routes['admin/ponwrt/basic/system/security']={**json.loads(json.dumps(menu['admin/system/admin'])), 'title':'管理与安全'}
      route('security/password',menu['admin/system/admin/password'],'我的账号','password')
      routes['admin/ponwrt/basic/system/security/password']['depends']['acl'].append('luci-app-ponwrt-account')
      route('security/sshkeys',menu['admin/system/admin/sshkeys'],'SSH 公钥','sshkeys')
      route('backup',menu['admin/system/flash'],'备份与更新','backup')
      route('reboot',menu['admin/system/reboot'],'重启','reboot')
      # The menu is discoverable only when its original underlying capabilities
      # exist. The main shell selects Basic vs Pro, not an authorization flag.
      write(f,MENU+'ponwrt-basic-system.json',json.dumps(routes,ensure_ascii=False,indent=2)+'\n')
      for n in ('luci-mod-system','luci-app-package-manager','luci-mod-status'):
        # Don't overwrite another agent's intentional native owner route file:
        # only the V3 system menu was modified by this module; base status and
        # network core retain their pinned routes; no V3 replacement of logs.
        rel=MENU+n+'.json'
        if n=='luci-mod-system':
          # Native plugin route remains conditional on a real file provider.
          d=move_mount_route(menu)
          # Both routes retain their native ACL; share the single Graphite reboot view.
          check(d["admin/system/reboot"]["action"]=={"type":"view","path":"system/reboot"},"native reboot route changed")
          d["admin/system/reboot"]["action"]={"type":"view","path":"ponwrt/basic/system/reboot"}
          dep=d['admin/system/plugins']['depends']
          dep['fs']={'/www/luci-static/resources/view/plugins':'directory'}
          write(f,rel,json.dumps(d,ensure_ascii=False,indent=2)+'\n')
        elif (f/rel).exists() and n=='luci-app-package-manager':
          write(f,rel,(root/rel).read_text())
      # The lock status is read-only, scoped to the exact native role.
      pkg_acl='usr/share/rpcd/acl.d/luci-app-package-manager.json'
      acl=json.loads((root/pkg_acl).read_text())
      read=acl['luci-app-package-manager']['read']['file']
      check(read['/usr/libexec/package-manager-call list-installed']==['exec'] and
            '/usr/libexec/package-manager-call list-lock' not in read, 'package ACL drift')
      read['/usr/libexec/package-manager-call list-lock']=['exec']
      write(f,pkg_acl,json.dumps(acl,ensure_ascii=False,indent=2)+'\n')
      # Copy custom, common key import/reboot before restoring native Pro pages.
      for n in ('sshkeys','reboot'):
        src=f/(VIEW+'system/'+n+'.js');check(src.is_file(),'missing reviewed basic '+n)
        writejs(f,BASIC+n+'.js',src.read_text())
      # Independently authored ordinary pages; never regenerate the native CBI forms.
      for name in ('password','general'):
        rel=BASIC+name+'.js'; check((f/rel).is_file(),'missing ordinary system view '+rel);writejs(f,rel,(f/rel).read_text())
      for n in RESTORE_NAMES:
        rel=VIEW+'system/'+n+'.js'
        # Native APK owns original; remove V3 overlay rather than double-own.
        (f/rel).unlink(missing_ok=True)
      for n in ('syslog','dmesg','processes'):
        (f/(VIEW+'status/'+n+'.js')).unlink(missing_ok=True)
      stage_pro_status(root,f)
      for rel in (MENU+'luci-app-ponwrt-maintenance.json','usr/share/rpcd/acl.d/ponwrt-ui-inventory.json','usr/libexec/rpcd/ponwrt.ui',
        VIEW+'ponwrt/compatibility.js',VIEW+'ponwrt/administration.js','www/luci-static/resources/ponwrt/native-maintenance.js','www/luci-static/resources/ponwrt/logs.js'):
        (f/rel).unlink(missing_ok=True)
      # No extra write grants; manual flash can never bypass the native
      # compatibility/size/test gate even by invoking the old force ACL argv.
      rel='usr/share/rpcd/acl.d/luci-mod-system.json'
      d=storage_acl(json.loads((root/rel).read_text()))
      entries=d['luci-mod-system-flash']['write']['file']
      force=[k for k in entries if k.startswith('/sbin/sysupgrade ') and ' --force ' in k]
      check(len(force)==5,'native force ACL surface changed')
      for k in force:del entries[k]
      write(f,rel,json.dumps(d,ensure_ascii=False,indent=2)+'\n')
    # Current pinned patches already staged these three sources. Only the
    # native signed package manager remains: no Basic copy or menu shortcut.
    (f/(BASIC+'packages.js')).unlink(missing_ok=True)
    for rel,fn,basic,name in [
       (VIEW+'system/system.js',remove_theme,None,None),
       (VIEW+'system/flash.js',flash,basic_flash,'backup'),
       (VIEW+'package-manager.js',pkg,None,None)]:
      dst=f/rel;check(dst.is_file() and not dst.is_symlink(),'missing staged integration '+rel)
      full=fn(dst.read_text());writejs(f,rel,basic(full,pro=True) if basic else full)
      if basic:writejs(f,BASIC+name+'.js',basic(full))
    print('PASS V5 native system/status/package owners and USB mount tab preserved, independent common-task basic views, original ACLs and exact safety overrides')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('apk');p.add_argument('base');p.add_argument('files');p.add_argument('pin');a=p.parse_args();stage(a.apk,a.base,a.files,a.pin)
