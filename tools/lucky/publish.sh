#!/usr/bin/env bash
# Worktree is an independently checked-out orphan feed branch (private key is never there).
set -euo pipefail
set +x
work=${1:?}; inputs=${2:?}; cfg=${3:?}; key=${4:?}; pub=${5:?}
repo=$(cd "$(dirname "$0")/../.." && pwd)
dest="$work/$(jq -er .arch "$cfg")"; mkdir -p "$dest"
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/keys" "$tmp/selected"
openssl pkey -in "$key" -pubout -out "$tmp/keys/lucky.pem"
cmp "$pub" "$tmp/keys/lucky.pem"
if [[ -e "$dest/packages.adb" ]]; then
  # Refuse silent rotation: old clients must be able to verify a new set.
  "$APK" --keys-dir "$tmp/keys" verify "$dest/packages.adb"
  cmp "$dest/ponwrt-lucky-v1.pem" "$pub"
fi
python3 - "$repo" "$cfg" "$inputs" "$tmp/selected" <<'PY'
import sys, json, shutil
from pathlib import Path
sys.path.insert(0, sys.argv[1] + '/tools/lucky')
from packages import packages
for f in packages(json.loads(Path(sys.argv[2]).read_text()), Path(sys.argv[3])).values():
    shutil.copyfile(f, Path(sys.argv[4]) / f.name)
PY
python3 "$repo/tools/lucky/check-metadata.py" "$cfg" "$tmp/selected" "$APK"
current=()
for f in "$tmp/selected/"*.apk; do
  name=${f##*/}; target="$dest/$name"
  "$APK" adbsign --allow-untrusted --reset-signatures --sign-key "$key" "$f"
  "$APK" --keys-dir "$tmp/keys" verify "$f"
  if [[ -e "$target" ]]; then
    "$APK" --keys-dir "$tmp/keys" verify "$target"
    # Compare independently verified ADB metadata (including script and payload
    # hashes), not randomized ECDSA signatures. Never overwrite a version.
    "$APK" adbdump --format json "$target" > "$tmp/old.json"
    "$APK" adbdump --format json "$f" > "$tmp/new.json"
    cmp "$tmp/old.json" "$tmp/new.json" || { echo "Version collision: $name" >&2; exit 1; }
  else
    cp "$f" "$target"
  fi
  current+=("$target")
done
"$APK" --keys-dir "$tmp/keys" mkndx --sign-key "$key" --pkgname-spec '${name}-${version}.apk' --output "$dest/packages.adb" "${current[@]}"
"$APK" --keys-dir "$tmp/keys" verify "$dest/packages.adb"
cp "$pub" "$dest/ponwrt-lucky-v1.pem"
(cd "$dest"; sha256sum packages.adb *.apk ponwrt-lucky-v1.pem > sha256sums)
