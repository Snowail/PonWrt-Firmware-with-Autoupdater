#!/bin/bash
# No actual sysupgrade. Verify normal export/list do not include private
# certificate files even when explicitly put in a full --overlay file list.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
T=$(mktemp -d);trap 'rm -rf "$T"' EXIT
sysupgrade_init_conffiles=
. "$repo/overlay/lib/upgrade/ponwrt-tls.sh"
f="$T/list";expected="$T/expected"
printf '%s\n' /etc/config/uhttpd /etc/ponwrt-tls-other/unchanged > "$expected"
for mode in export list clean test; do
 IMAGE="";CONF_BACKUP="";CONF_RESTORE="";CONF_IMAGE="";CONF_BACKUP_LIST=0;SAVE_CONFIG=1;TEST=0;CONF_TAR="$T/internal"
 case "$mode" in export) CONF_BACKUP=-;;list) CONF_BACKUP_LIST=1;;clean) IMAGE=fixture;SAVE_CONFIG=0;;test) IMAGE=fixture;TEST=1;;esac
 printf '%s\n' /etc/config/uhttpd /etc/ponwrt-tls-other/unchanged /etc/ponwrt-tls/ca/ca.key /etc/ponwrt-tls/ca/ca.crt etc/ponwrt-tls/leaf-old/server.key /etc/ponwrt-tls /etc/ponwrt-tls/pending/previous /etc/ponwrt-tv/tls/key.pem /etc/ponwrt-tv/tls/leaf.pem /etc/ponwrt-tv/tls-old-123/key.pem etc/ponwrt-tv/tls-new-456/key.pem /etc/ponwrt-tv/tls-pending.json /etc/ponwrt-tv/viewer.key /etc/ponwrt-tv/ott-approved.json /etc/ponwrt-tv/ott-redirects.json /etc/ponwrt-tv/ott-preview.json > "$f"
 ponwrt_tls_conffiles "$f";cmp "$f" "$expected"
done
# Run the exact keep-only decision and directory selection against a disposable
# fixture path and nonroot CI owner. No actual /etc or /tmp/sysupgrade.tgz.
sed -e '/sed -i/!s@/etc/ponwrt-tls@'"$T"'/tls@g' -e '/sed -i/!s@/etc/ponwrt-tv@'"$T"'/tv@g' -e 's@/tmp/sysupgrade.tgz@'"$T"'/internal@g' -e 's/-user root/-user '"$(id -un)"'/g' "$repo/overlay/lib/upgrade/ponwrt-tls.sh" > "$T/hook"
. "$T/hook"
umask 022; mkdir -p "$T/tv/tls" "$T/tv/tls-old-0123456789abcdef0123456789abcdef" "$T/tv/tls-invalid" "$T/tls/ca" "$T/tls/leaf-0123456789abcdef0123456789abcdef" "$T/tls/pending" "$T/tls/leaf-invalid"
for n in ca/ca.key ca/ca.crt leaf-0123456789abcdef0123456789abcdef/server.crt leaf-0123456789abcdef0123456789abcdef/server.key leaf-0123456789abcdef0123456789abcdef/profile.json pending/previous pending/next leaf-invalid/server.key; do
 printf 'fixture only\n' > "$T/tls/$n";chmod 600 "$T/tls/$n"
done
ln -s "$T/tls/ca/ca.key" "$T/tls/ca/foreign.key"
for d in tls tls-old-0123456789abcdef0123456789abcdef tls-invalid; do
 printf 'fixture only\n' > "$T/tv/$d/key.pem";chmod 600 "$T/tv/$d/key.pem"
 printf 'fixture only\n' > "$T/tv/$d/profile.json";chmod 600 "$T/tv/$d/profile.json"
 printf 'fixture only\n' > "$T/tv/$d/leaf.pem";chmod 644 "$T/tv/$d/leaf.pem"
done
for n in tls-pending.json viewer.key ott-approved.json ott-redirects.json ott-preview.json; do
 printf 'fixture only\n' > "$T/tv/$n";chmod 600 "$T/tv/$n"
done

printf 'old archive\n' > "$T/internal"
IMAGE=fixture;CONF_BACKUP="";CONF_RESTORE="";CONF_IMAGE="";CONF_BACKUP_LIST=0;SAVE_CONFIG=1;TEST=0;CONF_TAR="$T/internal"
cp "$expected" "$f";ponwrt_tls_conffiles "$f";[ ! -e "$T/internal" ]; [ "$(umask)" = 0077 ]
[ "$(grep -c "$T/tls/" "$f")" = 7 ];[ "$(grep -c "$T/tv/" "$f")" = 8 ];! grep -q 'leaf-invalid\|foreign.key\|tls-invalid\|ott-preview\|ott-redirects\|viewer.key' "$f"
echo 'PASS backup/export/list/clean/test exclude private TLS material; actual keep-only path fixture retains only bounded private files with root-only archive umask.'
