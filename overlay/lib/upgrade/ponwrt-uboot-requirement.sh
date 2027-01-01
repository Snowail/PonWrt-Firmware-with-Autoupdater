# Native sysupgrade and LuCI image validation use the local image metadata.
# Non-upgrade backup/list/restore unaffected. No untrusted paths to U-Boot.
ponwrt_minimum_uboot() {
 local meta minimum
 [ -f "$1" ] || return 2
 meta=$(mktemp /tmp/ponwrt-min-uboot.XXXXXX) || return 2
 # Older images without fwtool metadata follow native compatibility checks.
 if ! fwtool -q -i "$meta" "$1"; then rm -f "$meta"; return 0; fi
 minimum=$(jsonfilter -i "$meta" -e '@.minimum_uboot' 2>/dev/null || true)
 # Presence but invalid/empty/type-invalid is a fault, not an absent requirement.
 if ! grep -Eq '"minimum_uboot"[[:space:]]*:' "$meta"; then rm -f "$meta"; return 0; fi
 [ "$(grep -oE '"minimum_uboot"[[:space:]]*:' "$meta" | wc -l)" = 1 ] || { rm -f "$meta"; return 2; }
 # Canonical scalar string (no null/array/object). Exact native JSONFilter result.
 grep -Eq '"minimum_uboot"[[:space:]]*:[[:space:]]*"[0-9]+\.[0-9]+\.[0-9]+"' "$meta" || { rm -f "$meta"; return 2; }
 rm -f "$meta"
 /usr/sbin/ponwrt-uboot --require-version "$minimum" >/dev/null 2>&1 || {
  echo "Graphite: this firmware requires running U-Boot $minimum or newer. Update U-Boot in professional Backup & Update first, reboot, then retry firmware." >&2
  return 1
 }
}
ponwrt_uboot_maintenance_ready() {
 [ ! -e /etc/ponwrt-uboot-interrupted ] && [ ! -L /etc/ponwrt-uboot-interrupted ] || { echo 'Graphite: resolve interrupted U-Boot maintenance before updating firmware.' >&2; return 1; }
 . /usr/libexec/ponwrt-maintenance-lock
 ponwrt_maintenance_lock shared || { echo 'Graphite: U-Boot maintenance in progress.' >&2; return 1; }
}
if [ "${0##*/}" = sysupgrade ] && [ -n "${IMAGE:-}" ] &&
   [ -z "${CONF_BACKUP:-}" ] && [ -z "${CONF_RESTORE:-}" ] && [ "${CONF_BACKUP_LIST:-0}" = 0 ]; then
 # URL is not yet fetched; native validator below sees downloaded local image.
 ponwrt_uboot_maintenance_ready || exit 1
 case "$IMAGE" in http://*|https://*) ;; *) ponwrt_minimum_uboot "$IMAGE" || { echo 'Graphite: firmware U-Boot requirement not satisfied.' >&2; exit 1; };; esac
fi
