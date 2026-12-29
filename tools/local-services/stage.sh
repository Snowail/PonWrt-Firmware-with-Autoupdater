#!/bin/bash
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
root="${1:?overlay root}"
pin="${2:?LuCI pin}"
for kind in system printer; do
  if [[ "$kind" == system ]]; then
    upstream=modules/luci-mod-system/htdocs/luci-static/resources/view/system/system.js
    path="$root/www/luci-static/resources/view/system/system.js"
  else
    upstream=applications/luci-app-p910nd/htdocs/luci-static/resources/view/p910nd.js
    path="$root/www/luci-static/resources/view/p910nd.js"
  fi
  mkdir -p "$(dirname "$path")"
  "$repo/tools/fetch-pinned-github.sh" immortalwrt/luci "$pin" "$upstream" "$path"
  python3 "$repo/tools/local-services/patch-views.py" "$kind" "$path"
  node --check "$path"
  [[ $(stat -c %a "$path") == 644 ]]
done
