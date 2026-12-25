#!/usr/bin/env bash
# install into the assembly overlay or verify the already assembled root.
set -euo pipefail
mode=${1:?}; root=${2:?}; repo=$(cd "$(dirname "$0")/../.." && pwd)
key=$root/etc/apk/keys/ponwrt-lucky-v1.pem
list=$root/etc/apk/repositories.d/ponwrt-lucky.list
url=$(jq -er '.base_url + "/packages.adb"' "$repo/lucky-feed.json")
case "$mode" in
  install)
    mkdir -p "$(dirname "$key")" "$(dirname "$list")"
    printf '%s\n' "${LUCKY_APK_PUBLIC_KEY:?missing repository variable LUCKY_APK_PUBLIC_KEY}" |
      openssl pkey -pubin -pubout -out "$key"
    printf '%s\n' "$url" > "$list"
    ;;
  check)
    [[ $(cat "$list") == "$url" ]]
    cmp "$key" <(printf '%s\n' "${LUCKY_APK_PUBLIC_KEY:?}" | openssl pkey -pubin -pubout)
    test -f "$root/etc/apk/repositories.d/distfeeds.list"
    if grep -Eh '^[^#].*/lucky/packages\.adb' "$root"/etc/apk/repositories.d/*.list; then
      echo "Unexpected legacy Lucky repository in rootfs" >&2; exit 1
    fi
    ;;
  *) exit 2;;
esac
