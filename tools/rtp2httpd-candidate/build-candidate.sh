#!/bin/bash
# This stages a candidate APK only. It does not edit feeds, images, services, or devices.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
source_repo="$(realpath "${1:?upstream git clone}")"
out="$(realpath -m "${2:?new output directory}")"
toolchain="$(realpath "${3:?aarch64 musl toolchain}")"
staging="$(realpath "${4:?target staging dir}")"
ib="$(realpath "${5:?signed native ImageBuilder used only for host apk/fakeroot}")"
[[ ! -e "$out" ]]
mkdir "$out" "$out/src" "$out/payload"
pin=fa03beceeffa1088743228209178c1a68d3cf803
[ "$(git -C "$source_repo" rev-parse "$pin^{commit}")" = "$pin" ]
git -C "$source_repo" archive --format=tar.gz --prefix=rtp2httpd/ "$pin" > "$out/source.tar.gz"
[ "$(sha256sum "$out/source.tar.gz" | awk '{print $1}')" = 616d24961b235683c53c6517a5007493311c2602f81e93ad08ceaaf2e9a8aa07 ]
tar -xzf "$out/source.tar.gz" -C "$out/src" --strip-components=1
[ "$(sha256sum "$out/src/LICENSE" | awk '{print $1}')" = 32b1062f7da84967e7019d01ab805935caa7ab7321a7ced0e30ebe75e5df1670 ]
(cd "$out/src"; patch --batch -p1 < "$here/graphite-relay-hardening.patch")
export STAGING_DIR="$staging" PATH="$toolchain/bin:$PATH" RELEASE_VERSION="3.19.0-git-fa03bece-graphite-candidate"
cmake -S "$out/src" -B "$out/build" -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 -DCMAKE_C_COMPILER="$toolchain/bin/aarch64-openwrt-linux-musl-gcc" -DCMAKE_BUILD_TYPE=MinSizeRel -DENABLE_WEB_PLAYER=OFF -DENABLE_AGGRESSIVE_OPT=OFF -DCMAKE_C_FLAGS="-Os -ffunction-sections -fdata-sections" -DCMAKE_EXE_LINKER_FLAGS="-Wl,--gc-sections" > "$out/cmake.log" 2>&1
cmake --build "$out/build" -j"${JOBS:-8}" > "$out/build.log" 2>&1
"$toolchain/bin/aarch64-openwrt-linux-musl-strip" "$out/build/rtp2httpd"
"$toolchain/bin/aarch64-openwrt-linux-musl-readelf" -h -l -d "$out/build/rtp2httpd" > "$out/elf.txt"
grep -q 'AArch64' "$out/elf.txt"
grep -q '/lib/ld-musl-aarch64.so.1' "$out/elf.txt"
[ "$(grep 'NEEDED' "$out/elf.txt" | wc -l)" = 2 ]
grep 'NEEDED' "$out/elf.txt" | grep -q '\[libc.so\]'
grep 'NEEDED' "$out/elf.txt" | grep -q '\[libgcc_s.so.1\]'
install -D -m755 "$out/build/rtp2httpd" "$out/payload/usr/bin/rtp2httpd-graphite-candidate"
install -D -m644 "$out/src/LICENSE" "$out/payload/usr/share/licenses/rtp2httpd-graphite-candidate/LICENSE"
apk="$ib/staging_dir/host/bin/apk"; fake="$ib/staging_dir/host/bin/fakeroot"
export STAGING_DIR_HOST="$ib/staging_dir/host"
"$fake" -- "$apk" mkpkg -I name:rtp2httpd-graphite-candidate -I version:3.19.0_git20261231-r2 -I arch:aarch64_cortex-a53 -I 'depends:libc libgcc' -I license:GPL-2.0-or-later -I url:https://github.com/stackia/rtp2httpd -I 'description:Graphite isolated relay candidate; manually invoked, not a release' -F "$out/payload" -o "$out/rtp2httpd-graphite-candidate.apk"
"$apk" adbdump --format json "$out/rtp2httpd-graphite-candidate.apk" > "$out/apk.json"
python3 - "$out" <<'PY'
from pathlib import Path
import json,sys,hashlib
p=Path(sys.argv[1]); d=json.loads((p/'apk.json').read_text());i=d['info']
assert i['arch']=='aarch64_cortex-a53' and set(i['depends'])=={'libc','libgcc'} and i['license']=='GPL-2.0-or-later'
assert not d.get('scripts')
files=[]
for row in d['paths']:
 for entry in [row]+row.get('files',[]):
  assert entry['acl']['user']=='root' and entry['acl']['group']=='root' and not entry['acl']['mode']&0o022
 for f in row.get('files',[]):files.append((row['name']+'/'+f['name']).lstrip('/'))
assert set(files)=={'usr/bin/rtp2httpd-graphite-candidate','usr/share/licenses/rtp2httpd-graphite-candidate/LICENSE'},files
for name in ['build/rtp2httpd','rtp2httpd-graphite-candidate.apk','source.tar.gz']:
 f=p/name;print(name,f.stat().st_size,hashlib.sha256(f.read_bytes()).hexdigest())
PY
