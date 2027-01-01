#!/usr/bin/env python3
"""Stage actual first-party management shell and core RPC module. No old-name
Provides; native LuCI authentication/RPC/validation engines remain installed.
Run after final resource cache generation so package and image bytes agree."""
import argparse, hashlib, json, os, shutil, subprocess
from pathlib import Path
NAME='ponwrt-ui'
VERSION='3.2.0-r11'
DEPENDS=['luci-base','luci-mod-admin-full','luci-mod-network','luci-mod-status','luci-proto-ppp','luci-proto-ipv6','luci-theme-bootstrap','rpcd-mod-rrdns','uhttpd','uhttpd-mod-ubus','lua','luci-lib-jsonc','luci-lib-nixio','ubi-utils','nand-utils','mtd','jsonfilter']
EXACT=['etc/uci-defaults/99-ponwrt-graphite','etc/uci-defaults/95-ponwrt-calibration-retained','lib/upgrade/keep.d/ponwrt-calibration','usr/libexec/ponwrt-calibration.lua','usr/libexec/rpcd/ponwrt.calibration','usr/libexec/rpcd/ponwrt.connections','usr/lib/lua/luci/ponwrt_rpc.lua','usr/libexec/ponwrt-rpc-args.lua','usr/share/rpcd/acl.d/luci-app-ponwrt-calibration.json','usr/share/rpcd/acl.d/luci-app-ponwrt-connections.json','usr/share/luci/menu.d/luci-app-ponwrt-calibration.json','usr/share/luci/menu.d/luci-app-ponwrt-connections.json','usr/share/luci/menu.d/luci-app-ponwrt-graphite.json','www/luci-static/resources/menu-ponwrt.js','www/luci-static/resources/view/ponwrt/calibration.js','www/luci-static/resources/view/ponwrt/connections.js','www/luci-static/resources/ponwrt/calibration-panel.js','www/luci-static/resources/ponwrt/routes.js','www/luci-static/resources/ponwrt/search.js','www/luci-static/resources/ponwrt/search-index.json','www/luci-static/resources/ponwrt/wan-sampler.js','www/luci-static/resources/ponwrt/traffic-model.js','www/luci-static/resources/ponwrt/traffic-sampler.js','usr/share/luci/menu.d/ponwrt-basic-root.json','www/luci-static/resources/ponwrt/calibration-legacy.js','www/luci-static/resources/ponwrt/connections.css','www/luci-static/resources/ponwrt/detailed-status.js','www/luci-static/resources/ponwrt/detailed-status.css','www/luci-static/resources/ponwrt/icons.js','www/luci-static/resources/ponwrt/page.js','www/luci-static/resources/ponwrt/controls.js','usr/share/ponwrt/retired-ui-packages.txt']
ROOTS=['usr/share/ucode/luci/template/themes/ponwrt','www/luci-static/ponwrt','usr/share/licenses/ponwrt-ui']
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('ib',type=Path);p.add_argument('files',type=Path);p.add_argument('feed',type=Path);p.add_argument('work',type=Path);a=p.parse_args()
    apk=a.ib/'staging_dir/host/bin/apk'; assert apk.is_file()
    src=a.files
    # Carry license texts for this derivative and native template components.
    repo=Path(__file__).resolve().parents[2]
    for name,source in [('LICENSE',repo/'LICENSE'),('LuCI-LICENSE',repo/'tools/service-ui/licenses/LuCI-LICENSE')]:
        target=src/'usr/share/licenses/ponwrt-ui'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target);target.chmod(0o644)
    work=a.work;work.mkdir(exist_ok=False,parents=True);out=work/'payload';out.mkdir()
    paths=set(EXACT)
    for sub in ROOTS:
        files=[f for f in (src/sub).rglob('*') if f.is_file() or f.is_symlink()];assert files,sub
        paths.update(f.relative_to(src).as_posix() for f in files)
    paths.update(f.relative_to(src).as_posix() for f in (src/'usr/lib/lua/luci').glob('ponwrt_cal_*.lua'))
    assert any('ponwrt_cal_flow.lua' in f for f in paths) and any('ponwrt_cal_storage.lua' in f for f in paths)
    manifest={}
    for rel in sorted(paths):
        f=src/rel;assert f.is_file() and not f.is_symlink(),rel
        dest=out/rel;dest.parent.mkdir(exist_ok=True,parents=True);shutil.copy2(f,dest)
        mode=f.stat().st_mode&0o777;assert mode in (0o644,0o755),rel
        manifest[rel]={'sha256':digest(f),'mode':f'{mode:04o}'}
    dst=a.feed/f'{NAME}-{VERSION}.apk'
    host=a.ib/'staging_dir/host';cmd=[str(host/'bin/fakeroot'),'--',str(apk),'mkpkg','-I',f'name:{NAME}','-I',f'version:{VERSION}','-I','arch:noarch','-I','depends:'+' '.join(DEPENDS),'-I','description:PonWrt first-party Graphite UI and guarded device utilities','-I','license:MIT AND Apache-2.0','-I',f'origin:{NAME}','-I','url:https://github.com/Snowail/PonWrt-Graphite','-F',str(out),'-o',str(dst)]
    subprocess.run(cmd,check=True,env=dict(os.environ,STAGING_DIR_HOST=str(host)))
    data=json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(dst)]))
    assert data['info']['name']==NAME and data['info']['version']==VERSION and data['info']['arch']=='noarch' and set(data['info']['depends'])==set(DEPENDS) and not data['info'].get('provides'),data['info']
    for row in data['paths']:
        for ent in [row]+row.get('files',[]):
            acl=ent['acl']; assert acl['user']=='root' and acl['group']=='root' and not (acl['mode']&0o022),ent
    (work/'owned.txt').write_text(''.join(f+'\n' for f in sorted(manifest)))
    (work/'pin.txt').write_text(f'{NAME}={VERSION}\n')
    (work/'manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
    # Dispatcher is an inspected in-place overlay of its original luci-base
    # path, never owned/repackaged by the Graphite module.
    rel='usr/share/ucode/luci/dispatcher.uc';dispatcher=src/rel
    assert dispatcher.is_file() and not dispatcher.is_symlink() and dispatcher.stat().st_mode&0o777==0o644
    overrides={rel:{'owner':'luci-base','sha256':digest(dispatcher),'mode':'0644','source_sha256':'52d939f81d825b087c8cddab6c86515c6b1130adfa36bccda5bae127f69e5c17'}}
    rel='www/luci-static/resources/view/status/index.js';status=src/rel
    assert status.is_file() and not status.is_symlink() and status.stat().st_mode&0o777==0o644
    overrides[rel]={'owner':'luci-mod-status','sha256':digest(status),'mode':'0644','source_sha256':'daaa810606420b738d74ed1c1c4d6a9db4be52b799bf4c3722580cb33a12b2ee'}
    (work/'native-overrides.json').write_text(json.dumps(overrides,indent=2,sort_keys=True)+'\n')
    print(f'{NAME}: {len(manifest)} independently owned files, pinned native infrastructure dependencies')
if __name__=='__main__':main()
