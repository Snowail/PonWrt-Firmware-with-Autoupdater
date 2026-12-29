# SPDX-License-Identifier: Apache-2.0
# Bounded, root-only CPU smoke test. Runs under the existing common CPU lock,
# uses existing board/PLL/thermal guards, and never writes flash or environment.
stress_dir="$oc_state/stress-run"
stress_samples="$oc_state/stress-samples"
stress_last="$oc_state/stress-last"
stress_hash=bb9f8df61474d25e71fa00722318cd387396ca1736605e1248821cc0de3d3af8
stress_seconds=8
stress_prepare() {
 command -v sha256sum >/dev/null && command -v nice >/dev/null && command -v dd >/dev/null || return 1
 [ "$(awk '/^MemAvailable:/{print $2;exit}' /proc/meminfo)" -ge 32768 ] 2>/dev/null || return 1
 [ "$(df -Pk "$oc_state" | awk 'END{print $4}')" -ge 16384 ] 2>/dev/null || return 1
 [ ! -e "$stress_dir" ] && [ ! -L "$stress_dir" ] || return 1
 (umask 077; mkdir "$stress_dir") || return 1
 if ! dd if=/dev/zero of="$stress_dir/input" bs=1048576 count=4 2>/dev/null ||
    [ "$(sha256sum "$stress_dir/input" | awk '{print $1}')" != "$stress_hash" ]; then
  rm -f "$stress_dir/input"; rmdir "$stress_dir"; return 1
 fi
 : > "$stress_samples"; rm -f "$stress_last" "$oc_state/profile-confirmed"
 stress_pids=""; stress_restored=false; stress_cleaned=false
}
stress_worker() {
 # Worker checks independently bounded monotonic time; even if RPC client
 # disconnects, no uncontrolled CPU load persists while the kernel is alive.
 local id="$1" deadline="$2" now result n=0
 trap - EXIT HUP INT TERM
 while :; do
  now=$(oc_time) || { touch "$stress_dir/fail-$id"; return 1; }
  [ "$now" -lt "$deadline" ] && [ ! -e "$stress_dir/stop" ] || break
  result=$(nice -n 10 sha256sum "$stress_dir/input") || { touch "$stress_dir/fail-$id"; return 1; }
  [ "${result%% *}" = "$stress_hash" ] || { touch "$stress_dir/fail-$id"; return 1; }
  n=$((n+1)); printf '%d\n' "$n" > "$stress_dir/count-$id"
 done
}
stress_cleanup() {
 [ "$stress_cleaned" = false ] || return 0
 stress_cleaned=true
 # Stop cooperatively. Fixed-data hash invocations are finite, and child
 # stdout/stderr is detached. Wait for our own children only.
 touch "$stress_dir/stop" 2>/dev/null || true
 local p
 for p in $stress_pids; do wait "$p" 2>/dev/null || true; done
 if oc_rollback && oc_restore_gov "$stress_old_gov"; then
  stress_restored=true; rm -f "$oc_state/oc-active"
 fi
 rm -f "$stress_dir/input" "$stress_dir/stop" "$stress_dir"/count-* "$stress_dir"/fail-*
 rmdir "$stress_dir" 2>/dev/null || true
}
stress_guard() {
 stress_old_gov="$1"
 trap 'stress_cleanup' EXIT
 trap 'stress_cleanup; exit 1' HUP INT TERM
}
stress_abort() {
 local message="$1"
 stress_cleanup; trap - EXIT HUP INT TERM
 if [ "$stress_restored" = true ]; then
  printf '{"error":"%s","rollback":"verified"}\n' "$(json_escape "$message")"
 else
  printf '{"error":"%s; rollback unverified, reboot before any CPU control","rollback":"unverified"}\n' "$(json_escape "$message")"
 fi
}
stress_points() {
 # Only locally generated numeric scalars; cap output to 16 samples.
 awk 'NF==3 && $1~/^[0-9]+$/ && $2~/^[0-9]+$/ && $3~/^[0-9]+$/ && n<16{if(n++)printf ",";printf "{\"second\":%d,\"temp_c\":%d,\"freq_mhz\":%d}",$1,$2,$3}' "$stress_samples" 2>/dev/null || true
}
stress_status() {
 local running=false
 [ ! -d "$stress_dir" ] || running=true
 printf '{"running":%s,"samples":[%s]}\n' "$running" "$(stress_points)"
}
stress_stop() {
 # Separate exact write-ACL RPC: no hardware write and no common-lock wait,
 # only a stop marker in the root-owned, volatile active test directory.
 [ -d "$stress_dir" ] && [ ! -L "$stress_dir" ] || { oc_error "No running stress test"; return; }
 (umask 077; : > "$stress_dir/stop") || { oc_error "Stop request failed"; return; }
 printf '{"result":"stop_requested"}\n'
}
stress_run() {
 local target="$1" start now deadline i=0 count n=0 reason=passed last=0 nonce=none
 start=$(oc_time) || { stress_abort "Uptime unavailable"; return; }
 deadline=$((start+stress_seconds))
 # Four parallel low-priority workers (both reviewed SoCs have four cores).
 for i in 1 2 3 4; do
  (stress_worker "$i" "$deadline") </dev/null >/dev/null 2>&1 &
  stress_pids="$stress_pids $!"
 done
 while :; do
  now=$(oc_time) || { reason=clock_unavailable; break; }
  [ "$now" -ge "$start" ] && [ "$now" -le "$((deadline+2))" ] || { reason=deadline_invalid; break; }
  [ "$n" = 0 ] || [ $((now-last)) -le 3 ] || { reason=sensor_sample_gap; break; }
  last=$now
  [ ! -e "$stress_dir/stop" ] || { reason=stopped; break; }
  oc_temperature || { reason=thermal_or_sensor; break; }
  [ "$(oc_actual)" = "$target" ] || { reason=frequency_mismatch; break; }
  for i in 1 2 3 4; do [ ! -e "$stress_dir/fail-$i" ] || reason=correctness_failure; done
  [ "$reason" = passed ] || break
  printf '%d %d %d\n' "$((now-start))" "$OC_TEMP" "$target" >> "$stress_samples"
  n=$((n+1))
  [ "$now" -lt "$deadline" ] && [ "$n" -lt 12 ] || break
  sleep 1
 done
 # At completion the workers already have the fixed deadline. Stop, wait,
 # check independent correctness counts, then restore stock before success.
 touch "$stress_dir/stop"
 for i in $stress_pids; do wait "$i" 2>/dev/null || reason=correctness_failure; done
 stress_pids=""
 for i in 1 2 3 4; do
  if [ -e "$stress_dir/fail-$i" ] || ! read -r count < "$stress_dir/count-$i" 2>/dev/null || ! oc_uint "$count" || [ "$count" -lt 1 ]; then
   [ "$reason" != passed ] || reason=correctness_failure
  fi
 done
 [ "$reason" != passed ] || { [ "$n" -ge 4 ] && [ "$now" -ge "$deadline" ] || reason=incomplete; }
 stress_cleanup; trap - EXIT HUP INT TERM
 [ "$stress_restored" = true ] || reason=rollback_unverified
 # Lightweight test evidence is volatile and NEVER auto-applied after boot.
 if [ "$reason" = passed ]; then
  profile_request && [ "$PROFILE_TARGET" = "$target" ] && nonce="$PROFILE_NONCE" || true
  (umask 077; printf '%s %s %s\n' "$target" "$now" "$nonce" > "$stress_last") || reason=evidence_unavailable
 fi
 printf '{"result":"%s","target_mhz":%d,"rollback_verified":%s,"samples":[%s],"persistent":false}\n' "$reason" "$target" "$stress_restored" "$(stress_points)"
}
# Companion boot-profile protocol. /chosen data is only a hint, revalidated
# against the reviewed board and successful volatile test. This first source
# milestone has no flash/environment writer; confirmation is RAM-only.
profile_request() {
 local d=/proc/device-tree/chosen raw rest
 PROFILE_TARGET=0; PROFILE_NONCE=""
 [ -r "$d/ponwrt,oc-profile-abi" ] && [ -r "$d/ponwrt,uboot-source" ] && [ -r "$d/ponwrt,oc-request" ] || return 1
 [ "$(tr -d '\0' < "$d/ponwrt,oc-profile-abi")" = 1 ] &&
 [ "$(tr -d '\0' < "$d/ponwrt,uboot-source")" = '4686fb7f71d7a5f22a223b854fb0e5c291b48b48+ponwrt-oc-v1' ] || return 1
 oc_board || return 1
 case "$OC_BOARD" in nokia,xg-040g-md-ubi|nokia,xg-040g-mf-ubi) ;; *) return 1;; esac
 raw=$(tr -d '\0' < "$d/ponwrt,oc-request")
 printf '%s\n' "$raw" | grep -Eq '^v1:trial:[0-9]{4}:[0-9a-f]{32}$' || return 1
 rest=${raw#v1:trial:}; PROFILE_TARGET=${rest%%:*}; PROFILE_NONCE=${rest#*:}
 oc_uint "$PROFILE_TARGET" && [ "$PROFILE_TARGET" -ge 1050 ] && [ "$PROFILE_TARGET" -le 1600 ] && [ $((PROFILE_TARGET%50)) -eq 0 ]
}
profile_tested() {
 local t ts nonce now
 [ -f "$stress_last" ] && [ ! -L "$stress_last" ] && read -r t ts nonce < "$stress_last" || return 1
 [ "$t" = "$PROFILE_TARGET" ] && [ "$nonce" = "$PROFILE_NONCE" ] && oc_uint "$ts" || return 1
 now=$(oc_time) && [ "$now" -ge "$ts" ] && [ $((now-ts)) -le 120 ] && [ "$now" -ge 30 ] && ! oc_active
}
profile_status() {
 local tested=false confirmed=false
 if ! profile_request; then printf '{"candidate":false,"persistent":false}\n';return;fi
 profile_tested && tested=true || true
 if [ -f "$oc_state/profile-confirmed" ] && [ ! -L "$oc_state/profile-confirmed" ] &&
    [ "$(cat "$oc_state/profile-confirmed")" = "$PROFILE_TARGET $PROFILE_NONCE" ]; then confirmed=true;fi
 printf '{"candidate":true,"target_mhz":%d,"tested":%s,"confirmed":%s,"persistent":false}\n' "$PROFILE_TARGET" "$tested" "$confirmed"
}
confirm_profile() {
 local approved
 approved=$(printf '%s' "$1" | jsonfilter -e '@.confirm' 2>/dev/null)
 [ "$approved" = true ] && profile_request && profile_tested || { oc_error "No matching recent verified boot-profile test";return; }
 # Local boot success (uptime, temperature, valid CPU policy, stock readback).
 # Deliberately no WAN/PPPoE or Internet requirement.
 oc_probe && [ "$PROFILE_TARGET" = "$OC_MIN" ] || { oc_error "Stock CPU conditions no longer verified";return; }
 (umask 077; printf '%s %s\n' "$PROFILE_TARGET" "$PROFILE_NONCE" > "$oc_state/profile-confirmed") || { oc_error "Confirmation failed";return; }
 printf '{"result":"confirmed","persistent":false}\n'
}
