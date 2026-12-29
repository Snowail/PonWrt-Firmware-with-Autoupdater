# Upgrade-internal retention only. Export/list backups (including -c/-o)
# must never contain the private management CA/leaf or recovery snapshots.
ponwrt_tls_conffiles() {
 local f="$1" d n names
 [ -f "$f" ] || return 1
 sed -i '\,^/etc/ponwrt-tls\(/\|$\),d;\,^etc/ponwrt-tls\(/\|$\),d;\,^/etc/ponwrt-tv\(/\|$\),d;\,^etc/ponwrt-tv\(/\|$\),d' "$f" || { rm -f "$f"; return 1; }
 [ -n "$IMAGE" ] && [ -z "$CONF_BACKUP$CONF_RESTORE$CONF_IMAGE" ] &&
  [ "$CONF_BACKUP_LIST" = 0 ] && [ "$SAVE_CONFIG" = 1 ] && [ "$TEST" = 0 ] || return 0
 # Native CONF_TAR exists only for the internal actual upgrade. Ensure an
 # old target or symlink cannot bypass the restrictive archive umask.
 [ "$CONF_TAR" = /tmp/sysupgrade.tgz ] || return 0
 umask 077
 rm -f "$CONF_TAR" || return 0
 # Exact, bounded private file types, no symlinks, arbitrary directory or
 # user-provided path. Preserve all valid signed generations and journal
 # baseline for a same-device keep-config upgrade.
 if [ -d /etc/ponwrt-tls ] && [ ! -L /etc/ponwrt-tls ]; then
 for d in /etc/ponwrt-tls/ca /etc/ponwrt-tls/leaf-* /etc/ponwrt-tls/pending; do
  [ -d "$d" ] && [ ! -L "$d" ] || continue
  case "${d##*/}" in
   ca) names='ca.crt ca.key';;
   pending) names='previous next';;
   leaf-*) printf '%s\n' "${d##*/}" | grep -Eq '^leaf-[0-9a-f]{32}$' || continue; names='server.crt server.key profile.json';;
   *) continue;;
  esac
  for n in $names; do
   [ -f "$d/$n" ] && [ ! -L "$d/$n" ] || continue
   find "$d/$n" -type f -user root -perm 600 -print >> "$f"
  done
 done
 fi
 # The separate TV leaf/key has no normal export path. Its pair and journal
 # are retained only by this same-device internal upgrade path.
 if [ -d /etc/ponwrt-tv ] && [ ! -L /etc/ponwrt-tv ]; then
 for d in /etc/ponwrt-tv/tls /etc/ponwrt-tv/tls-old-* /etc/ponwrt-tv/tls-new-*; do
  [ -d "$d" ] && [ ! -L "$d" ] || continue
  case "${d##*/}" in
   tls) ;;
   tls-old-*|tls-new-*) printf '%s\n' "${d##*/}" | grep -Eq '^tls-(old|new)-[0-9a-f]{32}$' || continue ;;
   *) continue;;
  esac
  for n in key.pem profile.json; do
   [ -f "$d/$n" ] && [ ! -L "$d/$n" ] || continue
   find "$d/$n" -type f -user root -perm 600 -print >> "$f"
  done
  if [ -f "$d/leaf.pem" ] && [ ! -L "$d/leaf.pem" ]; then
   find "$d/leaf.pem" -type f -user root -perm 644 -print >> "$f"
  fi
 done
 # Explicitly approved sources are device-private.
 # Temporary preview/pending remote source text is intentionally not kept.
 for n in tls-pending.json ott-approved.json; do
  if [ -f "/etc/ponwrt-tv/$n" ] && [ ! -L "/etc/ponwrt-tv/$n" ]; then
   find "/etc/ponwrt-tv/$n" -type f -user root -perm 600 -print >> "$f"
  fi
 done
 fi
 return 0
}
sysupgrade_init_conffiles="$sysupgrade_init_conffiles ponwrt_tls_conffiles"
