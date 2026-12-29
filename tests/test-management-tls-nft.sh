#!/bin/bash
# Optional real-kernel nft formatting/lifecycle proof. Run only on isolated
# Linux CI with native nft installed and sudo/root for network namespaces.
# Does not touch the host network namespace or any hardware.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "requires root for disposable network namespace" >&2; exit 2; }
command -v nft >/dev/null; command -v unshare >/dev/null
R=$(realpath "${1:?extracted ARM64 rootfs}"); Q=$(realpath "${2:?static qemu-aarch64}")
repo=$(cd "$(dirname "$0")/.." && pwd)
unshare -n bash -euo pipefail -s "$R" "$Q" "$repo" <<'INNS'
R=$1;Q=$2;repo=$3;cd "$repo"
T=$(mktemp -d);trap 'rm -rf "$T"' EXIT
export LUA_PATH="$repo/overlay/usr/lib/lua/?.lua;$R/usr/lib/lua/?.lua;;" LUA_CPATH="$R/usr/lib/lua/?.so;;"
L(){ "$Q" -L "$R" "$R/usr/bin/lua5.1" "$@"; }
L -e 'print(require("luci.ponwrt_tls").guard_text({"10.0.0.1","fd00::1"},false))' > "$T/guard"
nft -c -f "$T/guard";nft -f "$T/guard";nft -nn list table inet ponwrt_mgmt_tls > "$T/actual"
TLS_NFT="$T/actual" L -e 'local m=require("luci.ponwrt_tls");local f=assert(io.open(os.getenv("TLS_NFT")));local g=assert(m.guard_parse(f:read("*a")));assert(m.cover(g,{"10.0.0.1","fd00::1"}) and #g==2)'
# Native fw4 reload performs its own independent table flush/rebuild.
nft add table inet fw4;nft flush table inet fw4;nft -nn list table inet ponwrt_mgmt_tls > "$T/reload";cmp "$T/actual" "$T/reload"
L -e 'print(require("luci.ponwrt_tls").guard_text({"10.0.0.1","10.0.0.2","fd00::1"},true))' > "$T/new"
nft -c -f "$T/new";nft -f "$T/new";nft -nn list table inet ponwrt_mgmt_tls > "$T/actual"
TLS_NFT="$T/actual" L -e 'local m=require("luci.ponwrt_tls");local f=assert(io.open(os.getenv("TLS_NFT")));local g=assert(m.guard_parse(f:read("*a")));assert(m.cover(g,{"10.0.0.1","10.0.0.2","fd00::1"}) and #g==3)'
nft add rule inet ponwrt_mgmt_tls ponwrt_input tcp dport 443 accept
nft -nn list table inet ponwrt_mgmt_tls > "$T/actual"
TLS_NFT="$T/actual" L -e 'local m=require("luci.ponwrt_tls");local f=assert(io.open(os.getenv("TLS_NFT")));assert(not m.guard_parse(f:read("*a")))'
echo 'PASS actual native nft kernel table construction, exact rule parser, atomic address union replacement, unrelated fw4 reload separation and unexpected rule rejection.'
INNS
