#!/usr/bin/env bash
# Test the consumer entry point using only the firmware key and the actual index URL.
set -euo pipefail
apk=${APK:?}; url=${1:?}; pub=${2:?}; cfg=${3:?}; tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
arch=$(jq -er .arch "$cfg")
mkdir -p "$tmp/root/etc/apk/keys" "$tmp/root/etc/apk/repositories.d" "$tmp/out" "$tmp/root/var/cache/apk"
cp "$pub" "$tmp/root/etc/apk/keys/lucky.pem"
printf '%s\n' "$url" > "$tmp/root/etc/apk/repositories.d/ponwrt-lucky.list"
client=("$apk" --root "$tmp/root" --arch "$arch")
"${client[@]}" add --initdb --usermode
"${client[@]}" update --force-refresh
"${client[@]}" fetch --output "$tmp/out" lucky luci-app-lucky luci-i18n-lucky-zh-cn
test -f "$tmp/out/lucky-$(jq -er '.core+"-r"+(.package_release|tostring)' "$cfg").apk"
test -f "$tmp/out/luci-app-lucky-$(jq -er .luci "$cfg").apk"
for file in "$tmp/out"/*.apk; do "$apk" --keys-dir "$tmp/root/etc/apk/keys" verify "$file"; done
[[ $(find "$tmp/out" -name '*.apk' | wc -l) == 3 ]]
