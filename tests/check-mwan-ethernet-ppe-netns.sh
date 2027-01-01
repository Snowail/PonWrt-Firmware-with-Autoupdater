#!/bin/sh
# Nonhardware parser and marked FIB qualification in a throwaway user/netns.
# Run from this worktree with explicit paths to cached host Lua and nft.
set -eu
: "${LUA:=lua5.1}" "${NFT:=nft}"
"$LUA" tests/test-mwan-ethernet-ppe.lua
# Preserve and report the full-rule result: ordinary WSL does not provide the
# flowtable kernel hook. Strip ONLY flowtable/action for native filter validation.
sed '/^ flowtable /d;s/ flow add @ft$/ counter/' /tmp/graphite-wan2-lan2.nft > /tmp/graphite-wan2-lan2-parser.nft
export NFT
unshare -Urn sh -eu -c '
 ip link add br-lan type bridge
 ip link add lan1 type veth peer name client
 ip link add lan2 type veth peer name upstream
 ip link add pon0 type veth peer name optical
 ip link set lan1 master br-lan
 for n in br-lan lan1 lan2 pon0 client upstream optical; do ip link set "$n" up; done
 ip addr add 10.0.0.1/24 dev br-lan
 ip addr add 192.168.83.2/24 dev lan2
 ip route add default via 192.168.83.1 dev lan2 onlink table 18102
 ip rule add pref 18102 fwmark 0x20000/0xff0000 table 18102
 # Representative marked FIB lookup; kernel nft requires additional conntrack
 # source and opposite-ingress arguments not available through this host test.
 # It must not resolve to WAN2 or an unrelated default.
 if ip route get 10.0.0.2 mark 0x20000 oif br-lan >/tmp/graphite-wan2-before; then
  if grep -q "dev br-lan table 18102" /tmp/graphite-wan2-before; then
   echo unexpected existing marked LAN route >&2; exit 1
  fi
 fi
 ip route get 10.0.0.2 mark 0x20000 | grep -q "dev lan2 table 18102"
 ip route replace 10.0.0.0/24 dev br-lan scope link table 18102
 ip route get 10.0.0.2 mark 0x20000 oif br-lan | tee /tmp/graphite-wan2-reverse
 grep -q "dev br-lan table 18102" /tmp/graphite-wan2-reverse
 ip route get 198.19.0.99 mark 0x20000 | grep -q "dev lan2 table 18102"
 "$NFT" -c -f /tmp/graphite-wan2-lan2-parser.nft
 echo "Native filter parser and marked FIB checks passed."
 if "$NFT" -c -f /tmp/graphite-wan2-lan2.nft; then
  echo "Full flowtable netlink check accepted; no hardware proof."
 else
  echo "Full flowtable netlink check not accepted (kernel support or device scope); no runtime/hardware claim."
 fi
'
