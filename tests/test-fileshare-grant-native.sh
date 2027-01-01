#!/bin/sh
set -eu
binary="$(realpath "$1")"
test -f "$binary"
temp=$(mktemp -d "$(pwd)/.fileshare-perm-test.XXXXXX")
export temp
trap 'rm -rf -- "$temp"' EXIT
cp "$binary" "$temp/helper"
mkdir "$temp/volume" "$temp/volume/unrelated" "$temp/volume/acl" "$temp/volume/defaultacl" "$temp/volume/child" "$temp/volume/othergroup" "$temp/volume/otherowner"
chmod 755 "$temp/volume" "$temp/volume/"*
chown 0:32769 "$temp/volume/othergroup"
chown 32769:0 "$temp/volume/otherowner"
ln -s child "$temp/volume/link"
python3 - <<'PY'
import os,struct
base=os.environ['temp']+'/volume'
acl=struct.pack('<I',2)+b''.join(struct.pack('<HHI',tag,perm,uid) for tag,perm,uid in [(1,7,0xffffffff),(2,7,32769),(4,5,0xffffffff),(16,5,0xffffffff),(32,5,0xffffffff)])
os.setxattr(base+'/acl','system.posix_acl_access',acl)
os.setxattr(base+'/defaultacl','system.posix_acl_default',acl)
PY
unshare --mount --propagation private bash -eu -c '
mount -t tmpfs tmpfs /tmp
mkdir -p /tmp/ponwrt-share-smb/volume
mount --bind "$temp/volume" /tmp/ponwrt-share-smb/volume
target=/tmp/ponwrt-share-smb/volume
"$temp/helper" "$target" 32768
test "$(stat -c "%u:%g:%a" "$target")" = 0:32768:775
test "$(stat -c "%u:%g:%a" "$target/unrelated")" = 0:0:755
"$temp/helper" "$target/child" 32768
test "$(stat -c "%u:%g:%a" "$target/child")" = 0:32768:775
for x in acl defaultacl othergroup otherowner link child/../unrelated; do
 if "$temp/helper" "$target/$x" 32768; then echo "unsafe accepted $x";exit 1;fi
done
test "$(stat -c "%u:%g:%a" "$target/acl")" = 0:0:755
test "$(stat -c "%u:%g:%a" "$target/defaultacl")" = 0:0:755
test "$(stat -c "%u:%g:%a" "$target/othergroup")" = 0:32769:755
test "$(stat -c "%u:%g:%a" "$target/otherowner")" = 32769:0:755
setpriv --reuid 32768 --regid 32768 --clear-groups touch "$target/created"
test -f "$target/created"
echo "PASS exact ARM64 ext4 grant, no recursion, real service UID create, ACL/default ACL, symlink, traversal and unrelated owner/group refusal"
'

