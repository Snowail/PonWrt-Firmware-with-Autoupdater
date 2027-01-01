# Sourced by native /sbin/sysupgrade after argument parsing and before image
# validation. Never interrupt backup/list/restore operations. --force cannot
# override a pending or unknown first-install record.
if [ "${0##*/}" = sysupgrade ] && [ -n "${IMAGE:-}" ] &&
   [ -z "${CONF_BACKUP:-}" ] && [ -z "${CONF_RESTORE:-}" ] &&
   [ "${CONF_BACKUP_LIST:-0}" = 0 ]; then
    /usr/libexec/ponwrt-provisioning-guard || {
        echo 'Graphite: unresolved first-install provisioning; finish the calibration recovery before firmware update.' >&2
        exit 1
    }
fi

# Exclude the transient bearer proof from native config backup lists,
# including full overlay backups (-c/-o), without excluding the receipt.
ponwrt_filter_install_proof() {
    sed -i -E '/^\/?etc\/ponwrt-calibration\/(install-proof-v2|\.install-proof-v2\..*)$/d' "$1"
}
if [ "${0##*/}" = sysupgrade ] && [ -n "${sysupgrade_init_conffiles:-}" ]; then
    sysupgrade_init_conffiles="$sysupgrade_init_conffiles ponwrt_filter_install_proof"
fi
