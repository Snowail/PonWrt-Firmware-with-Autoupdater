#!/usr/bin/env bash
set -euo pipefail
unset PONWRT_NATIVE_COMPONENT_RECEIPT PONWRT_NATIVE_FIREWALL4_RECEIPT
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
# Dual-mode V5 is an SMB kernel candidate: fail closed before package stage
# unless the separately verified new kernel-base lock matches all actual bytes.
if [[ "${PONWRT_DUAL_UI:-0}" == 1 ]]; then
    python3 "$REPO_DIR/tools/ksmbd-kernel/verify-reviewed.py" "$BASE_DIR" "$REPO_DIR/tools/ksmbd-kernel/reviewed-base.json"
fi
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
first_party="${PONWRT_FIRST_PARTY_UI:-0}"
dual="${PONWRT_DUAL_UI:-0}"
[[ "$dual" =~ ^[01]$ && "$first_party" =~ ^[01]$ && ! ( "$dual" == 1 && "$first_party" == 1 ) ]]
if [[ "$dual" == 1 ]]; then
    [[ "${GITHUB_REF:-}" == refs/heads/ponwrt-v55-graphite-test && "$PONWRT_DEVICE" == nokia_xg-040g-md-ubi && "$PONWRT_SOC" == an7581 && "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 && "${PONWRT_APK_PROXY_ASSEMBLY:-0}" == 1 && "${PONWRT_LUCKY_IPTV_TEST:-0}" == 1 ]]
fi
if [[ "$first_party" == 1 || "$dual" == 1 ]]; then
    # This integration is exclusively for the requested Nokia MD test branch.
    [[ "$dual" == 1 || ( "${GITHUB_REF:-}" == refs/heads/ponwrt-v2-native-ui-test && "$PONWRT_DEVICE" == nokia_xg-040g-md-ubi && "$PONWRT_SOC" == an7581 && "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 ) ]]
    rm -f "$WORK_DIR/source/files/etc/uci-defaults/30_luci-theme-argon" "$WORK_DIR/source/files/etc/uci-defaults/30_luci-theme-aurora"
    sed -i 's|/luci-static/aurora|/luci-static/ponwrt|' "$WORK_DIR/source/files/etc/uci-defaults/90-ponwrt-theme-lang"
fi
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
native_menu="$WORK_DIR/source/files/usr/share/luci/menu.d/luci-base.json"
mkdir -p "$(dirname "$native_menu")"
bash "$REPO_DIR/tools/fetch-pinned-github.sh" immortalwrt/luci "$luci_pin" "modules/luci-base/root/usr/share/luci/menu.d/luci-base.json" "$native_menu"
python3 "$REPO_DIR/tools/graphite/patch-native.py" "$native_menu" "$pkg_page"
if [[ "$first_party" == 1 || "$dual" == 1 ]]; then
    dispatcher="$WORK_DIR/source/files/usr/share/ucode/luci/dispatcher.uc"
    mkdir -p "$(dirname "$dispatcher")"
    bash "$REPO_DIR/tools/fetch-pinned-github.sh" immortalwrt/luci "$luci_pin" "modules/luci-base/ucode/dispatcher.uc" "$dispatcher"
    python3 "$REPO_DIR/tools/graphite/patch-dispatcher.py" "$dispatcher"
fi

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
python3 - "$BASE_DIR/base-profiles.json" "$VERSION" "${UPSTREAM_TIME:?}" "$dual" "$REPO_DIR/GRAPHITE_VERSION" <<'PY'
import json, sys
from datetime import datetime, timezone, timedelta
kernel = json.load(open(sys.argv[1]))['linux_kernel']['version']
stamp = datetime.fromisoformat(sys.argv[3].replace('Z', '+00:00'))
display = f"{kernel} / {stamp.astimezone(timezone(timedelta(hours=8))):%Y-%m-%d %H:%M:%S}"
graphite = None
if sys.argv[4] == "1":
    import re
    from pathlib import Path
    graphite = Path(sys.argv[5]).read_text().strip()
    assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", graphite)
    display = f"Graphite {graphite} / {display}"
with open(sys.argv[2], 'a') as stream:
    stream.write(f"kernel={kernel}\nupstream_time={sys.argv[3]}\ndisplay_version={display}\n")
    if graphite:
        stream.write(f"graphite_version={graphite}\n")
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
        [[ "$dual" == 1 || "${GITHUB_REF:-}" == refs/heads/lucky-iptv-dae-test || ( "${GITHUB_REF:-}" == refs/heads/dae-kernel-support-test && "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 ) || ( "${GITHUB_REF:-}" == refs/heads/dae-core-preinstall-test && "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 ) || ( "${GITHUB_REF:-}" == refs/heads/ponwrt-core-feature-integration-test && "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 ) || ( "${GITHUB_REF:-}" == refs/heads/ponwrt-v2-native-ui-test && "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 && "$PONWRT_DEVICE" == nokia_xg-040g-md-ubi && "$PONWRT_SOC" == an7581 ) ]]
    else
        [[ "${GITHUB_REF:-}" == refs/heads/main ]]
    fi
    proxy_enabled=1
    incoming="${PROXY_PACKAGES:--}"
    if [[ "$incoming" != "-" ]]; then
        [[ "$PONWRT_PIN" == "$(jq -er .abi_pin "$REPO_DIR/tools/apk-proxy/test-inputs.json")" ]]
    fi
fi
if [[ -n "${PONWRT_NATIVE_FIREWALL4_BUNDLE:-}" ]]; then
    [[ "$proxy_enabled" == 1 && "$dual" == 1 ]]
fi
if [[ "$proxy_enabled" == 1 ]]; then
    bash "$REPO_DIR/tools/apk-proxy/install-packages.sh" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$WORK_DIR/proxy-userspace" "$incoming" "$core_mode"
    if [[ -f "$BASE_DIR/native-components.json" || -n "${PONWRT_NATIVE_COMPONENT_BUNDLE:-}" || "$dual" == 1 ]]; then
        native_bundle_args=()
        if [[ -n "${PONWRT_NATIVE_COMPONENT_BUNDLE:-}" ]]; then
            native_bundle_args=(--bundle "$PONWRT_NATIVE_COMPONENT_BUNDLE" --bundle-sha "${PONWRT_NATIVE_COMPONENT_BUNDLE_SHA256:?}")
        fi
        export PONWRT_NATIVE_COMPONENT_RECEIPT="$WORK_DIR/proxy-userspace/native-components.json"
        python3 "$REPO_DIR/tools/release-v1/native-components/provenance.py" stage "$BASE_DIR" "$WORK_DIR/ib" "$WORK_DIR/proxy-userspace/feed" "$PONWRT_NATIVE_COMPONENT_RECEIPT" "$PONWRT_SOC" "${native_bundle_args[@]}"
        PACKAGES="$(printf '%s\n' $PACKAGES | awk '$0!~/^(airoha-pond|luci-app-pon|luci-i18n-pon-zh-cn|omcproxy|ponwrt-vlan-probe)(=|$)/' | xargs)"
        PACKAGES+=" $(cat "${PONWRT_NATIVE_COMPONENT_RECEIPT%.json}.pins")"
    fi
    if [[ -n "${PONWRT_NATIVE_FIREWALL4_BUNDLE:-}" ]]; then
        export PONWRT_NATIVE_FIREWALL4_RECEIPT="$WORK_DIR/proxy-userspace/firewall4.json"
        python3 "$REPO_DIR/tools/release-v1/native/firewall4/package.py" stage "$WORK_DIR/ib" "$PONWRT_NATIVE_FIREWALL4_BUNDLE" "$PONWRT_NATIVE_FIREWALL4_RECEIPT" "${PONWRT_NATIVE_FIREWALL4_BUNDLE_SHA256:?}" "$WORK_DIR/proxy-userspace/feed"
        PACKAGES="$(printf '%s\n' $PACKAGES | awk '$0!~/^firewall4(=|$)/' | xargs)"
        PACKAGES+=" $(cat "${PONWRT_NATIVE_FIREWALL4_RECEIPT%.json}.pins")"
    fi
    if [[ "${PONWRT_APK_PROXY_ASSEMBLY:-0}" == 1 ]]; then
        PACKAGES="$(printf '%s\n' $PACKAGES | awk '$0!~/^luci-app-ponwrt-iptv(=|$)/ && $0!~/^luci-i18n-ponwrt-iptv-zh-cn(=|$)/' | xargs)"
        PACKAGES+=" $(xargs < "$WORK_DIR/proxy-userspace/iptv-ui/pins.txt")"
    fi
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
    native_args=(); [[ "$dual" == 0 ]] || native_args=(--native)
    python3 "$REPO_DIR/tools/remote-access/stage.py" "$WORK_DIR/ib/staging_dir/host/bin/apk" "$WORK_DIR/ib/packages" "$WORK_DIR/source/files" "$luci_pin" "${native_args[@]}"
    # The native ZeroTier LuCI package owns the rewritten menu. Keep its
    # exact reviewed UI version pinned; the ZeroTier daemon remains separate.
    PACKAGES="$(printf '%s\n' $PACKAGES | awk '$0!="luci-app-zerotier"' | xargs)"
    PACKAGES+=" luci-app-zerotier=$(jq -er .zerotier_package.version "$REPO_DIR/tools/remote-access/inputs.json")"
fi
# Source-pinned stock system/printer pages: NTP remains within system.js.
bash "$REPO_DIR/tools/local-services/stage.sh" "$WORK_DIR/source/files" "$luci_pin"
# Menu-only integration from exact reviewed native payloads.
native_args=(); [[ "$dual" == 0 ]] || native_args=(--native)
python3 "$REPO_DIR/tools/menu-layout/stage.py" "$WORK_DIR/ib/staging_dir/host/bin/apk" "$WORK_DIR/ib/packages" "$WORK_DIR/source/files" "$WORK_DIR/proxy-userspace/feed" "${native_args[@]}"
# Replace old unsafe calibration UI only after exact package menus are staged.
python3 "$REPO_DIR/tools/pon-calibration/stage-ui.py" "$WORK_DIR/ib/staging_dir/host/bin/apk" "$WORK_DIR/ib/packages" "$WORK_DIR/source/files" "$WORK_DIR/proxy-userspace/feed"

PACKAGES="$(printf '%s\n' $PACKAGES | awk '$0!="luci-app-pon" && $0!="luci-app-udpxy" && $0!~/^luci-app-pon=/ && $0!~/^luci-app-udpxy=/' | xargs)"
if [[ -n "${PONWRT_NATIVE_COMPONENT_RECEIPT:-}" ]]; then
    PACKAGES+=" $(jq -er '.packages|to_entries[]|select(.key!="luci-app-pon")|.key+"="+.value.version' "$REPO_DIR/tools/menu-layout/inputs.json" | xargs)"
    PACKAGES+=" luci-app-pon=$(jq -er '.packages["luci-app-pon"].version' "$PONWRT_NATIVE_COMPONENT_RECEIPT")"
else
    PACKAGES+=" $(jq -er '.packages|to_entries[]|.key+"="+.value.version' "$REPO_DIR/tools/menu-layout/inputs.json" | xargs)"
fi
if [[ "$dual" == 1 ]]; then
    [[ "$proxy_enabled" == 1 && "$core_mode" == dae ]]
    feed="$WORK_DIR/proxy-userspace/feed"
    module_root="$WORK_DIR/first-party"
    mkdir -p "$module_root"
    python3 "$REPO_DIR/tools/rtp2httpd-candidate/stage.py" "$WORK_DIR/ib" "$feed" "$WORK_DIR/proxy-userspace/rtp2httpd"
    PACKAGES="$(printf '%s\n' $PACKAGES | awk '$0!~/^(udpxy|luci-app-udpxy|luci-i18n-udpxy-zh-cn)(=|$)/' | xargs)"
    PACKAGES+=" -udpxy -luci-app-udpxy -luci-i18n-udpxy-zh-cn $(cat "$WORK_DIR/proxy-userspace/rtp2httpd/pin.txt")"
    rm -f "$WORK_DIR/source/files/usr/share/luci/menu.d/luci-app-udpxy.json"
    python3 "$REPO_DIR/tools/smartdns-preinstall/stage.py" "$WORK_DIR/ib/staging_dir/host/bin/apk" "$WORK_DIR/ib/packages" "$WORK_DIR/source/files" "$feed" "$module_root/smartdns"
    PACKAGES+=" $(xargs < "$module_root/smartdns/pins.txt")"
    # Ordinary task pages have independent exact signed ownership; native
    # menus, ACL and backend packages remain original Professional owners.
    # Source-built bounded active VLAN probe and exact native owners are
    # mandatory in this profile, verified before package selection.
    [[ -s "${PONWRT_NATIVE_COMPONENT_RECEIPT:?native signed component provenance required}" ]]
    python3 "$REPO_DIR/tools/network-ui/stage.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$feed" "$module_root/network"
    # SmartDNS's official package remains the owner of its neutral config.
    # Fold its exact pin/override attestation into whole-profile verification,
    # not into the first-party APK paths or fake Provides.
    python3 - "$module_root/network" "$module_root/smartdns" <<'PYSMART'
import json,sys
from pathlib import Path
network,smart=map(Path,sys.argv[1:]);pins={}
for f in (network/'retained.txt',smart/'pins.txt'):
    for p in f.read_text().split():
        n,v=p.split('=',1);assert n not in pins or pins[n]==v,(n,v);pins[n]=v
(network/'retained.txt').write_text(''.join(n+'='+v+'\n' for n,v in sorted(pins.items())))
a=network/'native-overrides.json';old=json.loads(a.read_text());new=json.loads((smart/'native-overrides.json').read_text())
assert not set(old)&set(new) and not set(new)&set((network/'owned.txt').read_text().split())
a.write_text(json.dumps(old|new,indent=2,sort_keys=True)+'\n')
PYSMART
    python3 "$REPO_DIR/tools/basic-services/stage.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$feed" "$module_root/services"
    python3 "$REPO_DIR/tools/doona/stage.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$feed" "$module_root/doona"
    PACKAGES+=" $(cat "$module_root/doona/pin.txt")"
    # This independent dashboard runtime package owns these exact paths.
    # Retire their source overlay copies before building the root filesystem.
    while IFS= read -r rel; do
        case "$rel" in etc/uci-defaults/97-ponwrt-dae-stock|usr/libexec/ponwrt-doona.lua|usr/libexec/ponwrt-doona-supervisor|usr/libexec/rpcd/ponwrt.doona|etc/init.d/ponwrt-doona|usr/share/rpcd/acl.d/luci-app-ponwrt-doona.json) ;; *) exit 1;; esac
        rm -f -- "$WORK_DIR/source/files/$rel"
    done < "$module_root/doona/owned-overlay.txt"

    python3 "$REPO_DIR/tools/system-ui/stage.py" "$WORK_DIR/ib/staging_dir/host/bin/apk" "$WORK_DIR/ib/packages" "$WORK_DIR/source/files" "$luci_pin"
    # File sharing adds exact native userland providers and verifies the new
    # local kernel ABI. It never downloads kmods or reuses old kernel binaries.
    python3 "$REPO_DIR/tools/fileshare/stage.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$feed" "$module_root/fileshare" --smb
    python3 "$REPO_DIR/tools/storage-format/stage.py" "$WORK_DIR/ib" "$feed" "$module_root/storage-format"
    python3 "$REPO_DIR/tools/management-tls/stage.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$module_root/management-tls"
    python3 "$REPO_DIR/tools/system-ui/package.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$module_root/system" "$feed"
    # Keep storage package versions/native ABI in the same whole-profile solver proof.
    python3 - "$module_root/system/retained.txt" "$module_root/storage-format/pins.txt" <<'PYSTORAGE'
from pathlib import Path
import sys
dest,src=map(Path,sys.argv[1:]);pins={}
for f in (dest,src):
    for p in f.read_text().split():
        n,v=p.split('=',1);assert n not in pins or pins[n]==v,(n,v);pins[n]=v
dest.write_text(''.join(n+'='+v+'\n' for n,v in sorted(pins.items())))
PYSTORAGE
    # Independent TV package, not a LuCI embedded player. Build after its actual
    # native and first-party provider APKs, before ephemeral feed signing.
    python3 "$REPO_DIR/tools/ponwrt-tv/stage.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$feed" "$module_root/tv"
    python3 "$REPO_DIR/tools/graphite/stage-firmware-lock.py" "$WORK_DIR/ib/staging_dir/host/bin/apk" "$WORK_DIR/ib/packages" "$WORK_DIR/source/files"
    PACKAGES+=" $(cat "$module_root/tv/pin.txt")"
    rm -f "$WORK_DIR/source/files/www/luci-static/resources/view/ponwrt/device-system.js"
    python3 "$REPO_DIR/tools/graphite/select-first-party.py" retire "$WORK_DIR/source/files" "$module_root/network" "$module_root/services" "$module_root/system" --dual
elif [[ "$first_party" == 1 ]]; then
    [[ "$proxy_enabled" == 1 && "$core_mode" == dae ]]
    feed="$WORK_DIR/proxy-userspace/feed"
    module_root="$WORK_DIR/first-party"
    mkdir -p "$module_root"
    # Generate from exact source APKs and the already vetted overlays. The old
    # UI packages remain staging inputs only; no false Provides substitutes.
    python3 "$REPO_DIR/tools/network-ui/stage.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$feed" "$module_root/network"
    python3 "$REPO_DIR/tools/service-ui/stage.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$feed" "$module_root/services"
    python3 "$REPO_DIR/tools/system-ui/stage.py" "$WORK_DIR/ib/staging_dir/host/bin/apk" "$WORK_DIR/ib/packages" "$WORK_DIR/source/files" "$luci_pin"
    python3 "$REPO_DIR/tools/system-ui/package.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$module_root/system" "$feed"
    python3 "$REPO_DIR/tools/graphite/select-first-party.py" retire "$WORK_DIR/source/files" "$module_root/network" "$module_root/services" "$module_root/system"
fi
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
        for f in inputs.json stage.py geodata.py config.dae daeuniverse.pem openwrt-25.12.pem; do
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
for f in patch-native.py patch-npu.py npu-home.js; do cache_args+=(--lock "graphite-$f=$REPO_DIR/tools/graphite/$f"); done
cache_args+=(--lock "calibration-stage-ui=$REPO_DIR/tools/pon-calibration/stage-ui.py")
if [[ "$dual" == 1 ]]; then
    cache_args+=(--lock "vlan-probe-source=$REPO_DIR/tools/vlan-probe/probe.c" --lock "vlan-probe-stage=$REPO_DIR/tools/vlan-probe/stage.py")
    if [[ -n "${PONWRT_NATIVE_FIREWALL4_RECEIPT:-}" ]]; then
        cache_args+=(--lock "native-firewall4-source=$REPO_DIR/tools/release-v1/native/firewall4/package.py" --lock "native-firewall4-payload=${PONWRT_NATIVE_FIREWALL4_RECEIPT%.json}.cache.json")
    fi
    cache_args+=(--lock "native-component-provenance=$REPO_DIR/tools/release-v1/native-components/provenance.py" --lock "native-component-payload=${PONWRT_NATIVE_COMPONENT_RECEIPT%.json}.cache.json")
    while IFS= read -r f; do
        rel="${f#"$REPO_DIR/"}"; cache_args+=(--lock "rtp2httpd-${rel//\//_}=$f")
    done < <(find "$REPO_DIR/package/rtp2httpd" "$REPO_DIR/tools/rtp2httpd-candidate" -type f ! -path '*/__pycache__/*' | LC_ALL=C sort)
fi

if [[ "$dual" == 1 ]]; then
    while IFS= read -r f; do
        rel="${f#"$REPO_DIR/tools/"}"; cache_args+=(--lock "native-provider-${rel//\//_}=$f")
    done < <(find "$REPO_DIR/tools/smartdns-preinstall" "$REPO_DIR/tools/fileshare" "$REPO_DIR/tools/management-tls" "$REPO_DIR/tools/storage-format" "$REPO_DIR/tools/doona" -type f ! -path '*/__pycache__/*' | LC_ALL=C sort)
    while IFS= read -r f; do
        rel="${f#"$REPO_DIR/"}"; cache_args+=(--lock "tv-${rel//\//_}=$f")
    done < <(find "$REPO_DIR/tools/ponwrt-tv" "$REPO_DIR/package/ponwrt-tv/root" "$REPO_DIR/package/ponwrt-tv/Makefile" "$REPO_DIR/package/ponwrt-tv/vendor-lock.json" "$REPO_DIR/package/ponwrt-tv/LICENSE" -type f ! -path '*/__pycache__/*' | LC_ALL=C sort)
fi
if [[ "$first_party" == 1 || "$dual" == 1 ]]; then
    while IFS= read -r f; do
        rel="${f#"$REPO_DIR/tools/"}"; cache_args+=(--lock "first-party-${rel//\//_}=$f")
    done < <(find "$REPO_DIR/tools/network-ui" "$REPO_DIR/tools/service-ui" "$REPO_DIR/tools/basic-services" "$REPO_DIR/tools/system-ui" -type f ! -path '*/__pycache__/*' | LC_ALL=C sort)
    cache_args+=(--lock "first-party-core=$REPO_DIR/tools/graphite/package-core.py" --lock "first-party-retirement=$REPO_DIR/tools/graphite/select-first-party.py" --lock "first-party-dispatcher=$REPO_DIR/tools/graphite/patch-dispatcher.py" --lock "first-party-solver=$REPO_DIR/tools/graphite/preflight-solver.py" --lock "firmware-lock-generator=$REPO_DIR/tools/graphite/firmware_lock.py" --lock "firmware-lock-backup=$REPO_DIR/tools/graphite/stage-firmware-lock.py")
fi
# Compile only static, immutable UI labels from staged LuCI sources and
# candidate userland APKs. Runtime menu ACL/dependency filtering is retained.
if [[ "$first_party" == 1 || "$dual" == 1 ]]; then
    python3 "$REPO_DIR/tools/graphite/search-index.py" --source "$WORK_DIR/source/files" \
        --apk "$WORK_DIR/ib/staging_dir/host/bin/apk" --base "$WORK_DIR/ib/packages" --feed "$WORK_DIR/proxy-userspace/feed" \
        --output "$WORK_DIR/source/files/www/luci-static/resources/ponwrt/search-index.json"
    cache_args+=(--lock "graphite-search-index=$REPO_DIR/tools/graphite/search-index.py")
fi
python3 "$REPO_DIR/tools/luci-cache-version.py" generate "$WORK_DIR/source/files" "$cache_manifest" "${cache_args[@]}"
if [[ "$first_party" == 1 || "$dual" == 1 ]]; then
    python3 "$REPO_DIR/tools/graphite/package-core.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$feed" "$module_root/core"
    module_dirs=("$module_root/core" "$module_root/network" "$module_root/services" "$module_root/system")
    dual_args=()
    if [[ "$dual" == 1 ]]; then dual_args=(--dual); else module_dirs+=("$WORK_DIR/proxy-userspace/npu"); fi
    python3 "$REPO_DIR/tools/graphite/select-first-party.py" verify "$WORK_DIR/source/files" "${module_dirs[@]}" "${dual_args[@]}"
    PACKAGES="$(python3 "$REPO_DIR/tools/graphite/select-first-party.py" select "$WORK_DIR/source/files" "${module_dirs[@]}" --packages "$PACKAGES" "${dual_args[@]}")"
    printf '%s\n' "$PACKAGES" > "$module_root/selected-package-roots.txt"
    tv_args=(); [[ "$dual" == 0 ]] || tv_args=(--tv-work "$module_root/tv" --doona-work "$module_root/doona")
    lock_args=()
    if [[ "$dual" == 1 ]]; then
        bash "$REPO_DIR/tools/apk-proxy/sign-feed.sh" "$WORK_DIR/ib" "$WORK_DIR/proxy-userspace" \
            python3 "$REPO_DIR/tools/graphite/preflight-solver.py" "$WORK_DIR/ib" "$feed" "$WORK_DIR/source/files" "$module_root/solver-unlocked" "$PONWRT_DEVICE" "$PACKAGES" "${module_dirs[@]}" "${dual_args[@]}" "${tv_args[@]}" --stage-lock "$module_root/firmware-lock"
        PACKAGES+=" $(cat "$module_root/firmware-lock/pin.txt")"
        lock_args=(--verify-lock "$module_root/firmware-lock")
    else
        bash "$REPO_DIR/tools/apk-proxy/sign-feed.sh" "$WORK_DIR/ib" "$WORK_DIR/proxy-userspace"
    fi
    python3 "$REPO_DIR/tools/graphite/preflight-solver.py" "$WORK_DIR/ib" "$feed" "$WORK_DIR/source/files" "$module_root/solver" "$PONWRT_DEVICE" "$PACKAGES" "${module_dirs[@]}" "${dual_args[@]}" "${tv_args[@]}" "${lock_args[@]}"
fi
bash "$REPO_DIR/tools/fetch-pinned-github.sh" immortalwrt/luci "$luci_pin" "modules/luci-base/htdocs/luci-static/resources/luci.js" "$WORK_DIR/luci-loader.js"
node "$REPO_DIR/tests/test-luci-cache-loader.js" "$WORK_DIR/luci-loader.js" "$header" "$cache_manifest"
# Do not expose the read-only API credential to package install scripts.
unset GH_TOKEN GITHUB_TOKEN
if [[ "${PONWRT_PREASSEMBLY_QA:-0}" == 1 ]]; then
    [[ "$first_party" == 1 || "$dual" == 1 ]]
    # The preceding signed whole-profile simulation and archive ownership
    # gate is sufficient for preassembly QA; do not extract root-owned files
    # or create any firmware artifact on this nonprivileged cloud runner.
    test -s "$module_root/solver/selected-manifest.txt"

    exit 0
fi
disabled_services="tailscale ddns usbmuxd"
# DAE upstream boot guard reads enabled=0; retain boot link so future
# explicit enablement works without UCI scripts touching network on fresh boot.
if [[ "${PONWRT_LUCKY_IPTV_TEST:-0}" == 1 ]]; then disabled_services+=" igmpproxy udpxy rtp2httpd ponwrt-iptv-preset"; fi
if [[ "$dual" == 1 ]]; then disabled_services+=" ponwrt-tv ponwrt-doona omcproxy ponwrt-omcproxy"; fi
make -C "$WORK_DIR/ib" image PROFILE="$PONWRT_DEVICE" PACKAGES="$PACKAGES" \
    FILES="$WORK_DIR/source/files" BIN_DIR="$WORK_DIR/source/bin/targets/airoha/$PONWRT_SOC" \
    CONFIG_TARGET_ROOTFS_INITRAMFS= ROOTFS_FILESYSTEM=squashfs ADD_LOCAL_KEY=1 \
    DISABLED_SERVICES="$disabled_services"
# Check the assembled rootfs too, including builds that reuse an older base.
mapfile -t keep_rules < <(find "$WORK_DIR/ib/build_dir" -path '*/root-*/lib/upgrade/keep.d/ponwrt-update' -type f)
[[ ${#keep_rules[@]} == 1 ]] || { echo 'Missing or ambiguous updater backup rules in rootfs'; exit 1; }
cmp "$REPO_DIR/overlay/lib/upgrade/keep.d/ponwrt-update" "${keep_rules[0]}"
rootfs="${keep_rules[0]%/lib/upgrade/keep.d/ponwrt-update}"
if [[ "$dual" == 1 ]]; then
    for rel in usr/share/ponwrt/firmware-lock.json usr/share/ponwrt/firmware-lock.names usr/share/ponwrt/firmware-lock.version; do
        cmp "$module_root/firmware-lock/payload/$rel" "$rootfs/$rel"
        [[ $(stat -c %a "$rootfs/$rel") == 644 ]]
    done
    grep -Fxq "$(tr -d '\n' < "$module_root/firmware-lock/pin.txt")" "$rootfs/etc/apk/world"
    python3 "$REPO_DIR/tools/graphite/firmware_lock.py" verify-installed "$rootfs" "$module_root/firmware-lock"
fi
for script in "$REPO_DIR/tools/uci-defaults/"*; do
    if [[ "$first_party" == 1 || "$dual" == 1 ]]; then
        case "${script##*/}" in
            30_luci-theme-argon|30_luci-theme-aurora) test ! -e "$rootfs/etc/uci-defaults/${script##*/}"; continue;;
            90-ponwrt-theme-lang) cmp <(sed 's|/luci-static/aurora|/luci-static/ponwrt|' "$script") "$rootfs/etc/uci-defaults/${script##*/}"; continue;;
        esac
    fi
    cmp "$script" "$rootfs/etc/uci-defaults/${script##*/}"
    [[ $(stat -c %a "$rootfs/etc/uci-defaults/${script##*/}") == 755 ]]
done
bash "$REPO_DIR/tools/lucky/install.sh" check "$rootfs"
cmp "$iface_page" "$rootfs/$iface_rel"
cmp "$pkg_page" "$rootfs/$pkg_rel"
cmp "$page" "$rootfs/www/luci-static/resources/view/system/flash.js"
for rel in usr/sbin/ponwrt-uboot usr/share/ponwrt/uboot/trust.conf usr/share/ponwrt/uboot/verify-fip.lua usr/libexec/ponwrt-maintenance-lock lib/upgrade/ponwrt-uboot-requirement.sh usr/libexec/validate_firmware_image etc/init.d/ponwrt-uboot-finalize etc/uci-defaults/95-ponwrt-uboot-finalize; do
    cmp "$REPO_DIR/overlay/$rel" "$rootfs/$rel"
done
test -x "$rootfs/usr/libexec/validate_firmware_image"
sh -n "$rootfs/usr/libexec/validate_firmware_image"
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
if [[ "$first_party" == 1 ]]; then
    cmp "$WORK_DIR/source/files/www/luci-static/resources/view/iptv/config.js" "$rootfs/www/luci-static/resources/view/iptv/config.js"
else
    cmp "$iptv_pkg/htdocs/luci-static/resources/view/iptv/config.js" "$rootfs/www/luci-static/resources/view/iptv/config.js"
fi
[[ $(stat -c %a "$rootfs/www/luci-static/resources/view/iptv/config.js") == 644 ]]
for rel in usr/libexec/rpcd/ponwrt.iptv usr/libexec/ponwrt-iptv-private usr/libexec/ponwrt-iptv-manager.lua usr/libexec/ponwrt-iptv-playlist.lua usr/libexec/rpcd/ponwrt.iptv-playlist etc/init.d/ponwrt-iptv-recovery; do
    cmp "$iptv_pkg/root/$rel" "$rootfs/$rel"
    [[ $(stat -c %a "$rootfs/$rel") == 755 ]]
done
for rel in usr/lib/lua/luci/ponwrt_iptv_plan.lua usr/lib/lua/luci/ponwrt_iptv_txn.lua usr/lib/lua/luci/ponwrt_iptv_catalogue.lua usr/share/rpcd/acl.d/luci-app-ponwrt-iptv.json usr/share/luci/menu.d/luci-app-ponwrt-iptv.json; do
    cmp "$iptv_pkg/root/$rel" "$rootfs/$rel"
    [[ $(stat -c %a "$rootfs/$rel") == 644 ]]
done
for rel in luci-static/resources/ponwrt/iptv-channels.js luci-static/resources/ponwrt/iptv-channels.css; do
    cmp "$iptv_pkg/htdocs/$rel" "$rootfs/www/$rel"
    [[ $(stat -c %a "$rootfs/www/$rel") == 644 ]]
done
! test -d "$rootfs/etc/ponwrt-iptv-playlist"
! test -e "$rootfs/etc/ponwrt-iptv-manager/pending.json"
! test -e "$rootfs/etc/ponwrt-iptv.nft"
python3 "$REPO_DIR/tools/luci-cache-version.py" verify "$rootfs" "$cache_manifest" "${cache_args[@]}"
node "$REPO_DIR/tests/test-luci-cache-loader.js" "$WORK_DIR/luci-loader.js" "$rootfs/usr/share/ucode/luci/template/header.ut" "$cache_manifest"
python3 "$REPO_DIR/tools/collect-artifacts.py" imagebuilder "$WORK_DIR/source" "$OUT_DIR" "$PONWRT_SOC" "$PONWRT_DEVICE"
manifest=("$OUT_DIR"/*.manifest)
if [[ "$first_party" == 1 || "$dual" == 1 ]]; then
    # Exact package names/versions approved by the signed DEVICE_ profile
    # solver must match the actual built firmware.
    diff -u <(LC_ALL=C sort "$module_root/solver/selected-manifest.txt") <(LC_ALL=C sort "${manifest[0]}")
    cp "$module_root/solver/selected-manifest.txt" "$OUT_DIR/first-party-preflight-manifest.txt"
    cp "$WORK_DIR/source/files/usr/share/ponwrt/retired-ui-packages.txt" "$OUT_DIR/retired-ui-packages.txt"
    python3 - "$OUT_DIR/first-party-ui-qa.json" "$OUT_DIR/first-party-preflight-manifest.txt" "$OUT_DIR/retired-ui-packages.txt" "${module_dirs[@]}" <<'PYUI'
import json,sys,hashlib
from pathlib import Path
report,manifest,retired,*dirs=map(Path,sys.argv[1:])
rows=dict(l.split(" - ",1) for l in manifest.read_text().splitlines())
mods={}
for d in dirs:
    name,version=(d/'pin.txt').read_text().strip().split('=',1)
    mods[name]={"version":version,"owned_files":len((d/'owned.txt').read_text().splitlines())}
out={"scope":"Nokia XG-040G-MD UBI test, native first-party UI","package_count":len(rows),"kernel_packages":sum(n=='kernel' or n.startswith('kmod-') for n in rows),"retired_names":len(retired.read_text().splitlines()),"module_owners":mods,"preflight_manifest_sha256":hashlib.sha256(manifest.read_bytes()).hexdigest(),"exact_final_manifest":True}
report.write_text(json.dumps(out,indent=2,sort_keys=True)+"\n")
PYUI
    (cd "$OUT_DIR"; sha256sum first-party-preflight-manifest.txt retired-ui-packages.txt first-party-ui-qa.json >> sha256sums)
fi
while IFS= read -r pkg || [[ -n "$pkg" ]]; do
    [[ -n "$pkg" ]] || continue
    if [[ "$dual" == 1 && "$pkg" =~ ^(udpxy|luci-app-udpxy|luci-i18n-udpxy-zh-cn)$ ]]; then continue; fi
    if [[ ( "$first_party" == 1 || "$dual" == 1 ) ]] && grep -Fxq "$pkg" "$WORK_DIR/source/files/usr/share/ponwrt/retired-ui-packages.txt"; then
        ! grep -q "^$pkg " "${manifest[0]}"
    else
        grep -q "^$pkg " "${manifest[0]}" || { echo "Missing package: $pkg"; exit 1; }
    fi
done < "$REPO_DIR/public-packages.txt"
python3 "$REPO_DIR/tools/light-services/verify-root.py" "$rootfs" "${manifest[0]}"
# iPhone pairing is event-driven for actual USB mux devices; never start the service unconditionally at boot.
test -x "$rootfs/usr/sbin/usbmuxd"
test -x "$rootfs/usr/bin/idevicepair"
test -x "$rootfs/usr/bin/idevice_id"
test -x "$rootfs/usr/libexec/ponwrt-iphone-tether"
cmp "$REPO_DIR/overlay/usr/libexec/ponwrt-iphone-tether" "$rootfs/usr/libexec/ponwrt-iphone-tether"
test -x "$rootfs/etc/init.d/ponwrt-iphone"
cmp "$REPO_DIR/overlay/etc/init.d/ponwrt-iphone" "$rootfs/etc/init.d/ponwrt-iphone"
test -L "$rootfs/etc/rc.d/S99ponwrt-iphone"
cmp "$REPO_DIR/overlay/etc/init.d/usbmuxd" "$rootfs/etc/init.d/usbmuxd"
cmp "$REPO_DIR/overlay/etc/hotplug.d/usb/40-usbmuxd" "$rootfs/etc/hotplug.d/usb/40-usbmuxd"
if compgen -G "$rootfs/etc/rc.d/S*usbmuxd" >/dev/null; then
    echo 'usbmuxd unexpectedly enabled at boot'; exit 1
fi
if [[ "$dual" == 1 ]]; then
    python3 "$REPO_DIR/tools/network-ui/verify-root.py" "$rootfs" "${manifest[0]}" "$module_root/network"
    python3 "$REPO_DIR/tools/release-v1/native-components/verify-installed.py" "$WORK_DIR/ib" "$PONWRT_NATIVE_COMPONENT_RECEIPT" "$WORK_DIR/source/files" "$rootfs" "$OUT_DIR"
    if [[ -n "${PONWRT_NATIVE_FIREWALL4_RECEIPT:-}" ]]; then
        python3 "$REPO_DIR/tools/release-v1/native/firewall4/package.py" verify "$rootfs" "${manifest[0]}" "$PONWRT_NATIVE_FIREWALL4_RECEIPT"
    fi
    python3 "$REPO_DIR/tools/smartdns-preinstall/verify-root.py" "$rootfs" "${manifest[0]}"
    python3 "$REPO_DIR/tools/fileshare/verify-root.py" "$rootfs" "${manifest[0]}" --smb
    python3 "$REPO_DIR/tools/storage-format/verify-root.py" "$rootfs" "${manifest[0]}" "$module_root/storage-format"
    python3 "$REPO_DIR/tools/doona/verify-root.py" "$rootfs" "${manifest[0]}" "$module_root/doona"
    python3 "$REPO_DIR/tools/ponwrt-tv/verify-root.py" "$rootfs" "${manifest[0]}" "$module_root/tv" --image "$OUT_DIR/$(jq -er .file "$OUT_DIR/version.json")"
    python3 "$REPO_DIR/tools/graphite/verify-dual.py" "$rootfs" "${manifest[0]}" "$WORK_DIR/source/files" "${module_dirs[@]}"
elif [[ "$first_party" == 1 ]]; then
    python3 "$REPO_DIR/tools/service-ui/verify-root.py" "$rootfs" "${manifest[0]}"
    python3 "$REPO_DIR/tools/network-ui/verify-root.py" "$rootfs" "${manifest[0]}" "$module_root/network"
    python3 "$REPO_DIR/tools/graphite/verify-first-party.py" "$rootfs" "${manifest[0]}" "$WORK_DIR/source/files" "${module_dirs[@]}"
else
    python3 "$REPO_DIR/tools/remote-access/verify.py" "$rootfs" "${manifest[0]}"
    python3 "$REPO_DIR/tools/menu-layout/verify.py" "$rootfs" "${manifest[0]}"
fi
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
        if [[ "$first_party" == 1 ]]; then
            grep -Fxq "ponwrt-ui-hardware - 2.0.0-r1" "${manifest[0]}"
        else
            grep -Fxq "luci-app-airoha-npu - $(jq -er .version "$REPO_DIR/tools/npu/inputs.json")" "${manifest[0]}"
        fi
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
