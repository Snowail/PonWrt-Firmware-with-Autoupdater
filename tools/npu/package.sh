#!/usr/bin/env bash
# Build only the pure LuCI/ucode-era shell RPC application. No device target
# compiler, kernel or modules; exact upstream archive verified before patch.
set -euo pipefail
ib=${1:?}; files=${2:?}; stage=${3:?}; feed=${4:?}
repo=$(cd "$(dirname "$0")/../.." && pwd)
cfg="$repo/tools/npu/inputs.json"
apk="$ib/staging_dir/host/bin/apk"
mkdir -p "$stage"
url=$(jq -er .source_archive "$cfg")
curl -fsSL --retry 5 --retry-all-errors "$url" -o "$stage/upstream.tar.gz"
printf '%s  %s\n' "$(jq -er .source_sha256 "$cfg")" "$stage/upstream.tar.gz" | sha256sum -c -
# Prefer the trusted host compiler from the verified standalone IB. If not
# shipped, build only po2lmo from the same exact LuCI revision, not the app
# or kernel. No third-party binary or arbitrary source execution.
po2lmo=
for tool in "$ib/staging_dir/host/bin/po2lmo" "$ib/staging_dir/hostpkg/bin/po2lmo"; do
    if [[ -x "$tool" ]]; then po2lmo="$tool"; break; fi
done
if [[ -z "$po2lmo" ]]; then
    luci_pin=$(jq -er .feeds.luci.commit "$repo/sources.lock.json")
    src="$stage/po2lmo-src"; mkdir -p "$src/lib" "$src/contrib"
    for rel in Makefile po2lmo.c lib/lmo.c lib/lmo.h lib/plural_formula.y contrib/lemon.c contrib/lempar.c; do
        bash "$repo/tools/fetch-pinned-github.sh" immortalwrt/luci "$luci_pin" "modules/luci-base/src/$rel" "$src/$rel"
    done
    env -u GH_TOKEN -u GITHUB_TOKEN make -C "$src" -j2 po2lmo
    po2lmo="$src/po2lmo"
fi
python3 "$repo/tools/npu/prepare.py" "$stage/upstream.tar.gz" "$stage/prepared" --po2lmo "$po2lmo"
payload="$stage/prepared/payload"
js="$payload/www/luci-static/resources/view/airoha_npu/status.js"
rpc="$payload/usr/libexec/rpcd/luci.airoha_npu"
python3 "$repo/tools/graphite/patch-npu.py" "$js"
node --check "$js"
sh -n "$rpc"
test -s "$payload/usr/lib/lua/luci/i18n/airoha-npu.zh-cn.lmo"
printf '%s  %s\n' "$(jq -er .translation_sha256 "$cfg")" "$payload/usr/lib/lua/luci/i18n/airoha-npu.zh-cn.lmo" | sha256sum -c -
python3 "$repo/tests/test-airoha-npu.py" "$payload"
python3 "$repo/tests/test-npu-advanced.py"
python3 "$repo/tests/test-npu-release-guard.py" "$rpc"
python3 "$repo/tests/test-npu-native-boost.py" "$rpc"
# The local preassembly-only simulation may run on a time-sliced worker.
# Its equivalently tested C fixture avoids Python/devmem process overhead,
# preserving the actual RPC source, sample spacing and every safety assertion.
# Production and Actions keep the original independent slow fixture.
stress_args=(); [[ "${PONWRT_PREASSEMBLY_QA:-0}" != 1 ]] || stress_args=(--fast-fixture)
python3 "$repo/tests/test-npu-stress.py" "$rpc" "${stress_args[@]}"
node "$repo/tests/test-airoha-npu-view.js" "$js"
jq -e '."luci-app-airoha-npu".read.ubus."luci.airoha_npu"==["getStatus","getPpeEntries","getFrameEngine","getTokenInfo","getStressStatus","getBootProfile"] and (."luci-app-airoha-npu".write.ubus."luci.airoha_npu"==["setGovernor","setMinFreq","setMaxFreq","resetCpuFreq","armOverclock","setOverclock","testOverclock","stopStressTest","confirmBootProfile"])' "$payload/usr/share/rpcd/acl.d/luci-app-airoha-npu.json"
# Copies are identical to the installed package; staging UI resources also
# makes LuCI cache version hash cover the exact NPU frontend and RPC files.
cp -a "$payload/." "$files/"
name=$(jq -er .name "$cfg");version=$(jq -er .version "$cfg")
deps=luci-base
if [[ "${PONWRT_FIRST_PARTY_UI:-0}" == 1 ]]; then
    name=ponwrt-ui-hardware; version=2.0.0-r1
    deps='luci-base ponwrt-ui !luci-app-airoha-npu>=0'
fi
printf '%s=%s\n' "$name" "$version" > "$stage/pin.txt"
(cd "$payload"; find . -type f | sed 's|^./||' | LC_ALL=C sort) > "$stage/owned.txt"
STAGING_DIR_HOST="$ib/staging_dir/host" "$ib/staging_dir/host/bin/fakeroot" -- "$apk" mkpkg -I "name:$name" -I "version:$version" -I arch:noarch -I "depends:$deps" \
    -I "description:Guarded Airoha NPU, PPE and SoC status (PonWrt derivative)" \
    -I "license:Apache-2.0" -I "origin:$name" -I "url:$(jq -er .upstream "$cfg")" \
    -F "$payload" -o "$feed/$name-$version.apk"
"$apk" adbdump --format json "$feed/$name-$version.apk" | jq -e --arg n "$name" --arg v "$version" --arg deps "$deps" '.info.name==$n and .info.version==$v and .info.arch=="noarch" and (.info.depends|sort)==($deps|split(" ")|sort) and ((.info.provides // [])|length)==0'
