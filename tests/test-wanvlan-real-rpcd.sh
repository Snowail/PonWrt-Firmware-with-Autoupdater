#!/bin/bash
# Integration test on a DISPOSABLE COPY of the assembled ARM64 rootfs. Needs
# network, mount and PID isolation; never run on a router. No WAN probe.
set -euo pipefail
umask 077
repo=$(cd "$(dirname "$0")/.." && pwd)
src=$(realpath "${1:?path to extracted offline ARM64 rootfs}")
qemu=$(realpath "${2:?path to static qemu-aarch64}")
[ "$src" != "/" ] && [ "$(uname -m)" = x86_64 ] && [ -f "$src/etc/ponwrt-version" ]
[ -x "$qemu" ] && [ -f "$src/usr/libexec/ponwrt-wanvlan.lua" ] && [ -f "$src/usr/libexec/rpcd/ponwrt.wanvlan" ]
t=$(mktemp -d); trap 'rm -rf -- "$t"' EXIT
R="$t/root"
cp -a --reflink=auto "$src" "$R"
cp "$qemu" "$R/qemu"
touch "$R/.ponwrt-wanvlan-ci"
cp "$repo/tests/test-wanvlan-real-rpcd.lua" "$R/verify.lua"
cat > "$R/etc/config/network" <<'UCIEND'
config device 'devlan'
 option name 'br-lan'
 option type 'bridge'
 list ports 'lan1'
config interface 'lan'
 option proto 'static'
 option device 'br-lan'
 option ipaddr '192.0.2.1'
 option netmask '255.255.255.0'
 option ip6ifaceid '::1'
 option ip6assign '60'
config globals 'globals'
 option ula_prefix 'fd12:3456:789a::/48'
config interface 'wan'
 option proto 'pppoe'
 option device 'pon0'
 option username 'fixture-user'
 option password 'fixture-private'
config interface 'wan6'
 option proto 'dhcpv6'
 option device 'pon0'
 option delegate '1'
 option reqprefix '56'
 option sourcefilter '0'
UCIEND
cat > "$R/etc/config/dhcp" <<'UCIEND'
config dhcp 'lan'
 option interface 'lan'
 option dhcpv4 'server'
 option dhcpv6 'disabled'
 option start '100'
 option limit '150'
 option force '1'
 option ra 'server'
 option ra_slaac '1'
config host 'fixture'
 option ip '192.0.2.2'
 list mac '02:00:00:00:00:01'
UCIEND
cat > "$R/etc/config/firewall" <<'UCIEND'
config defaults 'defaults'
 option input 'REJECT'
 option output 'ACCEPT'
 option forward 'REJECT'
 option flow_offloading '1'
config zone 'lan'
 option name 'lan'
 list network 'lan'
 option input 'ACCEPT'
 option output 'ACCEPT'
 option forward 'ACCEPT'
config zone 'wan'
 option name 'wan'
 list network 'wan'
 list network 'wan6'
 option input 'REJECT'
 option output 'ACCEPT'
 option forward 'REJECT'
 option masq '1'
UCIEND
ns=(-nmpf)
[ "$(id -u)" = 0 ] || ns=(-Urnmpf)
unshare "${ns[@]}" bash -euo pipefail -s -- "$R" <<'INNS'
R=$1
test "$(id -u)" = 0 && test -f "$R/.ponwrt-wanvlan-ci"
mount --make-rprivate /
mkdir -p "$R"/{proc,sys/class/net/pon0,var/run/ubus,var/run/rpcd,var/lock,dev}
for f in null random urandom; do touch "$R/dev/$f"; mount --bind "/dev/$f" "$R/dev/$f"; done
mount -t proc -o nosuid,nodev,noexec proc "$R/proc"
C(){ chroot "$R" /qemu "$@"; }
C /sbin/ubusd -s /var/run/ubus/ubus.sock >"$R/ubusd.log" 2>&1 & p=$!
trap 'kill "$p" "${q:-}" 2>/dev/null || true' EXIT
for i in {1..50}; do [ -S "$R/var/run/ubus/ubus.sock" ] && break; sleep .1; done
if [ ! -S "$R/var/run/ubus/ubus.sock" ]; then cat "$R/ubusd.log" >&2; exit 1; fi
C /sbin/rpcd -s /var/run/ubus/ubus.sock -t 30 >"$R/rpcd.log" 2>&1 & q=$!
for i in {1..50}; do C /bin/ubus list uci 2>/dev/null | grep -qx uci && break; sleep .15; done
C /bin/ubus list uci | grep -qx uci || { cat "$R/rpcd.log" >&2; exit 1; }
C /usr/bin/lua5.1 /verify.lua
INNS
