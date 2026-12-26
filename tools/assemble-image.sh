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
# A previous, ABI-incompatible Image Builder must never silently supply DAE.
python3 "$REPO_DIR/tools/dae-kernel/prove-kernel.py" --verify-base "$BASE_DIR" "$PONWRT_SOC" "$PONWRT_PIN" "$REPO_DIR/tools/dae-kernel/config.fragment"
python3 - "$BASE_DIR/base.json" "$PONWRT_SOC" "$PONWRT_DEVICE" "$PONWRT_PIN" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
assert data['soc'] == sys.argv[2] and data['commit'] == sys.argv[4]
assert sys.argv[3] in data['devices']
PY
mkdir -p "$WORK_DIR/ib" "$WORK_DIR/source/bin/targets/airoha/$PONWRT_SOC"
tar --zstd -xf "$BASE_DIR/imagebuilder.tar.zst" -C "$WORK_DIR/ib" --strip-components=1
# New USB/mobile/printer modules need a matching new base, never mix old kmods.
python3 "$REPO_DIR/tools/local-services/verify-ib.py" "$WORK_DIR/ib"
cp -a "$BASE_DIR/files" "$WORK_DIR/source/files"
chmod +x "$WORK_DIR/source/files/etc/uci-defaults/"*
# Runtime files are assembled fresh so UI/backend changes can reuse the kernel base.
cp -a "$REPO_DIR/overlay/." "$WORK_DIR/source/files/"
# Replace legacy defaults embedded in older reusable base archives.
install -m 0755 "$REPO_DIR/tools/uci-defaults/"* "$WORK_DIR/source/files/etc/uci-defaults/"
bash "$REPO_DIR/tools/lucky/install.sh" install "$WORK_DIR/source/files"
cp "$REPO_DIR/tools/99-ponwrt-service-defaults" "$WORK_DIR/source/files/etc/uci-defaults/"
chmod +x "$WORK_DIR/source/files/etc/uci-defaults/"* "$WORK_DIR/source/files/usr/bin/ponwrt-update-check"
bash "$REPO_DIR/tests/test-fetch-pinned-github.sh"
luci_pin="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["feeds"]["luci"]["commit"])' "$REPO_DIR/sources.lock.json")"
page="$WORK_DIR/source/files/www/luci-static/resources/view/system/flash.js"
header="$WORK_DIR/source/files/usr/share/ucode/luci/template/header.ut"
mkdir -p "$(dirname "$page")" "$(dirname "$header")"
bash "$REPO_DIR/tools/fetch-pinned-github.sh" immortalwrt/luci "$luci_pin" "modules/luci-mod-system/htdocs/luci-static/resources/view/system/flash.js" "$page"
bash "$REPO_DIR/tools/fetch-pinned-github.sh" immortalwrt/luci "$luci_pin" "modules/luci-base/ucode/template/header.ut" "$header"
python3 "$REPO_DIR/tools/patch-flash.py" "$page"
cat "$REPO_DIR/tools/ponwrt-banner.ut" >> "$header"
node --check "$page"
node "$REPO_DIR/tests/test-flash-page.js" "$page"
pkg_rel="www/luci-static/resources/view/package-manager.js"
pkg_page="$WORK_DIR/source/files/$pkg_rel"
mkdir -p "$(dirname "$pkg_page")"
bash "$REPO_DIR/tools/fetch-pinned-github.sh" immortalwrt/luci "$luci_pin" "applications/luci-app-package-manager/htdocs/luci-static/resources/view/package-manager.js" "$pkg_page"
python3 "$REPO_DIR/tools/patch-package-manager.py" "$pkg_page"
node --check "$pkg_page"
node "$REPO_DIR/tests/test-package-manager-proxy.js" "$pkg_page"

# Patch only the interface status view (not netifd or kernel address assignment).
iface_rel="www/luci-static/resources/view/network/interfaces.js"
iface_page="$WORK_DIR/source/files/$iface_rel"
mkdir -p "$(dirname "$iface_page")"
bash "$REPO_DIR/tools/fetch-pinned-github.sh" immortalwrt/luci "$luci_pin" "modules/luci-mod-network/htdocs/luci-static/resources/view/network/interfaces.js" "$iface_page"
patch --batch --forward --fuzz=0 "$iface_page" < "$REPO_DIR/tools/luci-unmanaged-addresses.patch"
node --check "$iface_page"
node "$REPO_DIR/tests/test-luci-unmanaged-addresses.js" "$iface_page"
# Fail fast on the four public upstream overlay resources before building.
for public in "$page" "$pkg_page" "$iface_page" "$header"; do
    [[ $(stat -c %a "$public") == 644 ]] || { echo "Unexpected public LuCI resource mode: $public"; exit 1; }
done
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
# The independent signed Lucky feed/public key is retained by install.sh,
# but no Lucky APK or private test patch is staged in this core candidate.
proxy_enabled=0
core_mode=dae
if [[ "${PONWRT_APK_PROXY_TEST_ASSEMBLY:-0}" == 1 ]]; then
    [[ "$PONWRT_DEVICE" == nokia_xg-040g-md-ubi && "$PONWRT_SOC" == an7581 && "${GITHUB_REF:-}" == refs/heads/apk-proxy-openclash-test ]]
    proxy_enabled=1
    core_mode=bundle
    incoming="${PROXY_TEST_PACKAGES:?}"
elif [[ "${PONWRT_APK_PROXY_ASSEMBLY:-0}" == 1 ]]; then
    if [[ "${PONWRT_LUCKY_IPTV_TEST:-0}" == 1 ]]; then
        [[ "${GITHUB_REF:-}" == refs/heads/lucky-iptv-dae-test || ( "${GITHUB_REF:-}" == refs/heads/dae-kernel-support-test && "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 ) || ( "${GITHUB_REF:-}" == refs/heads/dae-core-preinstall-test && "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 ) || ( "${GITHUB_REF:-}" == refs/heads/ponwrt-core-feature-integration-test && "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 ) ]]
    else
        [[ "${GITHUB_REF:-}" == refs/heads/main ]]
    fi
    proxy_enabled=1
    incoming="${PROXY_PACKAGES:--}"
    if [[ "$incoming" != "-" ]]; then
        [[ "$PONWRT_PIN" == "$(jq -er .abi_pin "$REPO_DIR/tools/apk-proxy/test-inputs.json")" ]]
    fi
fi
if [[ "$proxy_enabled" == 1 ]]; then
    bash "$REPO_DIR/tools/apk-proxy/install-packages.sh" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$WORK_DIR/proxy-userspace" "$incoming" "$core_mode"
    if [[ "$core_mode" == dae ]]; then
        PACKAGES="$(printf '%s\n' $PACKAGES | awk '$0!="apk-openssl" && $0!="dae" && $0!="luci-app-dae" && $0!="luci-lib-daeuniverse" && $0!="luci-i18n-daeuniverse-zh-cn" && $0!="v2ray-geoip" && $0!="v2ray-geosite" && $0!="coreutils" && $0!="coreutils-timeout" && $0!="flock"' | xargs)"
        PACKAGES+=" apk-openssl=3.0.5-r6 $(xargs < "$WORK_DIR/proxy-userspace/dae/pins.txt") $(xargs < "$WORK_DIR/proxy-userspace/light/pins.txt")"
    else
        PACKAGES="$(printf '%s\n' $PACKAGES | awk '$0!="apk-openssl" && $0!="bash" && $0!="ruby" && $0!="ruby-yaml" && $0!="unzip"' | xargs)"
        PACKAGES+=" apk-openssl=3.0.5-r6 luci-app-openclash=0.48.002 bash ruby ruby-yaml unzip"
    fi
    if [[ "${PONWRT_LUCKY_IPTV_TEST:-0}" == 1 ]]; then
        libver=$(jq -er .required_base_openssl "$REPO_DIR/tools/iptv/inputs.json")
        test -f "$WORK_DIR/ib/packages/libopenssl3-$libver.apk"
        # Existing kernel and OpenSSL library are reused, never replaced by the extra CLI.
        PACKAGES+=" $(jq -er '.packages[]|.name+"="+.version' "$REPO_DIR/tools/iptv/inputs.json" | xargs)"
    fi
    if [[ "${PONWRT_APK_PROXY_ASSEMBLY:-0}" == 1 ]]; then
        PACKAGES+=" luci-app-airoha-npu=$(jq -er .version "$REPO_DIR/tools/npu/inputs.json")"
    fi
fi
if [[ "$proxy_enabled" == 1 && "$core_mode" == dae ]]; then
    python3 "$REPO_DIR/tools/remote-access/stage.py" "$WORK_DIR/ib/staging_dir/host/bin/apk" "$WORK_DIR/ib/packages" "$WORK_DIR/source/files" "$luci_pin"
    # The native ZeroTier LuCI package owns the rewritten menu. Keep its
    # exact reviewed UI version pinned; the ZeroTier daemon remains separate.
    PACKAGES="$(printf '%s\n' $PACKAGES | awk '$0!="luci-app-zerotier"' | xargs)"
    PACKAGES+=" luci-app-zerotier=$(jq -er .zerotier_package.version "$REPO_DIR/tools/remote-access/inputs.json")"
fi
# Source-pinned stock system/printer pages: NTP remains within system.js.
bash "$REPO_DIR/tools/local-services/stage.sh" "$WORK_DIR/source/files" "$luci_pin"
# Menu-only integration from exact reviewed native payloads.
python3 "$REPO_DIR/tools/menu-layout/stage.py" "$WORK_DIR/ib/staging_dir/host/bin/apk" "$WORK_DIR/ib/packages" "$WORK_DIR/source/files" "$WORK_DIR/proxy-userspace/feed"
PACKAGES="$(printf '%s\n' $PACKAGES | awk '$0!="luci-app-pon" && $0!="luci-app-udpxy" && $0!~/^luci-app-pon=/ && $0!~/^luci-app-udpxy=/' | xargs)"
PACKAGES+=" $(jq -er '.packages|to_entries[]|.key+"="+.value.version' "$REPO_DIR/tools/menu-layout/inputs.json" | xargs)"
# Apply the user-provided cache-busting fix only AFTER all overlay patches and
# test-only packages are staged. LuCI derives every module's ?v= from luci.js.
cache_manifest="$WORK_DIR/luci-resource-version.json"
cache_args=(--lock "local-services-packages=$REPO_DIR/tools/local-services/packages.txt" --lock "local-services-kernel=$REPO_DIR/tools/local-services/kernel-packages.fragment" --lock "local-services-patch=$REPO_DIR/tools/local-services/patch-views.py" --pin "$luci_pin" --lock "sources.lock.json=$REPO_DIR/sources.lock.json" --lock "lucky-feed.json=$REPO_DIR/lucky-feed.json" --lock "public-source-fetch=$REPO_DIR/tools/fetch-pinned-github.sh")
for f in inputs.json layout.py stage.py; do cache_args+=(--lock "menu-layout-$f=$REPO_DIR/tools/menu-layout/$f"); done
if [[ "${PONWRT_LUCKY_IPTV_TEST:-0}" == 1 ]]; then
    cache_args+=(--lock "iptv-inputs.json=$REPO_DIR/tools/iptv/inputs.json")
    # Lucky optional package fixture is tested separately, not installed here.
fi
if [[ "$proxy_enabled" == 1 ]]; then
    cache_args+=(--lock "proxy-inputs.json=$REPO_DIR/tools/apk-proxy/test-inputs.json")
    if [[ "$core_mode" == dae ]]; then
        for f in inputs.json stage.py routes.py; do cache_args+=(--lock "remote-access-$f=$REPO_DIR/tools/remote-access/$f"); done
        for f in inputs.json stage.py harden.py immortalwrt-snapshots.pem; do cache_args+=(--lock "light-$f=$REPO_DIR/tools/light-services/$f"); done
        for f in inputs.json stage.py config.dae daeuniverse.pem openwrt-25.12.pem; do
            cache_args+=(--lock "dae-$f=$REPO_DIR/tools/dae-preinstall/$f")
        done
    fi
fi
if [[ "${PONWRT_APK_PROXY_ASSEMBLY:-0}" == 1 ]]; then
    for f in inputs.json prepare.py safe-controls.patch advanced.sh stress.sh stress-integrate.py stress-view.js zh_Hans.po package.sh; do
        cache_args+=(--lock "npu-$f=$REPO_DIR/tools/npu/$f")
    done
fi
# IPTV UI is a package rather than an overlay. Bind every reviewed source
# byte to the same cache generation, so edited JS/translation/backend never
# shares stale LuCI resource URLs with an older build.
while IFS= read -r f; do
    rel="${f#"$REPO_DIR/package/ponwrt-iptv-ui/"}"
    cache_args+=(--lock "iptv-ui-${rel//\//_}=$f")
done < <(find "$REPO_DIR/package/ponwrt-iptv-ui" -type f ! -path '*/tests/*' | LC_ALL=C sort)
python3 "$REPO_DIR/tools/luci-cache-version.py" generate "$WORK_DIR/source/files" "$cache_manifest" "${cache_args[@]}"
bash "$REPO_DIR/tools/fetch-pinned-github.sh" immortalwrt/luci "$luci_pin" "modules/luci-base/htdocs/luci-static/resources/luci.js" "$WORK_DIR/luci-loader.js"
node "$REPO_DIR/tests/test-luci-cache-loader.js" "$WORK_DIR/luci-loader.js" "$header" "$cache_manifest"
# Do not expose the read-only API credential to package install scripts.
unset GH_TOKEN GITHUB_TOKEN
disabled_services="tailscale ddns"
# DAE upstream boot guard reads enabled=0; retain boot link so future
# explicit enablement works without UCI scripts touching network on fresh boot.
if [[ "${PONWRT_LUCKY_IPTV_TEST:-0}" == 1 ]]; then disabled_services+=" igmpproxy udpxy"; fi
make -C "$WORK_DIR/ib" image PROFILE="$PONWRT_DEVICE" PACKAGES="$PACKAGES" \
    FILES="$WORK_DIR/source/files" BIN_DIR="$WORK_DIR/source/bin/targets/airoha/$PONWRT_SOC" \
    CONFIG_TARGET_ROOTFS_INITRAMFS= ROOTFS_FILESYSTEM=squashfs ADD_LOCAL_KEY=1 \
    DISABLED_SERVICES="$disabled_services"
# Check the assembled rootfs too, including builds that reuse an older base.
mapfile -t keep_rules < <(find "$WORK_DIR/ib/build_dir" -path '*/root-*/lib/upgrade/keep.d/ponwrt-update' -type f)
[[ ${#keep_rules[@]} == 1 ]] || { echo 'Missing or ambiguous updater backup rules in rootfs'; exit 1; }
cmp "$REPO_DIR/overlay/lib/upgrade/keep.d/ponwrt-update" "${keep_rules[0]}"
rootfs="${keep_rules[0]%/lib/upgrade/keep.d/ponwrt-update}"
for script in "$REPO_DIR/tools/uci-defaults/"*; do
    cmp "$script" "$rootfs/etc/uci-defaults/${script##*/}"
    [[ $(stat -c %a "$rootfs/etc/uci-defaults/${script##*/}") == 755 ]]
done
bash "$REPO_DIR/tools/lucky/install.sh" check "$rootfs"
cmp "$iface_page" "$rootfs/$iface_rel"
cmp "$pkg_page" "$rootfs/$pkg_rel"
cmp "$page" "$rootfs/www/luci-static/resources/view/system/flash.js"
for rel in usr/sbin/ponwrt-uboot usr/share/ponwrt/uboot/trust.conf usr/share/ponwrt/uboot/verify-fip.lua; do
    cmp "$REPO_DIR/overlay/$rel" "$rootfs/$rel"
done
test -x "$rootfs/usr/sbin/ponwrt-uboot"
sh -n "$rootfs/usr/sbin/ponwrt-uboot"
cmp "$REPO_DIR/overlay/usr/libexec/ponwrt-package-restore" "$rootfs/usr/libexec/ponwrt-package-restore"
cmp "$REPO_DIR/overlay/etc/init.d/ponwrt-package-restore" "$rootfs/etc/init.d/ponwrt-package-restore"
test -x "$rootfs/usr/libexec/ponwrt-package-restore"
test -x "$rootfs/etc/init.d/ponwrt-package-restore"
test -L "$rootfs/etc/rc.d/S99ponwrt-package-restore"
test ! -e "$rootfs/etc/ponwrt-package-restore.state"
node "$REPO_DIR/tests/test-luci-unmanaged-addresses.js" "$rootfs/$iface_rel"
iptv_pkg="$REPO_DIR/package/ponwrt-iptv-ui"
cmp "$iptv_pkg/htdocs/luci-static/resources/view/iptv/config.js" "$rootfs/www/luci-static/resources/view/iptv/config.js"
[[ $(stat -c %a "$rootfs/www/luci-static/resources/view/iptv/config.js") == 644 ]]
for rel in usr/libexec/rpcd/ponwrt.iptv usr/libexec/ponwrt-iptv-private usr/libexec/ponwrt-iptv-manager.lua etc/init.d/ponwrt-iptv-recovery; do
    cmp "$iptv_pkg/root/$rel" "$rootfs/$rel"
    [[ $(stat -c %a "$rootfs/$rel") == 755 ]]
done
for rel in usr/lib/lua/luci/ponwrt_iptv_plan.lua usr/lib/lua/luci/ponwrt_iptv_txn.lua usr/share/rpcd/acl.d/luci-app-ponwrt-iptv.json usr/share/luci/menu.d/luci-app-ponwrt-iptv.json; do
    cmp "$iptv_pkg/root/$rel" "$rootfs/$rel"
    [[ $(stat -c %a "$rootfs/$rel") == 644 ]]
done
! test -e "$rootfs/etc/ponwrt-iptv-manager/pending.json"
! test -e "$rootfs/etc/ponwrt-iptv.nft"
python3 "$REPO_DIR/tools/luci-cache-version.py" verify "$rootfs" "$cache_manifest" "${cache_args[@]}"
node "$REPO_DIR/tests/test-luci-cache-loader.js" "$WORK_DIR/luci-loader.js" "$rootfs/usr/share/ucode/luci/template/header.ut" "$cache_manifest"
python3 "$REPO_DIR/tools/collect-artifacts.py" imagebuilder "$WORK_DIR/source" "$OUT_DIR" "$PONWRT_SOC" "$PONWRT_DEVICE"
manifest=("$OUT_DIR"/*.manifest)
while IFS= read -r pkg || [[ -n "$pkg" ]]; do
    grep -q "^$pkg " "${manifest[0]}" || { echo "Missing package: $pkg"; exit 1; }
done < "$REPO_DIR/public-packages.txt"
python3 "$REPO_DIR/tools/light-services/verify-root.py" "$rootfs" "${manifest[0]}"
python3 "$REPO_DIR/tools/remote-access/verify.py" "$rootfs" "${manifest[0]}"
python3 "$REPO_DIR/tools/menu-layout/verify.py" "$rootfs" "${manifest[0]}"
# Guide may only persist its own marker after boot; no marker is baked in.
for rel in etc/uci-defaults/94-ponwrt-first-setup usr/libexec/rpcd/ponwrt.setup; do
    cmp "$REPO_DIR/overlay/$rel" "$rootfs/$rel"
    [[ $(stat -c %a "$rootfs/$rel") == 755 ]]
done
for rel in lib/upgrade/keep.d/ponwrt-first-setup usr/share/rpcd/acl.d/luci-app-ponwrt-setup.json www/luci-static/resources/ponwrt/setup-notice.js www/luci-static/resources/view/system/ponwrt-setup.js; do
    cmp "$REPO_DIR/overlay/$rel" "$rootfs/$rel"
    [[ $(stat -c %a "$rootfs/$rel") == 644 ]]
done
[[ ! -e "$rootfs/etc/ponwrt-setup.state" && ! -L "$rootfs/etc/ponwrt-setup.state" ]]
case "$PONWRT_DEVICE" in *hg5380a*|*hg5580a*) grep -q '^kmod-airoha-paged-bosa ' "${manifest[0]}";; esac
if [[ "$PONWRT_DEVICE" == nokia_xg-040g-md-ubi ]]; then
    image_bytes=$(stat -c %s "$OUT_DIR"/*-squashfs-sysupgrade.itb)
    (( image_bytes <= 192 * 1024 * 1024 ))
fi

if [[ "$proxy_enabled" == 1 ]]; then
    grep -Fxq "apk-openssl - 3.0.5-r6" "${manifest[0]}"
    if [[ "$core_mode" == dae ]]; then
        python3 "$REPO_DIR/tools/dae-preinstall/verify-root.py" "$rootfs" "${manifest[0]}"
    else
    grep -Fxq "luci-app-openclash - 0.48.002" "${manifest[0]}"
    for p in bash ruby ruby-yaml unzip; do grep -q "^$p " "${manifest[0]}"; done
    grep -Eq "^[[:space:]]*option enable '0'" "$rootfs/etc/config/openclash"
    grep -Eq "^[[:space:]]*option auto_update '0'" "$rootfs/etc/config/openclash"
    cmp "$WORK_DIR/source/files/etc/init.d/openclash" "$rootfs/etc/init.d/openclash"
    cmp "$WORK_DIR/source/files/etc/uci-defaults/luci-openclash" "$rootfs/etc/uci-defaults/luci-openclash"
    cmp "$WORK_DIR/source/files/etc/openclash/core/clash_meta" "$rootfs/etc/openclash/core/clash_meta"
    fi
    test ! -e "$rootfs/etc/apk/keys/ponwrt-proxy-test.pem"
    test ! -e "$rootfs/etc/apk/keys/ponwrt-proxy-assembly.pem"
    ! grep -R -E 'proxy-userspace|proxy-assembly|test-userspace' "$rootfs/etc/apk/repositories.d"
    printf '%s\n' "$rootfs" > "$WORK_DIR/test-rootfs-path"
    if [[ "${PONWRT_APK_PROXY_TEST_ASSEMBLY:-0}" == 1 ]]; then
        # Test artifact is deliberately incapable of promotion.
        mv "$OUT_DIR/version.json" "$OUT_DIR/test-version.json"
        sed -i 's/  version.json$/  test-version.json/' "$OUT_DIR/sha256sums"
    else
        grep -Fxq "luci-app-airoha-npu - $(jq -er .version "$REPO_DIR/tools/npu/inputs.json")" "${manifest[0]}"
        ! grep -Eq '^(nlbwmon|luci-app-nlbwmon|luci-i18n-nlbwmon-[^ ]+) ' "${manifest[0]}"
        for rel in www/luci-static/resources/view/airoha_npu/status.js usr/libexec/rpcd/luci.airoha_npu usr/share/luci/menu.d/luci-app-airoha-npu.json usr/share/rpcd/acl.d/luci-app-airoha-npu.json usr/lib/lua/luci/i18n/airoha-npu.zh-cn.lmo; do
            cmp "$WORK_DIR/source/files/$rel" "$rootfs/$rel"
        done
        test -x "$rootfs/usr/libexec/rpcd/luci.airoha_npu"
        [[ $(stat -c %a "$rootfs/usr/libexec/rpcd/luci.airoha_npu") == 755 ]]
        for rel in www/luci-static/resources/view/airoha_npu/status.js usr/share/luci/menu.d/luci-app-airoha-npu.json usr/share/rpcd/acl.d/luci-app-airoha-npu.json usr/lib/lua/luci/i18n/airoha-npu.zh-cn.lmo; do
            [[ $(stat -c %a "$rootfs/$rel") == 644 ]]
        done
        ! test -e "$rootfs/etc/init.d/airoha-npu"
        ! test -e "$rootfs/etc/uci-defaults/90-airoha-npu"
        python3 "$REPO_DIR/tools/apk-proxy/capacity-check.py" "$REPO_DIR/tools/apk-proxy/capacity-policy.json" "$PONWRT_DEVICE" "$OUT_DIR" "$OUT_DIR/capacity.json"
        (cd "$OUT_DIR"; sha256sum capacity.json >> sha256sums)
    fi
fi

# Assembly attestation also required when publishing prior artifacts.
cp "$cache_manifest" "$OUT_DIR/luci-resource-version.json"
cp "$rootfs/etc/apk/keys/ponwrt-lucky-v1.pem" "$OUT_DIR/lucky-public.pem"
cp "$REPO_DIR/lucky-feed.json" "$OUT_DIR/lucky-feed.json"
cp "$REPO_DIR/tools/luci-unmanaged-addresses.patch" "$OUT_DIR/luci-unmanaged-addresses.patch"
(cd "$OUT_DIR"; sha256sum lucky-feed.json lucky-public.pem luci-unmanaged-addresses.patch luci-resource-version.json >> sha256sums)
