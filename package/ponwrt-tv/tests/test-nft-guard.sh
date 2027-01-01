#!/bin/sh
# Execute ONLY in a new disposable network namespace. No host/router rule edits.
set -eu
repo=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT INT TERM
python3 - "$repo/root/usr/libexec/ponwrt-tv-service" "$work/rules.nft" <<'PY'
import sys,pathlib,re
s=pathlib.Path(sys.argv[1]).read_text()
rules=s.split('nft -f - <<NFT\n',1)[1].split('\nNFT',1)[0].replace('$addr','192.168.40.1').replace('$cidr','192.168.40.0/24')
assert 'ip daddr 192.168.40.1 tcp dport 8443' in rules and rules.count(' drop')==3 and 'meta nfproto ipv6 tcp dport 8443 drop' in rules
pathlib.Path(sys.argv[2]).write_text(rules+'\n')
PY
# Failure to create new isolated netns must stop; absolutely no fallback to host.
unshare -n /bin/sh -eu -c '
 nft -f "$1/rules.nft"
 nft -j list table inet ponwrt_tv > "$1/first.json"
 nft -j list table inet ponwrt_tv > "$1/second.json"
 cmp "$1/first.json" "$1/second.json"
 python3 - "$1/first.json" <<PY
import sys,json
items=json.load(open(sys.argv[1]))["nftables"]
chain=next(x["chain"] for x in items if "chain" in x)
assert chain["hook"]=="input" and chain["prio"]==-50 and chain["policy"]=="accept"
rules=[x["rule"] for x in items if "rule" in x]
assert len(rules)==3 and all(any("drop" in e for e in r["expr"]) for r in rules)
PY
 nft add rule inet ponwrt_tv lan_guard counter
 nft -j list table inet ponwrt_tv > "$1/modified.json"
 ! cmp -s "$1/first.json" "$1/modified.json"
 nft delete table inet ponwrt_tv
 ! nft list table inet ponwrt_tv >/dev/null 2>&1
 echo "PASS native isolated nft guard syntax/hook/early drop/hash ownership"
' sh "$work"
