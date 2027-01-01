#!/usr/bin/env python3
"""Derive the production APK from the qualified ARM64 binary and reviewed service files."""
import hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
ib,feed,work=map(Path,sys.argv[1:]); binary=Path(os.environ['PONWRT_RTP2HTTPD_BINARY']).resolve()
lic=Path(os.environ['PONWRT_RTP2HTTPD_LICENSE']).resolve()
repo=Path(__file__).resolve().parents[2]
src=repo/'package/rtp2httpd/root';host=ib/'staging_dir/host';apk=host/'bin/apk'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(binary)=='67350034f7f3143dee2a66529e48be3bf40cd57f556f105d644db1192ea9beda'
assert sha(lic)=='32b1062f7da84967e7019d01ab805935caa7ab7321a7ced0e30ebe75e5df1670'
name,version='rtp2httpd','3.19.0_git20261231-r2'
work.mkdir();payload=work/'payload';shutil.copytree(src,payload)
for rel,path,mode in [('usr/bin/rtp2httpd',binary,0o755),('usr/share/licenses/rtp2httpd/LICENSE',lic,0o644)]:
 dst=payload/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dst);dst.chmod(mode)
owned=sorted('/'+str(p.relative_to(payload)) for p in payload.rglob('*') if p.is_file())
lst=payload/'lib/apk/packages/rtp2httpd.list';lst.parent.mkdir(parents=True);lst.write_text('\n'.join(owned)+'\n')
deps=['libc','libgcc','lua','libuci-lua','luci-lib-jsonc','luci-lib-nixio','flock','ip-full','nftables-json','!udpxy>=0']
# All archive metadata is reproducible; the later ephemeral signature is intentionally new.
epoch=1798708599
for f in sorted([payload,*payload.rglob('*')]):os.utime(f,(epoch,epoch),follow_symlinks=False)
out=feed/f'{name}-{version}.apk'
assert not out.exists()
# No auto-start scripts: defaults enable only exact confirmed legacy state.
pre=work/'pre-deinstall.sh'
pre.write_text('#!/bin/sh\n[ -n "${IPKG_INSTROOT}" ] && exit 0\n/etc/init.d/rtp2httpd stop\n/etc/init.d/rtp2httpd disable\n')
args=[host/'bin/fakeroot','--',apk,'mkpkg','-I','name:'+name,'-I','version:'+version,'-I','arch:aarch64_cortex-a53','-I','depends:'+' '.join(deps),'-I','license:GPL-2.0-or-later','-I','url:https://github.com/stackia/rtp2httpd','-I','description:Graphite managed LAN IPTV relay','-s','pre-deinstall:'+str(pre),'-F',payload,'-o',out]
subprocess.run([str(x) for x in args],check=True,env=dict(os.environ,STAGING_DIR_HOST=str(host)))
d=json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(out)]));info=d['info']
assert info['name']==name and info['version']==version and set(info['depends'])==set(deps)
for row in d['paths']:
 for x in [row,*row.get('files',[])]:
  assert x['acl']['user']=='root' and x['acl']['group']=='root' and not x['acl']['mode']&0o022
(work/'pin.txt').write_text(f'{name}={version}\n')
(work/'proof.json').write_text(json.dumps({'name':name,'version':version,'source':'fa03beceeffa1088743228209178c1a68d3cf803','sha256':sha(out),'binary_sha256':sha(binary),'owned':owned},indent=2)+'\n')
print('PASS managed rtp2httpd package',out,sha(out))
