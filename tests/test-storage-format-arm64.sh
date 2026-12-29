#!/usr/bin/env bash
# Exact signed ARM64 providers, test only newly created regular sparse files.
set -euo pipefail
[[ $# == 3 ]]
q=$(realpath "$1"); root=$(realpath "$2"); payload=$(realpath "$3")
dir=$(mktemp -d); trap 'rm -rf -- "$dir"' EXIT
arm() {
  local command=$1; shift
  "$q" -L "$root" -E "LD_LIBRARY_PATH=$payload/usr/lib:$root/usr/lib:$root/lib" "$payload/usr/sbin/$command" "$@"
}
for n in gpt dos fat exfat blank empty-gpt empty-dos ext4; do
  truncate -s 128M "$dir/$n.img"
  [[ -f "$dir/$n.img" && ! -L "$dir/$n.img" ]]
done
for label in gpt dos; do
  (
    exec 9<>"$dir/$label.img"
    printf 'label: %s\nunit: sectors\n\nstart=2048, size=65536, type=L\nstart=67584, type=L\n' "$label" | arm sfdisk --lock=yes --wipe always --wipe-partitions always /proc/self/fd/9
    arm sfdisk --json /proc/self/fd/9 > "$dir/$label.json"
  )
done
for label in gpt dos; do
  (
    exec 9<>"$dir/empty-$label.img"
    printf 'label: %s\nunit: sectors\n\n' "$label" | arm sfdisk --lock=nonblock --wipe always --wipe-partitions always /proc/self/fd/9
    arm sfdisk --json /proc/self/fd/9 > "$dir/empty-$label.json"
  )
done
if LC_ALL=C arm sfdisk --json "$dir/blank.img" > "$dir/blank.out" 2>"$dir/blank.err"; then echo 'blank disk erroneously reported partition table'; exit 1; fi
grep -q 'does not contain a recognized partition table' "$dir/blank.err"
(exec 9<>"$dir/fat.img"; arm mkfs.fat -F 32 -n PONTEST /proc/self/fd/9)
(exec 9<>"$dir/exfat.img"; arm mkfs.exfat -P none -K -L PONTEST /proc/self/fd/9)
(exec 9<>"$dir/ext4.img"; "$q" -L "$root" -E "LD_LIBRARY_PATH=$root/usr/lib:$root/lib" "$root/usr/sbin/mkfs.ext4" -F -E nodiscard -L PONTEST /proc/self/fd/9)
python3 - "$dir" <<'PY'
import json,sys
from pathlib import Path
d=Path(sys.argv[1])
for kind in ('gpt','dos'):
 j=json.loads((d/(kind+'.json')).read_text())['partitiontable']
 assert j['label']==kind and len(j['partitions'])==2
 assert j['partitions'][0]['start']==2048 and j['partitions'][0]['size']==65536
 assert j['partitions'][1]['start']==67584
 assert j['partitions'][0]['node']=='/proc/self/fd/9p1'
 empty=json.loads((d/('empty-'+kind+'.json')).read_text())['partitiontable']
 assert empty['label']==kind and 'partitions' not in empty
with (d/'fat.img').open('rb') as f:
 b=f.read(512);assert b[82:90]==b'FAT32   ' and b[510:512]==b'\x55\xaa'
with (d/'exfat.img').open('rb') as f:
 b=f.read(512);assert b[3:11]==b'EXFAT   ' and b[510:512]==b'\x55\xaa'
with (d/'ext4.img').open('rb') as f:
 f.seek(1080);assert f.read(2)==b'\x53\xef'
print('PASS signed ARM64 GPT/MBR incl empty + FAT32/exFAT/ext4 formats on isolated inherited regular-file descriptors only')
PY
