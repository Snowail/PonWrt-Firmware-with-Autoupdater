#!/bin/bash
# Optional actual host-kernel test; only a disposable network namespace.
# Pass a native nft executable path (or leave default). No host/router writes.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "requires root for disposable network namespace" >&2; exit 2; }
N=$(realpath "$(command -v "${1:-nft}")"); R=$(cd "$(dirname "$0")/.." && pwd)
out=${2:-}
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
unshare -n bash -euo pipefail -s "$N" "$R" "$tmp" <<'INNS'
N=$1; R=$2; T=$3
{
 echo 'table inet fw4 {'
 cat "$R/overlay/usr/share/ponwrt/guest-guard.nft"
 # Simulate an actual global input include; these guards must run first.
 echo ' chain accept_to_wan { oifname "pppoe-wan" accept; }'
 echo ' chain input { type filter hook input priority 0; policy drop; udp dport 9993 accept; }'
 echo ' chain forward { type filter hook forward priority 0; policy drop; }'
 echo '}'
} > "$T/guard.nft"
"$N" -c -f "$T/guard.nft"
"$N" -f "$T/guard.nft"
"$N" -j list table inet fw4 > "$T/nft.json"
python3 - "$T/nft.json" <<'PY'
import json,sys
rows=json.load(open(sys.argv[1]))['nftables']
chains={r['chain']['name']:r['chain'] for r in rows if 'chain' in r}
assert chains['pw_guest_guard_input']['prio']==-5<chains['input']['prio']
assert chains['pw_guest_guard_forward']['prio']==-5<chains['forward']['prio']
assert len([r for r in rows if r.get('rule',{}).get('chain','').startswith('pw_guest_guard_')])==10
PY
# Native fw4 reload may have no WAN device; its accept_to_wan chain must
# still exist because guest forwarding references it. Empty chain is valid
# and guest egress then hits the unconditional drop, not an empty set macro.
"$N" flush chain inet fw4 accept_to_wan
"$N" -j list chain inet fw4 accept_to_wan >/dev/null
echo 'PASS actual isolated nftables guard syntax, ordered base hooks, rule count and empty-WAN chain.'
INNS
if [ -n "$out" ]; then cp "$tmp/nft.json" "$out"; fi
