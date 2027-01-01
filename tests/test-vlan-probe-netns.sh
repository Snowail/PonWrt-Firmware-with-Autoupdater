#!/bin/bash
# SPDX-License-Identifier: MIT
# Usage: sudo tests/test-vlan-probe-netns.sh /absolute/path/to/host-binary
set -euo pipefail
test "$(id -u)" = 0
test -x "$1"
script="$(realpath "$(dirname "$0")/test-vlan-probe-netns.py")"
binary="$(realpath "$1")"
unshare -nm bash -eu -c '
 test "$(ip -o link show | wc -l)" = 1
 mount --make-rprivate /
 mount -t sysfs sysfs /sys
 ip link add pon0 type veth peer name sender0
 ip link set pon0 up
 ip link set sender0 up
 ip link add link sender0 name sender0.99 type vlan id 99
 ip link set sender0.99 up
 python3 "$1" "$2"
' _ "$script" "$binary"
