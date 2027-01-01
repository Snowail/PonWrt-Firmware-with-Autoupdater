#!/usr/bin/env bash
# Run pinned native sysupgrade backup selection and actual tar restore.
# The fixture contains synthetic credentials only; never a live router file.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo 'Run this isolated ownership fixture as root.'; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
UPSTREAM="$1"
T="$(mktemp -d)"
trap 'rm -rf -- "$T"' EXIT
mkdir -p "$T/original/etc/ponwrt-fileshare" "$T/original/etc/config" "$T/original/lib/upgrade/keep.d" "$T/original/lib/apk/packages" "$T/original/tmp/ponwrt-share-ftp" "$T/restored"
chmod 700 "$T/original/etc/ponwrt-fileshare"
printf 'ponwrtshare:AAAAAAAAAAAAAAAAAAAAAA==\n' > "$T/original/etc/ponwrt-fileshare/smb.db"
chmod 600 "$T/original/etc/ponwrt-fileshare/smb.db"
printf 'not-for-backup\n' > "$T/original/tmp/ponwrt-share-ftp/auth"
printf 'unrelated\n' > "$T/original/etc/ponwrt-fileshare/smb.db.new"
printf 'config share smb\n' > "$T/original/etc/config/ponwrt_fileshare"
cp "$ROOT/overlay/lib/upgrade/keep.d/ponwrt-fileshare" "$T/original/lib/upgrade/keep.d/"
printf '/etc/config/\n' > "$T/original/lib/upgrade/keep.d/base-files"
: > "$T/original/etc/sysupgrade.conf"
awk '/^list_conffiles\(\)/ {copy=1} /^build_list_of_backup_overlay_files\(\)/ {copy=0} copy' "$UPSTREAM" |
  sed -e "s|/etc/|$T/original/etc/|g" -e "s|/lib/apk/|$T/original/lib/apk/|g" \
      -e "s|/lib/upgrade/|$T/original/lib/upgrade/|g" -e "s|/usr/lib/opkg/|$T/original/opkg/|g" > "$T/functions"
sed -i "s|^/etc/|$T/original/etc/|" "$T/original/lib/upgrade/keep.d/"*
source "$T/functions"
find_filter=''
build_list_of_backup_config_files "$T/list" || exit 1
sed "s|^$T/original/||" "$T/list" > "$T/relative"
printf '%s\n' etc/config/ponwrt_fileshare etc/ponwrt-fileshare/smb.db > "$T/expected"
diff -u "$T/expected" "$T/relative"
# Optional actual target BusyBox via qemu; otherwise use host tar.
if [ "$#" -eq 3 ]; then
  "$3" -L "$2" "$2/bin/busybox" tar -czf "$T/backup.tar.gz" -C "$T/original" -T "$T/relative"
  "$3" -L "$2" "$2/bin/busybox" tar -xzf "$T/backup.tar.gz" -C "$T/restored"
else
  tar -czf "$T/backup.tar.gz" -C "$T/original" -T "$T/relative"
  tar -xzf "$T/backup.tar.gz" -C "$T/restored"
fi
cmp "$T/original/etc/ponwrt-fileshare/smb.db" "$T/restored/etc/ponwrt-fileshare/smb.db"
test "$(stat -c '%u:%g:%a' "$T/restored/etc/ponwrt-fileshare/smb.db")" = '0:0:600'
# tar omits parent mode; run the exact uci-defaults tail with fixture path only.
awk '/^share_dir=/{copy=1} copy' "$ROOT/overlay/etc/uci-defaults/98-ponwrt-fileshare-user" |
  sed "s|^share_dir=/etc/|share_dir=$T/restored/etc/|" > "$T/repair"
chmod 755 "$T/restored/etc/ponwrt-fileshare"
sh "$T/repair"
test "$(stat -c '%u:%g:%a' "$T/restored/etc/ponwrt-fileshare")" = '0:0:700'
test "$(stat -c '%u:%g:%a' "$T/restored/etc/ponwrt-fileshare/smb.db")" = '0:0:600'
# Invalid credential or parent link rejected without changing target.
mv "$T/restored/etc/ponwrt-fileshare" "$T/private"
ln -s "$T/private" "$T/restored/etc/ponwrt-fileshare"
chmod 755 "$T/private"
if sh "$T/repair";then exit 1;fi
test "$(stat -c '%a' "$T/private")" = '755'
rm "$T/restored/etc/ponwrt-fileshare"
mv "$T/private" "$T/restored/etc/ponwrt-fileshare"
chmod 644 "$T/restored/etc/ponwrt-fileshare/smb.db"
if sh "$T/repair";then exit 1;fi
test "$(stat -c '%a' "$T/restored/etc/ponwrt-fileshare/smb.db")" = '644'
# Fresh image / forgotten hash: no backup of stale credential; private parent ready.
rm "$T/restored/etc/ponwrt-fileshare/smb.db"
rmdir "$T/restored/etc/ponwrt-fileshare"
sh "$T/repair"
test "$(stat -c '%u:%g:%a' "$T/restored/etc/ponwrt-fileshare")" = '0:0:700'
rm "$T/original/etc/ponwrt-fileshare/smb.db"
build_list_of_backup_config_files "$T/list" || exit 1
if grep -q 'smb.db' "$T/list";then exit 1;fi
echo 'PASS native sysupgrade selection and tar restore: only exact SMB hash, strict 0600/0700, no FTP secret, no stale credential'
