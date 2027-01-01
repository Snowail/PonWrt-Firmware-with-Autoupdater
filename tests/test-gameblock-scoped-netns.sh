#!/bin/bash
set -eu
# Inputs are existing native Linux nft/conntrack tools (or extracted package
# binaries) plus the exact built ARM64 image root and qemu. All interfaces and
# firewall operations run only inside a private user+net namespace.
if [ "${1:-}" != '--inside' ];then
 [ "$#" -eq 4 ] || { echo "Usage: $0 ROOTFS QEMU NATIVE_NFT NATIVE_CONNTRACK";exit 2; }
 R=$(realpath "$1"); Q=$(realpath "$2"); NFT=$(realpath "$3"); CT=$(realpath "$4")
 qa=$(mktemp -d)
 trap 'find "$qa" -mindepth 1 -maxdepth 1 -type f -delete; rmdir "$qa"' EXIT
 script=$(realpath "$0")
 # Generate the exact production resolver config and both nft rules using the
 # actual shipped policy compiler and target luci.ip.
 env -u LD_LIBRARY_PATH GB_ROOT="$R" GB_TMP="$qa" "$Q" -L "$R" "$R/usr/bin/lua5.1" -e 'local root=os.getenv("GB_ROOT");local tmp=os.getenv("GB_TMP");package.cpath=root.."/usr/lib/lua/?.so;"..package.cpath;package.path="overlay/usr/lib/lua/?.lua;"..package.path;local M=require("luci.ponwrt_gameblock_matrix");local I=require("luci.ip");local c=M.defaults();c.rows[1].enabled=true;c.rows[1].domains={"test.example"};c.allow={"connect.test.example"};c.scope="devices";c.devices={"02:00:00:00:00:11"};local p=M.compile(c,I);local function save(n,s)local f=assert(io.open(tmp.."/"..n,"w"));f:write(s);f:close()end;save("native-dnsmasq.conf",M.scoped_conf(p,"root",tmp.."/test-dnsmasq.pid"));save("mac-only.nft",p.nft);c.devices={"192.0.2.22","2001:db8:1::22"};save("ip-only.nft",M.compile(c,I).nft)'
 unshare -Urn bash "$script" --inside "$qa" "$Q" "$R" "$NFT" "$CT"
 exit
fi
qa=$2;Q=$3;R=$4;NFT=$5;CT=$6
repo=$(cd "$(dirname "$0")/.." && pwd)
pids=()
trap 'for p in "${pids[@]}";do kill "$p" 2>/dev/null || :;done' EXIT
ip link set lo up;ip link add br-lan type bridge;ip link set br-lan up
ip addr add 192.0.2.1/24 dev br-lan;ip -6 addr add 2001:db8:1::1/64 dev br-lan nodad
for n in 11 22;do
 unshare -n sleep 180 & pid=$!;pids+=("$pid");sleep .1
 ip link add host$n type veth peer name dev$n
 ip link set host$n master br-lan;ip link set host$n up;ip link set dev$n netns "$pid"
 nsenter -t "$pid" -n ip link set dev$n address "02:00:00:00:00:$n"
 nsenter -t "$pid" -n ip link set dev$n up
 nsenter -t "$pid" -n ip addr add "192.0.2.$n/24" dev dev$n
 nsenter -t "$pid" -n ip -6 addr add "2001:db8:1::$n/64" dev dev$n nodad
done
p1=${pids[0]};p2=${pids[1]}
cat >"$qa/native-main.conf" <<EOF
port=53
interface=br-lan
bind-dynamic
no-resolv
no-hosts
cache-size=0
user=root
pid-file=$qa/test-main.pid
address=/#/192.0.2.123
address=/#/2001:db8:1::123
EOF
# No-daemon only in rootless test namespace: setgroups is denied here; runtime
# platform uses default privilege-dropping daemon in its own verified instance.
env -u LD_LIBRARY_PATH "$Q" -L "$R" "$R/usr/sbin/dnsmasq" --no-daemon --log-facility=- --conf-file="$qa/native-main.conf" >"$qa/main.log" 2>&1 & pids+=("$!")
env -u LD_LIBRARY_PATH "$Q" -L "$R" "$R/usr/sbin/dnsmasq" --no-daemon --log-facility=- --conf-file="$qa/native-dnsmasq.conf" >"$qa/scope.log" 2>&1 & pids+=("$!")
sleep 1
"$NFT" -f "$qa/mac-only.nft"
query(){ local pid=$1;shift;nsenter -t "$pid" -n python3 "$repo/tests/gameblock-dnsquery.py" "$@";}
for proto in udp tcp;do
 for host in 192.0.2.1 2001:db8:1::1;do
  query "$p1" "$host" test.example 1 "$proto" 0.0.0.0
  query "$p1" "$host" test.example 28 "$proto" ::
  query "$p1" "$host" connect.test.example 1 "$proto" 192.0.2.123
  query "$p2" "$host" test.example 1 "$proto" 192.0.2.123
  query "$p2" "$host" test.example 28 "$proto" 2001:db8:1::123
 done
done
query "$p1" 192.0.2.1 test.example 1 udp 0.0.0.0 42001
"$NFT" delete table inet ponwrt_fwupdate
for family in ipv4 ipv6;do for proto in udp tcp;do "$CT" -D -f "$family" -p "$proto" --orig-port-dst 53 --reply-port-src 53553 2>&1 || :;done;done
query "$p1" 192.0.2.1 test.example 1 udp 192.0.2.123 42001
for proto in udp tcp;do for host in 192.0.2.1 2001:db8:1::1;do query "$p1" "$host" test.example 1 "$proto" 192.0.2.123;done;done
"$NFT" -f "$qa/ip-only.nft"
for proto in udp tcp;do for host in 192.0.2.1 2001:db8:1::1;do query "$p2" "$host" test.example 1 "$proto" 0.0.0.0;query "$p1" "$host" test.example 1 "$proto" 192.0.2.123;done;done
echo "PASS isolated native ARM64 DNSmasq + real nft scope v4/v6 UDP/TCP, bypass allowed child, unselected unaffected, disable restores DNS"
