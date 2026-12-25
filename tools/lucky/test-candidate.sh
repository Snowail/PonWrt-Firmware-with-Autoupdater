#!/usr/bin/env bash
# Test-sign the actual selected candidate APKs before loading production key.
set -Eeuo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
cfg=$(realpath "${1:?}")
incoming=$(realpath "${2:?}")
: "${APK:?}"
D=$(mktemp -d)
pid=
trap 'if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || :; wait "$pid" 2>/dev/null || :; fi; rm -rf -- "$D"' EXIT
umask 077; cd "$D"
mkdir -p feed trusted wrong
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:prime256v1 -out disposable.pem
openssl pkey -in disposable.pem -pubout -out trusted/lucky.pem
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:prime256v1 -out other.pem
openssl pkey -in other.pem -pubout -out wrong/lucky.pem
bash "$repo/tools/lucky/publish.sh" "$D/feed" "$incoming" "$cfg" "$D/disposable.pem" "$D/trusted/lucky.pem"
python3 -u - <<'PY' >http.log 2>&1 &
import http.server,os
os.chdir('feed')
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),http.server.SimpleHTTPRequestHandler)
open('../port','w').write(str(srv.server_port));srv.serve_forever()
PY
pid=$!
for i in {1..100}; do [[ -s port ]] && break; sleep .1; done
arch=$(jq -er .arch "$cfg")
url="http://127.0.0.1:$(cat port)/$arch/packages.adb"
bash "$repo/tools/lucky/verify-http.sh" "$url" "$D/trusted/lucky.pem" "$cfg"
if "$APK" --keys-dir "$D/wrong" verify "$D/feed/$arch/packages.adb"; then
    echo 'Wrong test signing key accepted' >&2;exit 1
fi
echo 'Actual selected candidate APKs signed and verified over HTTP with disposable key.'
