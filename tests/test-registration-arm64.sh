#!/bin/bash
# Native ARM64 rpcd method registration and ACL scopes, no optical interface.
set -euo pipefail
umask 077
[[ $# == 2 ]]
repo=$(cd "$(dirname "$0")/.." && pwd)
src=$(realpath "$1");qemu=$(realpath "$2")
[[ "$src" != / && -x "$qemu" && -x "$src/sbin/rpcd" && "$(uname -m)" == x86_64 ]]
t=$(mktemp -d);trap 'rm -rf -- "$t"' EXIT
R=$t/root
mkdir -p "$R"/{usr,usr/bin,usr/libexec/rpcd,usr/share/rpcd/acl.d,etc/config,var/run/ubus,var/run/rpcd,var/lock,proc,dev}
cp -a --reflink=auto "$src"/{lib,bin,sbin} "$R/"
cp -a --reflink=auto "$src/usr/lib" "$R/usr/"
cp -a "$src/usr/bin/lua5.1" "$R/usr/bin/"
cp -a "$src/etc/passwd" "$src/etc/group" "$R/etc/"
cp "$qemu" "$R/qemu"

mkdir -p "$R/sys/class/net/pon0" "$R/tmp/.uci" "$R/usr/share/ponwrt"
dt="$R/sys/firmware/devicetree/base/soc"
mkdir -p "$dt/ethernet@1fb64000" "$dt/i2c@1/optical-front-end@50"
printf 'airoha,an7581-xpon-mac\0' > "$dt/ethernet@1fb64000/compatible"
printf '\0\0\0\x21' > "$dt/ethernet@1fb64000/optical-front-end"
printf '\0\0\0\x21' > "$dt/i2c@1/optical-front-end@50/phandle"
printf 'airoha,en7572\0' > "$dt/i2c@1/optical-front-end@50/compatible"

for name in pon-auth-mode-control-v1 pon-auth-mode-daemon-v1;do printf '1\n' > "$R/usr/share/ponwrt/$name";chmod 644 "$R/usr/share/ponwrt/$name";done
cp "$repo/overlay/usr/libexec/rpcd/ponwrt.wanvlan" "$R/usr/libexec/rpcd/"
cp "$repo/overlay/usr/libexec/ponwrt-wanvlan.lua" "$R/usr/libexec/"
cp "$repo/overlay/usr/lib/lua/luci/ponwrt_registration.lua" "$R/usr/lib/lua/luci/"
cp "$repo/tests/test-registration-arm64.lua" "$R/verify.lua"
cat > "$R/etc/config/network" <<CFG
config interface 'lan'
 option device 'br-lan'
CFG
cat > "$R/etc/config/pon" <<CFG
config xpon 'line0'
 option device 'pon0'
 option mode 'xgspon'
 option serial_number 'VEND01020304'
 option registration_id 'fixture-old'
config omci 'line0_omci'
 option line 'line0'
 option device 'omci0'
 option loid 'fixture-loid'
 option loid_password 'fixture-pw'
 option vendor_id 'SAME'
config oam 'line0_oam'
 option line 'line0'
 option device 'oam0'
 option operator 'ctc'
 option loid 'epon-old'
CFG
cp "$repo/overlay/usr/share/rpcd/acl.d/luci-app-ponwrt-basic-wan.json" "$repo/overlay/usr/share/rpcd/acl.d/luci-app-ponwrt-setup.json" "$R/usr/share/rpcd/acl.d/"
pw=$(openssl passwd -1 -salt fixture 'graphite-fixture-only')
cat > "$R/etc/config/rpcd" <<CFG
config rpcd
 option socket /var/run/ubus/ubus.sock
 option timeout 30
config login
 option username 'editor'
 option password '$pw'
 list read 'luci-app-ponwrt-basic-wan'
 list read 'luci-app-ponwrt-setup'
 list write 'luci-app-ponwrt-basic-wan'
 list write 'luci-app-ponwrt-setup'
config login
 option username 'viewer'
 option password '$pw'
 list read 'luci-app-ponwrt-basic-wan'
 list read 'luci-app-ponwrt-setup'
CFG
touch "$R/dev/null" "$R/dev/urandom" "$R/fixture-only"
unshare -Urnmpf bash -euo pipefail -s -- "$R" <<'INNS'
R=$1
[[ -f "$R/fixture-only" && "$(id -u)" == 0 ]]
mount --make-rprivate /
mount --bind /dev/null "$R/dev/null"
mount --bind /dev/urandom "$R/dev/urandom"
mount -t proc proc "$R/proc"
C(){ chroot "$R" /qemu "$@"; }
C /sbin/ubusd -s /var/run/ubus/ubus.sock >"$R/ubusd.log" 2>&1 & p=$!
trap 'rc=$?; if [[ $rc != 0 ]];then cat "$R/ubusd.log" "$R/rpcd.log" >&2;fi;kill "$p" "${q:-}" 2>/dev/null || true' EXIT
for i in {1..50};do [[ -S "$R/var/run/ubus/ubus.sock" ]] && break;sleep .1;done
[[ -S "$R/var/run/ubus/ubus.sock" ]] || { cat "$R/ubusd.log";exit 1; }
C /sbin/rpcd -s /var/run/ubus/ubus.sock -t 30 >"$R/rpcd.log" 2>&1 & q=$!

for i in {1..50};do C /bin/ubus list ponwrt.wanvlan 2>/dev/null | grep -qx ponwrt.wanvlan && break;sleep .1;done
C /bin/ubus -v list ponwrt.wanvlan | grep -q '"registration_status":'
C /bin/ubus -v list ponwrt.wanvlan | grep -q '"registration_save":'
for role in editor viewer;do
 sid=$(C /bin/ubus call session login "{\"username\":\"$role\",\"password\":\"graphite-fixture-only\"}" | python3 -c 'import json,sys;print(json.load(sys.stdin)["ubus_rpc_session"])')
 for method in registration_status registration_save;do
 result=$(C /bin/ubus call session access "{\"ubus_rpc_session\":\"$sid\",\"scope\":\"ubus\",\"object\":\"ponwrt.wanvlan\",\"function\":\"$method\"}" | python3 -c 'import json,sys;print(json.load(sys.stdin)["access"])')
 if [[ "$role" == editor || "$method" == registration_status ]];then [[ "$result" == True ]];else [[ "$result" == False ]];fi
 done
done
C /usr/bin/lua5.1 /verify.lua
INNS
