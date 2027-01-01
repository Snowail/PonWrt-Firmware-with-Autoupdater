#!/bin/bash
# Offline native init semantic test; never invoke real ponctl.
set -euo pipefail
src=${1:?prepared pinned PON feed}
declare -A cfg=()
sections=(line0_omci)
calls=()
config_get(){ local k="$2.$3";printf -v "$1" '%s' "${cfg[$k]-}"; }
config_foreach(){ local fn=$1;shift 2;for name in "${sections[@]}";do "$fn" "$name" "$@";done; }
function /usr/sbin/ponctl(){
 calls+=("$*")
 printf 'synthetic private output\n'
}
# Native init functions only; no hardware.
source "$src/airoha-ponctl/files/pon.init"
cfg[line0.device]=pon0
cfg[line0.mode]=xgspon
cfg[line0.serial_number]=TESTAABBCCDD
cfg[line0.registration_id]=text:fixture-password
cfg[line0_omci.line]=line0
tmp=$(mktemp);trap 'rm -f "$tmp"' EXIT
check(){
 local expected=$1;calls=()
 apply_line line0 >"$tmp"
 [[ ${calls[1]} == "--device pon0 identity set --serial ${cfg[line0.serial_number]} --registration-id $expected" ]]
 # Mode-set output is non-sensitive; identity show output is suppressed.
 [[ $(wc -l <"$tmp") == 1 ]]
 [[ ${cfg[line0.registration_id]} == text:fixture-password ]]
}
zero=$(printf '%072d' 0)
cfg[line0_omci.auth_mode]='';check text:fixture-password
cfg[line0_omci.auth_mode]=unknown;check text:fixture-password
cfg[line0_omci.auth_mode]=password;check text:fixture-password
cfg[line0_omci.auth_mode]=loid;check "hex:$zero"
cfg[line0.mode]=epon-10g-1g;check text:fixture-password
cfg[line0.mode]=xgspon
cfg[duplicate.line]=line0;sections+=(duplicate);check text:fixture-password
printf 'PASS native PON init LOID zero runtime credential, password/legacy/EPON/ambiguous retained and no identity output\n'
