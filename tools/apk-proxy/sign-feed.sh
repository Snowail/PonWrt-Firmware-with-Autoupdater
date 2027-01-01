#!/usr/bin/env bash
# The local-only signing identity is disposed immediately after the full feed.
set -euo pipefail
ib=${1:?}; stage=${2:?}
apk="$ib/staging_dir/host/bin/apk"
# Retain the normal image's signed package index; imported packages alone get a fresh
# ephemeral assembly key whose public half is trusted ONLY by Image Builder.
key="$stage/private.pem"; (umask 077; openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:prime256v1 -out "$key")
trap 'rm -f "$key"' EXIT
openssl pkey -in "$key" -pubout -out "$stage/keys/proxy-assembly.pem"
for f in "$stage/feed/"*.apk; do
  "$apk" adbsign --allow-untrusted --reset-signatures --sign-key "$key" "$f"
  "$apk" --keys-dir "$stage/keys" verify "$f"
done
"$apk" --keys-dir "$stage/keys" mkndx --sign-key "$key" --output "$stage/feed/packages.adb" "$stage/feed/"*.apk
"$apk" --keys-dir "$stage/keys" verify "$stage/feed/packages.adb"
cp "$stage/keys/proxy-assembly.pem" "$ib/keys/ponwrt-proxy-assembly.pem"
python3 - "$ib/Makefile" "$stage/feed/packages.adb" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text();marker='--repository $(PACKAGE_DIR)/packages.adb'
assert s.count(marker)==1
p.write_text(s.replace(marker,marker+" --repository "+sys.argv[2]))
PY

# Dual-mode assembly: select the original profile with trusted indexes, then
# generate the lock from those exact selected owners. Re-sign the final index
# under the same ephemeral key before returning to the final solver pass.
if [[ "$#" -gt 2 ]]; then
  shift 2
  "$@"
  mapfile -t locks < <(find "$stage/feed" -maxdepth 1 -type f -name 'ponwrt-firmware-lock-*.apk')
  [[ ${#locks[@]} == 1 ]]
  "$apk" adbsign --allow-untrusted --reset-signatures --sign-key "$key" "${locks[0]}"
  "$apk" --keys-dir "$stage/keys" verify "${locks[0]}"
  "$apk" --keys-dir "$stage/keys" mkndx --sign-key "$key" --output "$stage/feed/packages.adb" "$stage/feed/"*.apk
  "$apk" --keys-dir "$stage/keys" verify "$stage/feed/packages.adb"
fi
