#!/usr/bin/env bash
set -euo pipefail
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
: "${PONWRT_SOC:?}" "${PONWRT_DEVICE:?}" "${PONWRT_PIN:?}"
BASE_DIR="${BASE_DIR:-$HOME/base}"
WORK_DIR="${WORK_DIR:-$HOME/imagebuilder-work}"
OUT_DIR="${OUT_DIR:-$HOME/out}"
[[ "$PONWRT_SOC" =~ ^an758[13]$ && "$PONWRT_DEVICE" =~ ^[a-z0-9][a-z0-9_-]+$ ]]
[[ "$PONWRT_PIN" =~ ^[0-9a-f]{40}$ ]]
[[ ! -e "$WORK_DIR" && ! -e "$OUT_DIR" ]]
(cd "$BASE_DIR" && sha256sum -c sha256sums)
python3 - "$BASE_DIR/base.json" "$PONWRT_SOC" "$PONWRT_DEVICE" "$PONWRT_PIN" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
assert data['soc'] == sys.argv[2] and data['commit'] == sys.argv[4]
assert sys.argv[3] in data['devices']
PY
mkdir -p "$WORK_DIR/ib" "$WORK_DIR/source/bin/targets/airoha/$PONWRT_SOC"
tar --zstd -xf "$BASE_DIR/imagebuilder.tar.zst" -C "$WORK_DIR/ib" --strip-components=1
cp -a "$BASE_DIR/files" "$WORK_DIR/source/files"
chmod +x "$WORK_DIR/source/files/etc/uci-defaults/"*
# Runtime files are assembled fresh so UI/backend changes can reuse the kernel base.
cp -a "$REPO_DIR/overlay/." "$WORK_DIR/source/files/"
bash "$REPO_DIR/tools/lucky/install.sh" install "$WORK_DIR/source/files"
cp "$REPO_DIR/tools/99-ponwrt-service-defaults" "$WORK_DIR/source/files/etc/uci-defaults/"
chmod +x "$WORK_DIR/source/files/etc/uci-defaults/"* "$WORK_DIR/source/files/usr/bin/ponwrt-update-check"
luci_pin="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["feeds"]["luci"]["commit"])' "$REPO_DIR/sources.lock.json")"
page="$WORK_DIR/source/files/www/luci-static/resources/view/system/flash.js"
header="$WORK_DIR/source/files/usr/share/ucode/luci/template/header.ut"
mkdir -p "$(dirname "$page")" "$(dirname "$header")"
curl -fsSL --retry 3 "https://raw.githubusercontent.com/immortalwrt/luci/$luci_pin/modules/luci-mod-system/htdocs/luci-static/resources/view/system/flash.js" -o "$page"
curl -fsSL --retry 3 "https://raw.githubusercontent.com/immortalwrt/luci/$luci_pin/modules/luci-base/ucode/template/header.ut" -o "$header"
python3 "$REPO_DIR/tools/patch-flash.py" "$page"
cat "$REPO_DIR/tools/ponwrt-banner.ut" >> "$header"
node --check "$page"
node "$REPO_DIR/tests/test-flash-page.js" "$page"
pkg_rel="www/luci-static/resources/view/package-manager.js"
pkg_page="$WORK_DIR/source/files/$pkg_rel"
mkdir -p "$(dirname "$pkg_page")"
curl -fsSL --retry 5 --retry-all-errors "https://raw.githubusercontent.com/immortalwrt/luci/$luci_pin/applications/luci-app-package-manager/htdocs/luci-static/resources/view/package-manager.js" -o "$pkg_page"
python3 "$REPO_DIR/tools/patch-package-manager.py" "$pkg_page"
node --check "$pkg_page"
node "$REPO_DIR/tests/test-package-manager-proxy.js" "$pkg_page"

# Patch only the interface status view (not netifd or kernel address assignment).
iface_rel="www/luci-static/resources/view/network/interfaces.js"
iface_page="$WORK_DIR/source/files/$iface_rel"
mkdir -p "$(dirname "$iface_page")"
curl -fsSL --retry 3 "https://raw.githubusercontent.com/immortalwrt/luci/$luci_pin/modules/luci-mod-network/htdocs/luci-static/resources/view/network/interfaces.js" -o "$iface_page"
patch --batch --forward --fuzz=0 "$iface_page" < "$REPO_DIR/tools/luci-unmanaged-addresses.patch"
node --check "$iface_page"
node "$REPO_DIR/tests/test-luci-unmanaged-addresses.js" "$iface_page"
VERSION="$WORK_DIR/source/files/etc/ponwrt-version"
printf 'commit=%s\ndevice=%s\ntarget=%s\nbuilt=%s\n' \
    "$PONWRT_PIN" "$PONWRT_DEVICE" "$PONWRT_SOC" "$(date -u +%Y%m%d-%H%M%S)" > "$VERSION"
python3 - "$BASE_DIR/base-profiles.json" "$VERSION" "${UPSTREAM_TIME:?}" <<'PY'
import json, sys
from datetime import datetime, timezone, timedelta
kernel = json.load(open(sys.argv[1]))['linux_kernel']['version']
stamp = datetime.fromisoformat(sys.argv[3].replace('Z', '+00:00'))
display = f"{kernel} / {stamp.astimezone(timezone(timedelta(hours=8))):%Y-%m-%d %H:%M:%S}"
with open(sys.argv[2], 'a') as stream:
    stream.write(f"kernel={kernel}\nupstream_time={sys.argv[3]}\ndisplay_version={display}\n")
PY
PACKAGES="$(python3 "$REPO_DIR/tools/imagebuilder-packages.py" "$WORK_DIR/ib" "$BASE_DIR/packages.txt" "$REPO_DIR/public-packages.txt")"
if [[ "${PONWRT_REUSE_LUCKY_BASE:-0}" == 1 ]]; then
    bash "$REPO_DIR/tools/lucky/reuse-base.sh" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$REPO_DIR/lucky-feed.json" "$WORK_DIR/lucky-reuse"
    # Replace bare package requests with exact new versions, not duplicates.
    for name in lucky luci-app-lucky luci-i18n-lucky-zh-cn; do
        version=$(grep -E "^$name=" "$WORK_DIR/lucky-reuse/pinned.txt")
        PACKAGES="$(printf '%s\n' $PACKAGES | awk -v n="$name" '$0!=n' | xargs)"
        PACKAGES+=" $version"
    done
fi
if [[ "${PONWRT_APK_PROXY_TEST_ASSEMBLY:-0}" == 1 ]]; then
    [[ "$PONWRT_DEVICE" == nokia_xg-040g-md-ubi && "$PONWRT_SOC" == an7581 && "${GITHUB_REF:-}" == refs/heads/apk-proxy-openclash-test ]]
    bash "$REPO_DIR/tools/apk-proxy/install-test-packages.sh" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$WORK_DIR/test-userspace" "${PROXY_TEST_PACKAGES:?}"
    PACKAGES="$(printf '%s\n' $PACKAGES | awk '$0!="apk-openssl"' | xargs)"
    PACKAGES+=" apk-openssl=3.0.5-r6 luci-app-openclash=0.48.002 bash ruby ruby-yaml unzip"
fi
# Apply the user-provided cache-busting fix only AFTER all overlay patches and
# test-only packages are staged. LuCI derives every module's ?v= from luci.js.
cache_manifest="$WORK_DIR/luci-resource-version.json"
cache_args=(--pin "$luci_pin" --lock "sources.lock.json=$REPO_DIR/sources.lock.json" --lock "lucky-feed.json=$REPO_DIR/lucky-feed.json")
if [[ "${PONWRT_APK_PROXY_TEST_ASSEMBLY:-0}" == 1 ]]; then
    cache_args+=(--lock "proxy-test-inputs.json=$REPO_DIR/tools/apk-proxy/test-inputs.json")
fi
python3 "$REPO_DIR/tools/luci-cache-version.py" generate "$WORK_DIR/source/files" "$cache_manifest" "${cache_args[@]}"
curl -fsSL --retry 5 --retry-all-errors "https://raw.githubusercontent.com/immortalwrt/luci/$luci_pin/modules/luci-base/htdocs/luci-static/resources/luci.js" -o "$WORK_DIR/luci-loader.js"
node "$REPO_DIR/tests/test-luci-cache-loader.js" "$WORK_DIR/luci-loader.js" "$header" "$cache_manifest"
make -C "$WORK_DIR/ib" image PROFILE="$PONWRT_DEVICE" PACKAGES="$PACKAGES" \
    FILES="$WORK_DIR/source/files" BIN_DIR="$WORK_DIR/source/bin/targets/airoha/$PONWRT_SOC" \
    CONFIG_TARGET_ROOTFS_INITRAMFS= ROOTFS_FILESYSTEM=squashfs ADD_LOCAL_KEY=1 \
    DISABLED_SERVICES="tailscale"
# Check the assembled rootfs too, including builds that reuse an older base.
mapfile -t keep_rules < <(find "$WORK_DIR/ib/build_dir" -path '*/root-*/lib/upgrade/keep.d/ponwrt-update' -type f)
[[ ${#keep_rules[@]} == 1 ]] || { echo 'Missing or ambiguous updater backup rules in rootfs'; exit 1; }
cmp "$REPO_DIR/overlay/lib/upgrade/keep.d/ponwrt-update" "${keep_rules[0]}"
rootfs="${keep_rules[0]%/lib/upgrade/keep.d/ponwrt-update}"
bash "$REPO_DIR/tools/lucky/install.sh" check "$rootfs"
cmp "$iface_page" "$rootfs/$iface_rel"
cmp "$pkg_page" "$rootfs/$pkg_rel"
cmp "$page" "$rootfs/www/luci-static/resources/view/system/flash.js"
cmp "$REPO_DIR/overlay/usr/libexec/ponwrt-package-restore" "$rootfs/usr/libexec/ponwrt-package-restore"
cmp "$REPO_DIR/overlay/etc/init.d/ponwrt-package-restore" "$rootfs/etc/init.d/ponwrt-package-restore"
test -x "$rootfs/usr/libexec/ponwrt-package-restore"
test -x "$rootfs/etc/init.d/ponwrt-package-restore"
test -L "$rootfs/etc/rc.d/S99ponwrt-package-restore"
test ! -e "$rootfs/etc/ponwrt-package-restore.state"
node "$REPO_DIR/tests/test-luci-unmanaged-addresses.js" "$rootfs/$iface_rel"
python3 "$REPO_DIR/tools/luci-cache-version.py" verify "$rootfs" "$cache_manifest" "${cache_args[@]}"
node "$REPO_DIR/tests/test-luci-cache-loader.js" "$WORK_DIR/luci-loader.js" "$rootfs/usr/share/ucode/luci/template/header.ut" "$cache_manifest"
python3 "$REPO_DIR/tools/collect-artifacts.py" imagebuilder "$WORK_DIR/source" "$OUT_DIR" "$PONWRT_SOC" "$PONWRT_DEVICE"
manifest=("$OUT_DIR"/*.manifest)
while IFS= read -r pkg || [[ -n "$pkg" ]]; do
    grep -q "^$pkg " "${manifest[0]}" || { echo "Missing package: $pkg"; exit 1; }
done < "$REPO_DIR/public-packages.txt"
for spec in "lucky $(jq -r '.core+"-r"+(.package_release|tostring)' "$REPO_DIR/lucky-feed.json")"             "luci-app-lucky $(jq -r .luci "$REPO_DIR/lucky-feed.json")"; do
    read -r name version <<< "$spec"
    grep -Fxq "$name - $version" "${manifest[0]}"
done
case "$PONWRT_DEVICE" in *hg5380a*|*hg5580a*) grep -q '^kmod-airoha-paged-bosa ' "${manifest[0]}";; esac
if [[ "$PONWRT_DEVICE" == nokia_xg-040g-md-ubi ]]; then
    image_bytes=$(stat -c %s "$OUT_DIR"/*-squashfs-sysupgrade.itb)
    (( image_bytes <= 192 * 1024 * 1024 ))
fi

if [[ "${PONWRT_APK_PROXY_TEST_ASSEMBLY:-0}" == 1 ]]; then
    grep -Fxq "apk-openssl - 3.0.5-r6" "${manifest[0]}"
    grep -Fxq "luci-app-openclash - 0.48.002" "${manifest[0]}"
    for p in bash ruby ruby-yaml unzip; do grep -q "^$p " "${manifest[0]}"; done
    grep -Eq "^[[:space:]]*option enable '0'" "$rootfs/etc/config/openclash"
    grep -Eq "^[[:space:]]*option auto_update '0'" "$rootfs/etc/config/openclash"
    cmp "$WORK_DIR/source/files/etc/init.d/openclash" "$rootfs/etc/init.d/openclash"
    cmp "$WORK_DIR/source/files/etc/uci-defaults/luci-openclash" "$rootfs/etc/uci-defaults/luci-openclash"
    cmp "$WORK_DIR/source/files/etc/openclash/core/clash_meta" "$rootfs/etc/openclash/core/clash_meta"
    test ! -e "$rootfs/etc/apk/keys/ponwrt-proxy-test.pem"
    printf '%s\n' "$rootfs" > "$WORK_DIR/test-rootfs-path"
    # This artifact is intentionally incapable of promotion by prepare-release.py.
    mv "$OUT_DIR/version.json" "$OUT_DIR/test-version.json"
    sed -i 's/  version.json$/  test-version.json/' "$OUT_DIR/sha256sums"
fi

# Assembly attestation also required when publishing prior artifacts.
cp "$cache_manifest" "$OUT_DIR/luci-resource-version.json"
cp "$rootfs/etc/apk/keys/ponwrt-lucky-v1.pem" "$OUT_DIR/lucky-public.pem"
cp "$REPO_DIR/lucky-feed.json" "$OUT_DIR/lucky-feed.json"
cp "$REPO_DIR/tools/luci-unmanaged-addresses.patch" "$OUT_DIR/luci-unmanaged-addresses.patch"
(cd "$OUT_DIR"; sha256sum lucky-feed.json lucky-public.pem luci-unmanaged-addresses.patch luci-resource-version.json >> sha256sums)
