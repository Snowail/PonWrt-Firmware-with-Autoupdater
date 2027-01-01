# SPDX-License-Identifier: Apache-2.0
# Standard MD only: kernel cpufreq -> genpd -> TF-A SMC. Never write raw MMIO,
# voltage, boot environment, UCI, or persistent startup scripts.
native_boost=/sys/devices/system/cpu/cpufreq/boost
native_policy=/sys/devices/system/cpu/cpufreq/policy0

native_dt_eq() {
 local p="$1" want="$2"
 [ -r "$p" ] && [ "$(wc -c < "$p")" -eq "$(($(printf %s "$want" | wc -c)+1))" ] &&
 [ "$(tail -c 1 "$p" | tr -d '\0' | wc -c)" -eq 0 ] &&
 [ "$(tr -d '\0' < "$p")" = "$want" ]
}
native_identity() {
 local d=/proc/device-tree/chosen
 [ "$(cat /tmp/sysinfo/board_name 2>/dev/null)" = nokia,xg-040g-md-ubi ] &&
 [ "$(tr '\0' '\n' </proc/device-tree/compatible 2>/dev/null)" = 'nokia,xg-040g-md-ubi
airoha,an7581
airoha,en7581' ] && [ ! -e /proc/device-tree/variant ] &&
 native_dt_eq "$d/ponwrt,oc-profile-abi" 1 &&
 native_dt_eq "$d/ponwrt,uboot-release" 1.0.0 &&
 native_dt_eq "$d/ponwrt,uboot-build" 8b7cb4ea7e9186ecf7551ada7b84393cb396be19 &&
 native_dt_eq "$d/ponwrt,uboot-source" 4686fb7f71d7a5f22a223b854fb0e5c291b48b48+ponwrt-oc-v1
}
native_fip() {
 local v found="" node
 for v in /sys/class/ubi/ubi[0-9]*_[0-9]*; do
  [ -r "$v/name" ] || continue
  [ "$(cat "$v/name")" = fip ] || continue
  [ -z "$found" ] || return 1
  found=$v
 done
 [ -n "$found" ] && [ "$(cat "$found/type")" = static ] &&
 [ "$(cat "$found/data_bytes")" = 529408 ] &&
 [ "$(cat "$found/reserved_ebs")" = 9 ] &&
 [ "$(cat "$found/corrupted")" = 0 ] && [ "$(cat "$found/upd_marker")" = 0 ] || return 1
 node="/dev/${found##*/}"
 [ -c "$node" ] && [ ! -L "$node" ] &&
 [ "$(sha256sum "$node" | cut -d' ' -f1)" = 0e750f568259549d4cd8acba6a270f748f8051fcda468c26731171f85ee6ebad ]
}
native_kernel_policy() {
 local p f q freq count=0 expected hwmax
 [ -r "$native_boost" ] && [ -w "$native_boost" ] || return 1
 for p in /sys/devices/system/cpu/cpufreq/policy[0-9]*; do
  [ -d "$p" ] || continue
  [ "$p" = "$native_policy" ] || return 1
  count=$((count+1))
 done
 [ "$count" = 1 ] || return 1
 for f in scaling_min_freq scaling_max_freq scaling_governor; do
  [ -r "$native_policy/$f" ] && [ -w "$native_policy/$f" ] || return 1
 done
 [ -r "$native_policy/cpuinfo_cur_freq" ] || return 1
 q=$(cat "$native_policy/scaling_boost_frequencies" 2>/dev/null) || return 1
 set -- $q
 [ "$*" = '1250000 1300000 1350000 1400000' ] || return 1
 q=$(cat "$native_policy/scaling_available_frequencies" 2>/dev/null) || return 1
 set -- $q
 [ "$*" = '500000 550000 600000 650000 700000 750000 800000 850000 900000 950000 1000000 1050000 1100000 1150000 1200000' ] || return 1
 NATIVE_BOOST=$(cat "$native_boost" 2>/dev/null) || return 1
 case "$NATIVE_BOOST" in
  0) expected=1200000;; 1) expected=1400000;; *) return 1;;
 esac
 hwmax=$(cat "$native_policy/cpuinfo_max_freq" 2>/dev/null) || return 1
 # Linux cpufreq boost disable can retain the cached hardware capability max.
 # The effective ceiling is scaling_max_freq and the boost enable bit.
 case "$NATIVE_BOOST:$hwmax" in 0:1200000|0:1400000|1:1400000) ;; *) return 1;; esac
 NATIVE_MIN=$(cat "$native_policy/scaling_min_freq" 2>/dev/null) || return 1
 NATIVE_MAX=$(cat "$native_policy/scaling_max_freq" 2>/dev/null) || return 1
 NATIVE_GOV=$(cat "$native_policy/scaling_governor" 2>/dev/null) || return 1
 q=$(cat "$native_policy/scaling_available_governors" 2>/dev/null) || return 1
 cpu_uint "$NATIVE_MIN" && cpu_uint "$NATIVE_MAX" &&
 [ "$NATIVE_MIN" -ge 500000 ] && [ "$NATIVE_MIN" -le "$NATIVE_MAX" ] &&
 [ "$NATIVE_MAX" -le "$expected" ] && [ $((NATIVE_MIN%50000)) -eq 0 ] &&
 [ $((NATIVE_MAX%50000)) -eq 0 ] &&
 cpu_word "$NATIVE_GOV" && cpu_member "$NATIVE_GOV" "$q" &&
 cpu_member powersave "$q"
}
# getStatus remains read-only and does not repeatedly hash FIP.
oc_native_probe() {
 OC_AVAILABLE=false; OC_REASON=""; OC_MIN=0; OC_MAX=0; OC_STEP=50; OC_STOCK=1200; OC_TEMP=0; OC_ACTIVE=false
 [ "$(cat "$native_boost" 2>/dev/null)" != 1 ] || OC_ACTIVE=true
 if oc_active; then OC_ACTIVE=true; oc_reason "A previous CPU attempt requires a reboot"; return 1; fi
 native_identity || { oc_reason "Graphite U-Boot 1.0.0 for standard Nokia MD is required"; return 1; }
 native_kernel_policy || { oc_reason "This kernel does not expose the qualified CPU boost table"; return 1; }
 OC_MIN=1200; OC_MAX=1400; OC_AVAILABLE=true
 oc_temperature || OC_REASON="CPU temperature must be between 10 and 65 C to raise the maximum"
 return 0
}
native_target() {
 cpu_uint "$1" && [ "$1" -ge 1200000 ] && [ "$1" -le 1400000 ] && [ $(( $1 % 50000 )) -eq 0 ]
}
native_write() {
 local file="$1" value="$2"
 case "$file" in
 "$native_boost"|"$native_policy/scaling_min_freq"|"$native_policy/scaling_max_freq"|"$native_policy/scaling_governor") ;;
 *) return 1;;
 esac
 printf '%s\n' "$value" > "$file" 2>/dev/null && [ "$(cat "$file" 2>/dev/null)" = "$value" ]
}
native_actual_le() {
 local f i=0 current
 while [ "$i" -lt 3 ]; do
  current=$(cat "$native_policy/cpuinfo_cur_freq" 2>/dev/null) || return 1
  cpu_uint "$current" && [ "$current" -ge 500000 ] && [ "$current" -le "$1" ] && return 0
  i=$((i+1));sleep 1
 done
 return 1
}
native_safe_governor() {
 native_write "$native_policy/scaling_governor" powersave &&
 # If someone changed the minimum through a privileged shell, clamp it first.
 if [ "$(cat "$native_policy/scaling_min_freq")" -gt 1200000 ]; then
  native_write "$native_policy/scaling_min_freq" 1200000
 else
  true
 fi &&
 native_actual_le 1200000
}
native_restore_stock() {
 local gov="$1"
 # Always lower the maximum before disabling boost, under powersave.
 native_safe_governor &&
 native_write "$native_policy/scaling_max_freq" 1200000 &&
 native_write "$native_boost" 0 &&
 [ "$(cat "$native_boost")" = 0 ] &&
 [ "$(cat "$native_policy/scaling_max_freq")" = 1200000 ] &&
 native_actual_le 1200000 &&
 native_write "$native_policy/scaling_governor" "$gov" &&
 [ "$(cat "$native_boost")" = 0 ] &&
 [ "$(cat "$native_policy/scaling_max_freq")" = 1200000 ] && native_actual_le 1200000
}
native_apply_max() {
 local t="$1" gov
 native_target "$t" || { cpu_error "Select 1200–1400 MHz in 50 MHz steps"; return; }
 native_identity && native_kernel_policy || { cpu_error "Qualified Graphite U-Boot and CPU boost table required"; return; }
 [ "$t" = 1200000 ] || { native_fip && oc_temperature || { cpu_error "FIP or CPU temperature check failed"; return; }; }
 gov=$NATIVE_GOV
 if [ "$t" = 1200000 ]; then
  if native_restore_stock "$gov"; then
   printf '{"result":"ok","freq":1200000,"boost":false,"warning":"Default CPU maximum restored for this boot"}\n'
  else
   (umask 077; printf '%s\n' native-recovery > "$NPU_STATE_DIR/oc-active") || :
   cpu_error "CPU restore could not be verified; reboot to restore default"
  fi
  return
 fi
 # cpufreq_boost_set_sw raises policy max to the highest OPP on enable.
 # Hold powersave + verified measured stock frequency until the requested
 # maximum has been installed and read back, then restore the old governor.
 if native_safe_governor &&
    native_write "$native_policy/scaling_max_freq" 1200000 &&
    native_actual_le 1200000 &&
    native_write "$native_boost" 1 &&
    native_actual_le 1200000 &&
    native_write "$native_policy/scaling_max_freq" "$t" &&
    native_actual_le "$t" &&
    oc_temperature &&
    native_write "$native_policy/scaling_governor" "$gov" &&
    native_actual_le "$t" && oc_temperature; then
  printf '{"result":"ok","freq":%d,"boost":true,"warning":"Runtime only; reboot restores the default maximum"}\n' "$t"
  return
 fi
 if native_restore_stock "$gov"; then
  cpu_error "CPU frequency request failed; default maximum restored"
 else
  (umask 077; printf '%s\n' native-recovery > "$NPU_STATE_DIR/oc-active") || :
  cpu_error "CPU frequency restore could not be verified; reboot to restore default"
 fi
}
native_dispatch_max() {
 local t
 t=$(cpu_parse "$1" freq)
 cpu_uint "$t" || { cpu_error "Invalid CPU maximum"; return; }
 if [ "$t" -gt 1200000 ] || [ "$(cat "$native_boost" 2>/dev/null)" = 1 ]; then
  native_apply_max "$t"
 else
  set_max_freq "$1"
 fi
}
native_dispatch_reset() {
 if [ "$(cat "$native_boost" 2>/dev/null)" = 1 ]; then native_apply_max 1200000
 else reset_cpufreq; fi
}
