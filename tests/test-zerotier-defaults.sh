#!/bin/sh
# Exact ARM64 BusyBox executes source with only fixed path substituted to scratch.
set -eu
[ "$#" = 3 ] || { echo 'usage: test-zerotier-defaults.sh ROOTFS QEMU OVERLAY' >&2; exit 2; }
r=$(realpath "$1");q=$(realpath "$2");o=$(realpath "$3")
grep -Fxq '/etc/config/' "$r/lib/upgrade/keep.d/base-files"
d=$(mktemp -d);trap 'rm -rf "$d"' EXIT
sed "s|p=/etc/config/ponwrt_zt|p=$d/ponwrt_zt|" "$o/etc/uci-defaults/55-ponwrt-zerotier" > "$d/default.sh"
run(){ "$q" -L "$r" "$r/bin/busybox" sh "$d/default.sh"; }
run; [ -f "$d/ponwrt_zt" ]; [ "$(stat -c %a "$d/ponwrt_zt")" = 600 ]; grep -Fxq 'config globals global' "$d/ponwrt_zt"
printf 'legacy nonempty file; preserve exact bytes\n' > "$d/ponwrt_zt";cp "$d/ponwrt_zt" "$d/before";run;cmp "$d/ponwrt_zt" "$d/before"
: > "$d/ponwrt_zt";run;[ ! -s "$d/ponwrt_zt" ]
rm "$d/ponwrt_zt";ln -s "$d/before" "$d/ponwrt_zt";run;[ -L "$d/ponwrt_zt" ];grep -Fxq 'legacy nonempty file; preserve exact bytes' "$d/before"
rm "$d/ponwrt_zt";mkdir "$d/ponwrt_zt";run;[ -d "$d/ponwrt_zt" ]
echo 'PASS ARM64 defaults new 0600, existing legacy/nonempty/empty/symlink/directory untouched; exact native keep.d covers /etc/config/'
