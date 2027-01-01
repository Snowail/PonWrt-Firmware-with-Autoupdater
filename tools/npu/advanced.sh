# SPDX-License-Identifier: Apache-2.0
# Conservative, explicitly armed, boot-lifetime experimental PLL controls.
# Register layout adapted from rchen14b/luci-app-airoha-npu 6bfd387.
# This fragment must run behind the dispatcher root-only common write lock.
# No environment override for paths, board names, register addresses or limits.
oc_state=/tmp/ponwrt-airoha-npu
oc_policy=/sys/devices/system/cpu/cpufreq/policy0

oc_reason() { OC_REASON="$1"; return 1; }
oc_active() { [ -e "$oc_state/oc-active" ] || [ -L "$oc_state/oc-active" ]; }
oc_uint() {
 case "$1" in ''|*[!0-9]*|0[0-9]*) return 1;; esac
 [ "${#1}" -le 9 ]
}
oc_time() {
 local u
 read -r u _ < /proc/uptime || return 1
 u=${u%%.*}; oc_uint "$u" || return 1
 printf '%s\n' "$u"
}
oc_board() {
 local board compat
 board=$(cat /tmp/sysinfo/board_name 2>/dev/null) || return 1
 compat=$(tr '\0' '\n' </proc/device-tree/compatible 2>/dev/null) || return 1
 case "$board" in
 nokia,xg-040g-md-ubi)
  [ "$compat" = 'nokia,xg-040g-md-ubi
airoha,an7581
airoha,en7581' ] || return 1
  OC_SOC=en7581; OC_HIR=14; OC_MAGIC=18; OC_PCW=0x1fa202b4; OC_CHG=0x1fa202b8; OC_POS=0x1fa202b8; OC_SHIFT=4 ;;
 nokia,xg-040g-mf)
  [ "$compat" = 'nokia,xg-040g-mf
airoha,an7583
airoha,en7583' ] || return 1
  OC_SOC=an7583; OC_HIR=16; OC_MAGIC=128; OC_PCW=0x1fa202ac; OC_CHG=0x1fa202b0; OC_POS=0x1fa202b8; OC_SHIFT=18 ;;
 *) return 1;;
 esac
 OC_BOARD="$board"
}
oc_temperature() {
 local t p v found=0 highest=0
 for p in /sys/class/thermal/thermal_zone*/type; do
  [ -r "$p" ] || continue
  read -r t < "$p" || return 1
  case "$t" in cpu|cpu-thermal|cpu_thermal|cpu-die|cpu_die|cpu-die-thermal|soc|soc-thermal|soc_thermal) ;; *) continue;; esac
  read -r v < "${p%/type}/temp" || return 1
  oc_uint "$v" || return 1; [ "$v" -ge 10000 ] && [ "$v" -le 65000 ] || return 1
  [ "$v" -le "$highest" ] || highest=$v
  found=1
 done
 [ "$found" -eq 1 ] || return 1
 OC_TEMP=$((highest/1000))
}
# All register reads and writes are confined to fixed, selected address maps.
oc_addr() {
 case "$1" in
 0x1fa201e0|0x1efbe640|0x1efbe7c0|0x1fa20268|"$OC_PCW"|"$OC_CHG"|"$OC_POS") [ -n "$1" ] ;;
 *) return 1 ;;
 esac
}
oc_read() {
 local v
 [ "$1" = 0x1fb00064 ] || oc_addr "$1" || return 1
 v=$(devmem "$1" 32 2>/dev/null) || return 1
 printf '%s\n' "$v" | grep -Eq '^0x[0-9A-Fa-f]{1,8}$' || return 1
 printf '%d\n' "$((v))"
}
oc_write() {
 local got
 oc_addr "$1" || return 1
 [ "$2" -ge 0 ] && [ "$2" -le 4294967295 ] || return 1
 devmem "$1" 32 "$(printf '0x%08X' "$2")" >/dev/null 2>&1 || return 1
 got=$(oc_read "$1") || return 1
 [ "$got" -eq "$2" ]
}
oc_actual() {
 local a b c d
 a=$(oc_read "$OC_PCW") || return 1
 b=$(oc_read "$OC_POS") || return 1
 c=$(oc_read "$OC_PCW") || return 1
 d=$(oc_read "$OC_POS") || return 1
 [ "$a" -eq "$c" ] && [ "$b" -eq "$d" ] || return 1
 case $(((b >> OC_SHIFT)&7)) in
 0) printf '%s\n' "$((((a >> 24)&255)*50))";;
 1) printf '%s\n' "$((((a >> 24)&255)*25))";;
 *) return 1;;
 esac
}
oc_probe() {
 OC_AVAILABLE=false; OC_REASON=""; OC_MIN=0; OC_MAX=0; OC_STEP=50; OC_STOCK=0; OC_TEMP=0; OC_ACTIVE=false
 local max min avail f high=0 hir actual gov
 if oc_active; then OC_ACTIVE=true; oc_reason "Overclock active or a previous attempt could not be verified; reboot first"; return 1; fi
 oc_board || { oc_reason "Unsupported board or device-tree identity"; return 1; }
 oc_temperature || { oc_reason "CPU temperature unavailable or outside the 10–65 C launch range"; return 1; }
 read -r max < "$oc_policy/cpuinfo_max_freq" 2>/dev/null || { oc_reason "Stock CPU policy unavailable"; return 1; }
 oc_uint "$max" || { oc_reason "Invalid stock frequency"; return 1; }
 [ "$max" -ge 1000000 ] && [ "$max" -le 1600000 ] && [ $((max%50000)) -eq 0 ] || { oc_reason "Stock frequency not in reviewed range"; return 1; }
 read -r f < "$oc_policy/scaling_max_freq" 2>/dev/null && [ "$f" = "$max" ] || { oc_reason "Restore the normal stock maximum first"; return 1; }
 read -r min < "$oc_policy/scaling_min_freq" 2>/dev/null && oc_uint "$min" && [ "$min" -gt 0 ] && [ "$min" -le "$max" ] || { oc_reason "Invalid CPU minimum"; return 1; }
 read -r avail < "$oc_policy/scaling_available_frequencies" 2>/dev/null || { oc_reason "Stock frequency table unavailable"; return 1; }
 for f in $avail; do oc_uint "$f" && [ "$f" -gt 0 ] && [ "$f" -le "$max" ] || { oc_reason "Stock frequency table invalid"; return 1; }; [ "$f" -le "$high" ] || high=$f; done
 [ "$high" = "$max" ] || { oc_reason "Stock maximum not present in frequency table"; return 1; }
 if [ -r /sys/devices/system/cpu/cpufreq/boost ]; then
  read -r f < /sys/devices/system/cpu/cpufreq/boost || f=x
  [ "$f" = 0 ] || { oc_reason "Disable stock boost before experimental overclock"; return 1; }
 fi
 OC_STOCK=$((max/1000))
 [ "$OC_STOCK" -lt 1600 ] || { oc_reason "Stock maximum already at conservative 1600 MHz ceiling"; return 1; }
 read -r gov < "$oc_policy/scaling_governor" || { oc_reason "Governor unavailable"; return 1; }
 case "$gov" in ondemand|schedutil|performance|powersave|conservative|userspace) ;; *) oc_reason "Unrecognized CPU governor"; return 1;; esac
 read -r avail < "$oc_policy/scaling_available_governors" || { oc_reason "Governor list unavailable"; return 1; }
 case " $avail " in *" performance "*) ;; *) oc_reason "Performance governor unavailable"; return 1;; esac
 command -v devmem >/dev/null 2>&1 || { oc_reason "devmem unavailable"; return 1; }
 hir=$(oc_read 0x1fb00064) && [ $(((hir>>16)&65535)) -eq "$OC_HIR" ] || { oc_reason "Chip ID does not match the device tree"; return 1; }
 actual=$(oc_actual) && [ "$actual" -gt 0 ] && [ "$actual" -le "$OC_STOCK" ] || { oc_reason "PLL readback invalid or already beyond stock"; return 1; }
 OC_MIN=$((OC_STOCK+50)); OC_MAX=$OC_MIN; OC_AVAILABLE=true
 return 0
}
oc_error() { printf '{"error":"%s"}\n' "$(json_escape "$1")"; }
oc_cooldown() {
 local now="$1" path="$2" wait="$3" prev
 [ -e "$path" ] || return 0
 [ -f "$path" ] && [ ! -L "$path" ] && read -r prev < "$path" && oc_uint "$prev" || return 1
 [ "$now" -ge "$prev" ] && [ $((now-prev)) -ge "$wait" ]
}
arm_overclock() {
 local target now token
 target=$(printf '%s' "$1" | jsonfilter -e '@.freq_mhz' 2>/dev/null)
 oc_uint "$target" || { oc_error "Invalid frequency"; return; }
 oc_probe || { oc_error "$OC_REASON"; return; }
 [ "$target" = "$OC_MIN" ] || { oc_error "Only one conservative 50 MHz step above stock is allowed"; return; }
 now=$(oc_time) || { oc_error "Uptime unavailable"; return; }
 oc_cooldown "$now" "$oc_state/oc-last-attempt" 60 && oc_cooldown "$now" "$oc_state/oc-last-arm" 5 || { oc_error "Cooldown active"; return; }
 token=$(hexdump -v -n 32 -e '32/1 "%02x"' /dev/urandom 2>/dev/null)
 printf '%s\n' "$token" | grep -Eq '^[0-9a-f]{64}$' || { oc_error "Could not generate one-use token"; return; }
 (umask 077; printf '%s\n' "$now" > "$oc_state/oc-last-arm" && printf '%s %s %s %s\n' "$token" "$target" "$((now+30))" "$OC_BOARD" > "$oc_state/oc-token.new" && mv -f "$oc_state/oc-token.new" "$oc_state/oc-token") || { oc_error "Could not arm"; return; }
 printf '{"result":"ok","token":"%s","expires_in":30,"target_mhz":%s}\n' "$token" "$target"
}
oc_mux() {
 local src="$1" a b c
 [ "$src" = 1 ] || [ "$src" = 3 ] || return 1
 a=$(oc_read 0x1fa201e0) && b=$(oc_read 0x1efbe640) && c=$(oc_read 0x1efbe7c0) || return 1
 case $(((c>>9)&3)) in 1|3) ;; *) return 1;; esac
 oc_write 0x1fa201e0 "$((a|(1<<(src-1))))" &&
 oc_write 0x1efbe640 "$(((b&0xffffffe0)|0x12))" &&
 oc_write 0x1efbe7c0 "$(((c&0xfffff9ff)|(src<<9)))"
}
oc_protect() {
 local v
 v=$(oc_read 0x1fa20268) || return 1
 case "$1" in unlock) v=$(((v&0xffffff00)|OC_MAGIC));; lock) v=$((v&0xffffff00));; *) return 1;; esac
 oc_write 0x1fa20268 "$v"
}
oc_snapshot() {
 S_GATE=$(oc_read 0x1fa201e0) && S_DIV=$(oc_read 0x1efbe640) && S_BUS=$(oc_read 0x1efbe7c0) &&
 S_PROTECT=$(oc_read 0x1fa20268) && S_PCW=$(oc_read "$OC_PCW") && S_CHG=$(oc_read "$OC_CHG") && S_POS=$(oc_read "$OC_POS") || return 1
 [ $(((S_BUS>>9)&3)) -eq 1 ] && [ $((S_GATE&1)) -eq 1 ] && [ $((S_PROTECT&255)) -eq 0 ] && [ "$(oc_actual)" = "$OC_STOCK" ] &&
 [ "$(oc_read 0x1fa201e0)" = "$S_GATE" ] && [ "$(oc_read 0x1efbe640)" = "$S_DIV" ] &&
 [ "$(oc_read 0x1efbe7c0)" = "$S_BUS" ] && [ "$(oc_read 0x1fa20268)" = "$S_PROTECT" ] &&
 [ "$(oc_read "$OC_PCW")" = "$S_PCW" ] && [ "$(oc_read "$OC_CHG")" = "$S_CHG" ] &&
 [ "$(oc_read "$OC_POS")" = "$S_POS" ] && [ "$(cat "$oc_policy/scaling_governor")" = performance ]
}
oc_program() {
 local v
 oc_write "$OC_PCW" "$(((S_PCW&0x00ffffff)|(($1/50)<<24)))" || return 1
 if [ "$OC_POS" != "$OC_CHG" ]; then oc_write "$OC_POS" "$((S_POS&0xffe3ffff))" || return 1; fi
 v=$(oc_read "$OC_CHG") || return 1
 if [ "$OC_POS" = "$OC_CHG" ]; then v=$((v&0xffffff8f)); fi
 oc_write "$OC_CHG" "$((v^1))"
}
oc_restore_gov() {
 printf '%s\n' "$1" > "$oc_policy/scaling_governor" 2>/dev/null &&
 [ "$(cat "$oc_policy/scaling_governor" 2>/dev/null)" = "$1" ]
}
# Restore only while responsive; never select the ARM PLL until stock
# PCW/POSDIV has been latched and read back. Exact CHG bit restored after
# latch if required. A stalled CPU cannot be recovered from userspace.
oc_rollback() {
 local c
 oc_mux 3 && oc_protect unlock && oc_write "$OC_PCW" "$S_PCW" || return 1
 if [ "$OC_POS" != "$OC_CHG" ]; then oc_write "$OC_POS" "$S_POS" || return 1; fi
 c=$(oc_read "$OC_CHG") || return 1
 # The change bit must toggle relative to its current value.
 oc_write "$OC_CHG" "$(((S_CHG&0xfffffffe)|((c&1)^1)))" || return 1
 sleep 0.02 2>/dev/null || sleep 1
 [ "$(oc_actual)" = "$OC_STOCK" ] || return 1
 # Bring the snapshot's edge bit back as well; values already restored.
 c=$(oc_read "$OC_CHG") || return 1
 [ "$c" = "$S_CHG" ] || oc_write "$OC_CHG" "$S_CHG" || return 1
 [ "$(oc_actual)" = "$OC_STOCK" ] &&
 oc_write 0x1efbe640 "$S_DIV" && oc_write 0x1efbe7c0 "$S_BUS" &&
 oc_write 0x1fa201e0 "$S_GATE" && oc_write 0x1fa20268 "$S_PROTECT" &&
 [ "$(oc_actual)" = "$OC_STOCK" ]
}
oc_fail_attempt() {
 local gov="$1" stage="$2"
 if oc_rollback && oc_restore_gov "$gov"; then
  rm -f "$oc_state/oc-active"
  printf '{"error":"%s; stock PLL and governor readback verified","rollback":"verified"}\n' "$(json_escape "$stage")"
 else
  printf '{"error":"%s; rollback could not be verified, reboot before any CPU control","rollback":"unverified"}\n' "$(json_escape "$stage")"
 fi
}
set_overclock() {
 local target token wanted armed expiry board now old gov
 target=$(printf '%s' "$1" | jsonfilter -e '@.freq_mhz' 2>/dev/null)
 token=$(printf '%s' "$1" | jsonfilter -e '@.token' 2>/dev/null)
 oc_uint "$target" && printf '%s\n' "$token" | grep -Eq '^[0-9a-f]{64}$' || { oc_error "Invalid frequency or token"; return; }
 [ -f "$oc_state/oc-token" ] && [ ! -L "$oc_state/oc-token" ] &&
 read -r wanted armed expiry board < "$oc_state/oc-token" &&
 [ "$wanted" = "$token" ] && [ "$armed" = "$target" ] && oc_uint "$expiry" || { oc_error "No matching one-use authorization"; return; }
 rm -f "$oc_state/oc-token" || { oc_error "Could not consume token"; return; }
 now=$(oc_time) && [ "$now" -le "$expiry" ] && [ $((expiry-now)) -le 30 ] || { oc_error "Authorization expired"; return; }
 oc_probe && [ "$board" = "$OC_BOARD" ] && [ "$target" = "$OC_MIN" ] || { oc_error "${OC_REASON:-Authorization no longer matches hardware}"; return; }
 oc_cooldown "$now" "$oc_state/oc-last-attempt" 60 || { oc_error "Cooldown active"; return; }
 (umask 077; printf '%s\n' "$now" > "$oc_state/oc-last-attempt" && printf '%s\n' pending > "$oc_state/oc-active") || { oc_error "Cannot mark attempt"; return; }
 read -r old < "$oc_policy/scaling_governor" || old=""
 if [ -z "$old" ] || ! oc_restore_gov performance; then
  if [ -n "$old" ] && oc_restore_gov "$old"; then rm -f "$oc_state/oc-active"; fi
  oc_error "Could not establish performance governor; reboot if state uncertain"; return
 fi
 sleep 0.1 2>/dev/null || sleep 1
 # BL31 may reprogram the PLL during the governor transition: capture AFTER.
 if ! oc_temperature || ! oc_snapshot; then
  if oc_restore_gov "$old"; then rm -f "$oc_state/oc-active"; fi
  oc_error "Stock PLL or temperature after governor transition not verified; no direct PLL write"; return
 fi
 if ! oc_mux 3 || ! oc_protect unlock || ! oc_program "$target"; then
  oc_fail_attempt "$old" "PLL programming failed"; return
 fi
 sleep 0.02 2>/dev/null || sleep 1
 if [ "$(oc_actual)" != "$target" ] || ! oc_mux 1 || ! oc_write 0x1fa201e0 "$S_GATE" || ! oc_protect lock || [ "$(oc_actual)" != "$target" ] || ! oc_temperature; then
  oc_fail_attempt "$old" "Exact PLL/mux/protection/temperature readback failed"; return
 fi
 # Marker remains until reboot. No UCI persistence, voltage changes or
 # automatic replay; the firmware may independently reset PLL on thermal trip.
 printf '{"result":"ok","target_mhz":%d,"actual_mhz":%d,"soc":"%s","reboot_required":true}\n' "$target" "$target" "$OC_SOC"
}
