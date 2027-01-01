#!/bin/bash
# Native ARM64 rpcd method registration and ACL scopes, no optical interface.
set -euo pipefail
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
cp "$repo/overlay/usr/libexec/rpcd/ponwrt.diagnostics" "$R/usr/libexec/rpcd/"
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
for i in {1..50};do C /bin/ubus list ponwrt.diagnostics 2>/dev/null | grep -qx ponwrt.diagnostics && break;sleep .1;done
C /bin/ubus -v list ponwrt.diagnostics | grep -q '"vlan_predict":'
C /bin/ubus -v list ponwrt.diagnostics | grep -q '"vlan_predict_probe":'
for role in editor viewer;do
 sid=$(C /bin/ubus call session login "{\"username\":\"$role\",\"password\":\"graphite-fixture-only\"}" | python3 -c 'import json,sys;print(json.load(sys.stdin)["ubus_rpc_session"])')
 for method in vlan_predict vlan_predict_probe vlan_probe;do
  access=$(C /bin/ubus call session access "{\"ubus_rpc_session\":\"$sid\",\"scope\":\"ubus\",\"object\":\"ponwrt.diagnostics\",\"function\":\"$method\"}" | python3 -c 'import json,sys;print(json.load(sys.stdin)["access"])')
  if [[ "$role" == editor && "$method" != vlan_probe ]];then [[ "$access" == True ]];else [[ "$access" == False ]];fi
 done
done
echo 'PASS native ARM64 rpcd registered prediction methods with editor-only Basic WAN + setup ACL; arbitrary diagnostic probe not granted.'
INNS
