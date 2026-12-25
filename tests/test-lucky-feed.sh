#!/usr/bin/env bash
# Complete sandboxed production signing/HTTP verification entrypoints, not live devices.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
cfg=$repo/lucky-feed.json
arch=$(jq -r .arch "$cfg")
D=$(mktemp -d); trap 'if [[ -n "${pid:-}" ]]; then kill "$pid" || :; fi; rm -rf -- "$D"' EXIT
umask 077; cd "$D"
mkdir -p incoming payload/etc/config web root/etc/apk/repositories.d
printf 'example user data\n' > payload/etc/config/lucky
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:prime256v1 -out ephemeral.pem
openssl pkey -in ephemeral.pem -pubout -out test.pub
for tuple in "lucky $(jq -r '.core+"-r"+(.package_release|tostring)' "$cfg") $arch" "luci-app-lucky $(jq -r .luci "$cfg") noarch" "luci-i18n-lucky-zh-cn 1.0-r1 noarch"; do
  read -r n v a <<< "$tuple"
  "$APK" mkpkg -I "name:$n" -I "version:$v" -I "arch:$a" -I "description:Feed validation fixture" -F "$D/payload" -o "$D/incoming/$n-$v.apk"
done
runpublish() { bash "$repo/tools/lucky/publish.sh" "$D/web" "$D/incoming" "$cfg" "$D/ephemeral.pem" "$D/test.pub"; }
runpublish; runpublish
python3 -u -c 'import http.server,os; os.chdir("web"); s=http.server.ThreadingHTTPServer(("127.0.0.1",0),http.server.SimpleHTTPRequestHandler); open("../port","w").write(str(s.server_port));s.serve_forever()' > http.log 2>&1 &
pid=$!; for i in {1..50}; do [[ -s port ]] && break; sleep .1; done
url="http://127.0.0.1:$(cat port)/$arch/packages.adb"
bash "$repo/tools/lucky/verify-http.sh" "$url" "$D/test.pub" "$cfg"
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:prime256v1 -out wrong.pem
openssl pkey -in wrong.pem -pubout -out wrong.pub
if bash "$repo/tools/lucky/verify-http.sh" "$url" "$D/wrong.pub" "$cfg"; then echo 'incorrect key accepted';exit 1;fi
export LUCKY_APK_PUBLIC_KEY=$(cat test.pub)
bash "$repo/tools/lucky/install.sh" install "$D/root"
touch root/etc/apk/repositories.d/distfeeds.list
bash "$repo/tools/lucky/install.sh" check "$D/root"
echo 'https://downloads.immortalwrt.org/snapshots/packages/aarch64_cortex-a53/lucky/packages.adb' >root/etc/apk/repositories.d/distfeeds.list
if bash "$repo/tools/lucky/install.sh" check "$D/root"; then echo 'legacy feed accepted';exit 1;fi
echo 'PASS: exact signing entrypoint, immutable same-version reuse, named HTTPS-layout update/fetch, wrong-key refusal, image key and legacy-feed checks'
