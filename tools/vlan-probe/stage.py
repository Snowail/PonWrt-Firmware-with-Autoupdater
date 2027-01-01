#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Compile the first-party diagnostic with the pinned native toolchain; the
# normal whole-profile feed signer signs this APK along with the UI packages.
import hashlib,json,os,subprocess,sys
from pathlib import Path
ib,feed,work=map(Path,sys.argv[1:])
src=Path(__file__).resolve().with_name('probe.c')
cc=Path(os.environ['PONWRT_VLAN_PROBE_CC']).resolve()
assert cc.is_file() and cc.name=='aarch64-openwrt-linux-musl-gcc'
readelf=cc.with_name('aarch64-openwrt-linux-musl-readelf')
strip=cc.with_name('aarch64-openwrt-linux-musl-strip')
work.mkdir();payload=work/'payload';binary=payload/'usr/libexec/ponwrt-vlan-probe'
binary.parent.mkdir(parents=True)
compiler_env=dict(os.environ,STAGING_DIR=os.environ["PONWRT_VLAN_PROBE_STAGING"])
subprocess.run([str(cc),'-std=c11','-Os','-Wall','-Wextra','-Werror','-fPIE','-pie','-Wl,-z,relro,-z,now','-o',str(binary),str(src)],check=True,env=compiler_env)
subprocess.run([str(strip),str(binary)],check=True)
elf=subprocess.check_output([str(readelf),'-h','-l','-d',str(binary)],text=True)
assert 'AArch64' in elf and '/lib/ld-musl-aarch64.so.1' in elf
assert set(line.split('[')[1].split(']')[0] for line in elf.splitlines() if '(NEEDED)' in line)=={'libc.so','libgcc_s.so.1'}
binary.chmod(0o755)
host=ib/'staging_dir/host';apk=host/'bin/apk';fake=host/'bin/fakeroot'
name,version='ponwrt-vlan-probe','1.0.0-r1';out=feed/f'{name}-{version}.apk'
assert not out.exists()
args=[fake,'--',apk,'mkpkg','-I','name:'+name,'-I','version:'+version,'-I','arch:aarch64_cortex-a53','-I','depends:libc libgcc','-I','license:MIT','-I','description:Graphite bounded PADI-only VLAN discovery diagnostic','-F',payload,'-o',out]
subprocess.run([str(x) for x in args],check=True,env=dict(os.environ,STAGING_DIR_HOST=str(host)))
archive=json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(out)]));info=archive['info']
assert info['name']==name and info['version']==version and info['arch']=='aarch64_cortex-a53' and set(info['depends'])=={'libc','libgcc'}
assert not archive.get('scripts')
files=[]
for row in archive['paths']:
 for item in [row,*row.get('files',[])]:
  acl=item['acl'];assert acl['user']=='root' and acl['group']=='root' and not acl['mode']&0o6022
 for item in row.get('files',[]):files.append((row['name']+'/'+item['name']).lstrip('/'))
assert files==['usr/libexec/ponwrt-vlan-probe']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
(work/'pin.txt').write_text(name+'='+version+'\n')
(work/'proof.json').write_text(json.dumps({'package':name,'version':version,'source_sha256':sha(src),'binary_sha256':sha(binary),'unsigned_sha256':sha(out)},indent=2)+'\n')
print('PASS bounded PADI-only ARM64 APK',out,sha(out))
