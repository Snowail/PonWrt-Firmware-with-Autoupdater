#!/usr/bin/env bash
# Only for explicitly provenance-verified standalone IB imports.
set -euo pipefail
ib=${1:?}; files=${2:?}; cfg=${3:?}; stage=${4:?}
apk="$ib/staging_dir/host/bin/apk"
test -x "$apk"; grep -Fxq CONFIG_IB_STANDALONE=y "$ib/.config"
grep -Fxq 'CONFIG_TARGET_ARCH_PACKAGES="aarch64_cortex-a53"' "$ib/.config" || grep -Fxq 'CONFIG_ARCH_PACKAGES="aarch64_cortex-a53"' "$ib/.config"
mkdir -p "$stage/feed" "$stage/keys" "$stage/base"
url=$(jq -er .base_url "$cfg")
printf '%s\n' "${LUCKY_APK_PUBLIC_KEY:?}" | openssl pkey -pubin -pubout > "$stage/keys/lucky.pem"
curl -fsSL --retry 3 "$url/packages.adb" -o "$stage/feed/packages.adb"
"$apk" --keys-dir "$stage/keys" verify "$stage/feed/packages.adb"
mkdir -p "$stage/root/etc/apk/keys" "$stage/root/etc/apk/repositories.d" "$stage/root/var/cache/apk"
cp "$stage/keys/lucky.pem" "$stage/root/etc/apk/keys/"
printf '%s\n' "$url/packages.adb" > "$stage/root/etc/apk/repositories.d/lucky.list"
client=("$apk" --root "$stage/root" --arch aarch64_cortex-a53)
"${client[@]}" add --initdb --usermode
fetched=0
for delay in 0 3 10 20; do
    sleep "$delay"
    rm -f "$stage/feed/"*.apk
    if "${client[@]}" update --force-refresh &&
       "${client[@]}" fetch --output "$stage/feed" lucky luci-app-lucky luci-i18n-lucky-zh-cn; then
        fetched=1; break
    fi
done
[[ "$fetched" == 1 ]]
test -f "$stage/feed/lucky-$(jq -er '.core+"-r"+(.package_release|tostring)' "$cfg").apk"
test -f "$stage/feed/luci-app-lucky-$(jq -er .luci "$cfg").apk"
for f in "$stage/feed"/*.apk; do "$apk" --keys-dir "$stage/keys" verify "$f"; done
[[ $(find "$stage/feed" -name '*.apk' | wc -l) == 3 ]]
base=("$ib/packages/"base-files-*.apk)
[[ ${#base[@]} == 1 && -f "${base[0]}" ]]
# Base files come from checksum-verified previous CI artifact, never a public
# unsigned download. Existing rootfs installation can still use its original index.
"$apk" --allow-untrusted extract --no-chown --destination "$stage/base" "${base[0]}"
old="$stage/base/etc/apk/repositories.d/distfeeds.list"
test -f "$old"
mkdir -p "$files/etc/apk/repositories.d"
python3 - "$old" "$files/etc/apk/repositories.d/distfeeds.list" <<'PY'
from pathlib import Path
import sys
original=Path(sys.argv[1]).read_text().splitlines(keepends=True)
wrong="https://downloads.immortalwrt.org/snapshots/packages/aarch64_cortex-a53/lucky/packages.adb"
import os
count=sum(line.strip()==wrong for line in original)
assert count==1 or (count==0 and os.environ.get("PONWRT_DAE_KERNEL_TEST")=="1")
Path(sys.argv[2]).write_text("".join(l for l in original if l.strip()!=wrong))
PY
# Reuse original kernel and all original base package files and index. Append
# a second repository to the host IB; keep its normal signature checking.
cp "$stage/keys/lucky.pem" "$ib/keys/ponwrt-lucky-v1.pem"
python3 - "$ib/Makefile" "$stage/feed/packages.adb" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text(); marker='--repository $(PACKAGE_DIR)/packages.adb'
assert s.count(marker)==1
p.write_text(s.replace(marker,marker+' --repository '+sys.argv[2]))
PY
# Print only three explicit versions for make PACKAGES.
for f in "$stage/feed/"*.apk; do
 "$apk" adbdump --format json "$f" | jq -er '.info|.name+"="+.version'
done > "$stage/pinned.txt"
