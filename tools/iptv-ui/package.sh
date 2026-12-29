#!/usr/bin/env bash
# Build just the two architecture-independent IPTV packages; the caller signs
# them and the local index with the ephemeral ImageBuilder key before use.
set -euo pipefail
ib=$(realpath "${1:?ImageBuilder}"); stage=$(realpath -m "${2:?new staging directory}")
feed=$(realpath "${3:?local feed}"); translator=${4:-}
host="$ib/staging_dir/host"
for f in "$host/bin/po2lmo" "$ib/staging_dir/hostpkg/bin/po2lmo" "$translator"; do
    if [[ -n "$f" && -x "$f" ]]; then translator=$(realpath "$f"); break; fi
done
[[ -x "$translator" && ! -e "$stage" ]]
mkdir -m 0755 "$stage"
python3 "$(dirname "$0")/package.py" "$ib" "$stage" "$feed" "$translator"
