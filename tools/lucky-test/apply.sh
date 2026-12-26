#!/usr/bin/env bash
# Test assembly only. Do not write to or re-sign the production Lucky repository.
set -euo pipefail
apk=$(realpath "${1:?}"); stage=$(realpath "${2:?}"); files=$(realpath "${3:?}")
repo=$(cd "$(dirname "$0")" && pwd)
[[ "${PONWRT_LUCKY_IPTV_TEST:-0}" == 1 ]]
[[ "${GITHUB_REF:-}" == refs/heads/lucky-iptv-dae-test || ( "${GITHUB_REF:-}" == refs/heads/dae-kernel-support-test && "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 ) ]]
cfg="$repo/inputs.json"; payload=$(mktemp -d); trap 'rm -rf "$payload"' EXIT
for name in $(jq -er '.packages[]' "$cfg"); do
    f="$stage/feed/$name"
    "$apk" --keys-dir "$stage/keys" verify "$f"
    "$apk" --keys-dir "$stage/keys" extract --no-chown --destination "$payload" "$f"
done
for rel in $(jq -er '.files|keys[]' "$cfg"); do
    test -f "$payload/$rel" && test ! -L "$payload/$rel"
    printf '%s  %s\n' "$(jq -er --arg rel "$rel" '.files[$rel].original' "$cfg")" "$payload/$rel" | sha256sum -c -
done
patch --batch --forward --fuzz=0 -d "$payload" -p1 < "$repo/private-base-and-watchdog.patch"
for rel in $(jq -er '.files|keys[]' "$cfg"); do
    printf '%s  %s\n' "$(jq -er --arg rel "$rel" '.files[$rel].patched' "$cfg")" "$payload/$rel" | sha256sum -c -
    mkdir -p "$files/$(dirname "$rel")"
    install -m "$(jq -er --arg rel "$rel" '.files[$rel].mode' "$cfg")" "$payload/$rel" "$files/$rel"
done
echo 'PASS original production Lucky APK signature and pinned private-base/watchdog test overlay'
