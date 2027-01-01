#!/usr/bin/env bash
# Local assembly-only repo: no production signing key or public repo write.
set -euo pipefail
ib=${1:?}; files=${2:?}; stage=${3:?}; incoming=${4:?}; core_mode=${5:-bundle}
[[ "$core_mode" == bundle || "$core_mode" == download || "$core_mode" == dae ]]
repo=$(cd "$(dirname "$0")/../.." && pwd)
cfg="$repo/tools/apk-proxy/test-inputs.json"
apk="$ib/staging_dir/host/bin/apk"
mkdir -p "$stage/feed" "$stage/keys" "$stage/oc"
if [[ "$incoming" != "-" ]]; then
  (cd "$incoming"; sha256sum -c sha256sums)
fi
if [[ "$core_mode" == dae ]]; then
    python3 "$repo/tools/apk-proxy/select-packages.py" "$apk" "$ib/packages" "$incoming" "$stage/feed" -
    python3 "$repo/tools/dae-preinstall/stage.py" "$apk" "$ib/packages" "$files" "$stage/feed" "$stage/dae"
    python3 "$repo/tools/light-services/stage.py" "$apk" "$ib/packages" "$files" "$stage/feed" "$stage/light"
else
url=$(jq -er .openclash.apk "$cfg")
curl -fsSL --retry 5 --retry-all-errors "$url" -o "$stage/oc/luci-app-openclash-0.48.002.apk"
printf '%s  %s\n' "$(jq -er .openclash.sha256 "$cfg")" "$stage/oc/luci-app-openclash-0.48.002.apk" | sha256sum -c -
python3 "$repo/tools/apk-proxy/select-packages.py" "$apk" "$ib/packages" "$incoming" "$stage/feed" "$stage/oc/luci-app-openclash-0.48.002.apk"
# Verify pinned official archive and its exact extracted executable. No profile,
# subscriptions or external private data in the firmware.
if [[ "$core_mode" == bundle ]]; then
curl -fsSL --retry 5 --retry-all-errors "$(jq -er .openclash.core "$cfg")" -o "$stage/oc/core.gz"
printf '%s  %s\n' "$(jq -er .openclash.core_archive_sha256 "$cfg")" "$stage/oc/core.gz" | sha256sum -c -
mkdir -p "$files/etc/openclash/core"
gzip -dc "$stage/oc/core.gz" > "$files/etc/openclash/core/clash_meta"
printf '%s  %s\n' "$(jq -er .openclash.core_sha256 "$cfg")" "$files/etc/openclash/core/clash_meta" | sha256sum -c -
chmod 0755 "$files/etc/openclash/core/clash_meta"
fi
mkdir -p "$files/usr/share/licenses/mihomo" "$files/usr/share/licenses/openclash"
cp "$repo/tools/apk-proxy/licenses/mihomo-LICENSE" "$files/usr/share/licenses/mihomo/LICENSE"
cp "$repo/tools/apk-proxy/licenses/OpenClash-LICENSE" "$files/usr/share/licenses/openclash/LICENSE"
# The official APK checksum above authenticates the exact release asset. Offline
# extraction is only to derive the two patched default-disabled image files;
# no untrusted APK is installed on the router or inserted into Image Builder.
payload="$stage/oc/source/luci-app-openclash/root"
mkdir -p "$payload"
"$apk" --allow-untrusted extract --no-chown --destination "$payload" "$stage/oc/luci-app-openclash-0.48.002.apk"
patch --batch --forward --fuzz=0 -d "$stage/oc/source" -p1 < "$repo/tools/apk-proxy/openclash-default-disabled.patch"
mkdir -p "$files/etc/init.d" "$files/etc/uci-defaults" "$files/lib/upgrade/keep.d"
cp "$payload/etc/init.d/openclash" "$files/etc/init.d/openclash"
cp "$payload/etc/uci-defaults/luci-openclash" "$files/etc/uci-defaults/luci-openclash"
cp "$repo/tools/apk-proxy/openclash-overlay/lib/upgrade/keep.d/openclash-ponwrt" "$files/lib/upgrade/keep.d/"
chmod 0755 "$files/etc/init.d/openclash" "$files/etc/uci-defaults/luci-openclash"
fi
if [[ "${PONWRT_APK_PROXY_ASSEMBLY:-0}" == 1 ]]; then
    bash "$repo/tools/npu/package.sh" "$ib" "$files" "$stage/npu" "$stage/feed"
    bash "$repo/tools/iptv-ui/package.sh" "$ib" "$stage/iptv-ui" "$stage/feed" "$stage/npu/po2lmo-src/po2lmo"
fi
if [[ "${PONWRT_LUCKY_IPTV_TEST:-0}" == 1 ]]; then
    bash "$repo/tools/iptv/install.sh" "$apk" "$files" "$stage/iptv" "$stage/feed"
fi
if [[ "${PONWRT_FIRST_PARTY_UI:-0}" != 1 && "${PONWRT_DUAL_UI:-0}" != 1 ]]; then
    bash "$repo/tools/apk-proxy/sign-feed.sh" "$ib" "$stage"
fi
