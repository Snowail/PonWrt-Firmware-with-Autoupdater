#!/usr/bin/env python3
"""Derive r6 from tracked payload + verified IB metadata; no target compilation."""
import hashlib, json, os, shutil, subprocess, sys
from pathlib import Path

ib,stage,feed,po=map(Path,sys.argv[1:])
src=Path(__file__).resolve().parents[2]/'package/ponwrt-iptv-ui'
host=ib/'staging_dir/host'
apk=host/'bin/apk'; fake=host/'bin/fakeroot'
app='luci-app-ponwrt-iptv'; trans='luci-i18n-ponwrt-iptv-zh-cn'
version='0.1.0-r9'
# Reviewed AN7581 ksmbd/BTF base build 52252120850, source 011d62fac1057ee9301856506aa5bdcf282bab17.
# Its r4 source has no browser player and no curl dependency; r5 adds curl
# for the opt-in signed-TLS playlist fetch, not for streaming.
bases={app:('0.1.0-r4','73aab31362d91fe798aea30fb2e1dec86dfbe1b04b512754a462d90eaff6aa26'),
       trans:('0','df9b56273559135ac1cc7746c9670feffe31c08ab279adf77a3499be3f9cd34e')}
def dump(f):return json.loads(subprocess.check_output([apk,'adbdump','--format','json',f]))
def build(name):
    ver,sha=bases[name]; base=ib/'packages'/f'{name}-{ver}.apk'
    assert base.is_file() and not base.is_symlink()
    assert hashlib.sha256(base.read_bytes()).hexdigest()==sha, f'Unreviewed base APK: {base}'
    d=dump(base); info=d['info']; assert (info['name'],info['version'],info['arch'])==(name,ver,'noarch')
    dest=stage/name; dest.mkdir(mode=0o755)
    if name==app:
        for sub,out in [('root',dest),('htdocs',dest/'www')]:
            source=src/sub
            assert all(not p.is_symlink() for p in source.rglob('*'))
            shutil.copytree(source,out,dirs_exist_ok=True)
        assert set(info['depends'])=={'firewall4','flock','igmpproxy','kmod-nft-bridge','libc','libuci-lua',
                                      '!luci-app-iptv>=0','luci-base','luci-compat','luci-lib-jsonc','luci-lib-nixio','udpxy'}
        depends=[x for x in info['depends'] if x!='udpxy']+['rtp2httpd','omcproxy']+['ip-full','curl','ca-bundle','bind-dig','ponwrt-ui']
        assert len(depends)==len(set(depends))
    else:
        lang=dest/'usr/lib/lua/luci/i18n/iptv.zh-cn.lmo';lang.parent.mkdir(parents=True)
        subprocess.run([po,src/'po/zh_Hans/iptv.po',lang],check=True)
        assert lang.stat().st_size>0
        defaults=dest/'etc/uci-defaults'/name;defaults.parent.mkdir(parents=True)
        defaults.write_text("uci set luci.languages.zh_cn='简体中文 (Simplified Chinese)'; uci commit luci\n")
        defaults.chmod(0o755)
        depends=['libc',f'{app}={version}']
    listed=sorted('/'+str(p.relative_to(dest)) for p in dest.rglob('*') if p.is_file())
    assert not any(('mpegts' in p or p.endswith('/iptv/player.js')) for p in listed)
    lst=dest/'lib/apk/packages'/f'{name}.list';lst.parent.mkdir(parents=True,exist_ok=True);lst.write_text('\n'.join(listed)+'\n')
    args=[str(apk),'mkpkg','-I',f'name:{name}','-I',f'version:{version}','-I','arch:noarch','-I','depends:'+' '.join(depends)]
    for k in ['description','license','origin','maintainer','url','provides','tags']:
        if k not in info:continue
        val=info[k];args+=['-I',k+':'+(' '.join(val) if isinstance(val,list) else val)]
    assert set(d['scripts'])=={'post-install','pre-deinstall','post-upgrade'}
    for kind,script in d['scripts'].items():
        f=stage/f'{name}-{kind}.sh';f.write_text(script);args+=['-s',f'{kind}:{f}']
    out=feed/f'{name}-{version}.apk'; assert not out.exists()
    # Without fakeroot, apk encodes the CI runner username in every package
    # ACL. Use the same verified IB fakeroot as the firmware build itself.
    env=dict(os.environ,STAGING_DIR_HOST=str(host))
    subprocess.run([fake,'--',*args,'-F',str(dest),'-o',str(out)],check=True,env=env)
    r=dump(out); i=r['info']; assert i['version']==version and i['arch']=='noarch' and i['name']==name
    assert set(i['depends'])==set(depends) and r['scripts']==d['scripts']
    for row in r['paths']:
        for entry in [row]+row.get('files',[]):
            acl=entry['acl']
            assert acl['user']=='root' and acl['group']=='root', (name,entry)
            assert not (acl['mode'] & 0o022), (name,entry)
    print('PASS',name,version,'root-owned payload, dependency set, original maintainer hooks;',i['installed-size'],'bytes')
for n in bases:build(n)

(stage/'pins.txt').write_text(''.join(n+'='+version+'\n' for n in (app,trans)))
