#!/usr/bin/env bash
# Explicit source preparation only; neither network fetch nor binary build.
set -euo pipefail
[[ $# == 1 ]]
repo="$(cd "$(dirname "$0")" && pwd)"
src="$(realpath "$1")"
lock="$repo/source-lock.json"
pin="$(jq -er .commit "$lock")"
sha="$(jq -er .patch_sha256 "$lock")"
[[ "$(git -C "$src" rev-parse HEAD)" == "$pin" ]]
[[ -z "$(git -C "$src" status --porcelain)" ]]
printf '%s  %s\n' "$sha" "$repo/uboot-profile.patch" | sha256sum -c -
git -C "$src" apply --check "$repo/uboot-profile.patch"
git -C "$src" apply "$repo/uboot-profile.patch"
echo 'Source patch applied. No U-Boot or firmware binary built.'
