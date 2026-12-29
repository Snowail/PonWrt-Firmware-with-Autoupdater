#!/usr/bin/env bash
# Test-only pinned vendor APK imports, original vendor signature verified first.
set -euo pipefail
# Never authorize signed test imports on main or an unapproved V4 model.
scope_allowed() {
    [[ "${PONWRT_LUCKY_IPTV_TEST:-0}" == 1 ]] || return 1
    case "${GITHUB_REF:-}" in
        refs/heads/lucky-iptv-dae-test) return 0 ;;
        refs/heads/dae-kernel-support-test|refs/heads/dae-core-preinstall-test|refs/heads/ponwrt-core-feature-integration-test|refs/heads/ponwrt-v2-native-ui-test)
            [[ "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 ]] ;;
        refs/heads/ponwrt-v4-dual-mode-test|refs/heads/ponwrt-v5-md-test|refs/heads/ponwrt-v55-graphite-test)
            [[ "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 && "${PONWRT_DUAL_UI:-0}" == 1 && "${PONWRT_SOC:-}" == an7581 && "${PONWRT_DEVICE:-}" == nokia_xg-040g-md-ubi ]] ;;
        *) return 1 ;;
    esac
}
# Side-effect-free test of precisely the same restriction used before fetch.
if [[ "${1:-}" == --check-scope ]]; then scope_allowed; exit; fi
scope_allowed || { echo 'IPTV signed test imports not allowed on this branch' >&2; exit 1; }
apk=$(realpath "${1:?}"); files=$(realpath "${2:?}"); stage=$(realpath -m "${3:?}"); feed=$(realpath "${4:?}")
repo=$(cd "$(dirname "$0")" && pwd)
cfg="$repo/inputs.json"
mkdir -p "$stage/keys" "$stage/payload"
cp "$repo/immortalwrt-snapshots.pem" "$stage/keys/"
actual=$(openssl pkey -pubin -in "$stage/keys/immortalwrt-snapshots.pem" -outform DER|sha256sum|cut -d' ' -f1)
[[ "$actual" == "$(jq -er .key_der_sha256 "$cfg")" ]]
base=$(jq -er .source "$cfg")
while IFS= read -r spec; do
  name=$(jq -er .name <<<"$spec"); ver=$(jq -er .version <<<"$spec"); section=$(jq -er .section <<<"$spec"); expected=$(jq -er .sha256 <<<"$spec")
  [[ "$name" =~ ^[a-z0-9][a-z0-9-]+$ && "$ver" =~ ^[0-9A-Za-z.~+-]+$ && "$section" =~ ^(packages|luci|base)$ && "$expected" =~ ^[0-9a-f]{64}$ ]]
  f="$stage/payload/$name-$ver.apk"
  curl -fsSL --retry 5 --retry-all-errors "$base/$section/${f##*/}" -o "$f"
  printf '%s  %s\n' "$expected" "$f" | sha256sum -c -
  "$apk" --keys-dir "$stage/keys" verify "$f"
  "$apk" adbdump --format json "$f" | jq -e --argjson spec "$spec" '.info as $i|$i.name==$spec.name and $i.version==$spec.version and $i.arch==$spec.arch and (($i.depends|sort)==($spec.depends|sort))'
  cp "$f" "$feed/"
done < <(jq -c '.packages[]' "$cfg")
# No assumed upstream LAN/WAN or firewall rule activation. The user chooses
# interface names, VLAN, zones and source network manually before enabling.
mkdir -p "$files/etc/config"
cat > "$files/etc/config/igmpproxy" <<'UCI'
config igmpproxy
	option quickleave '0'

# Set accurate upstream/downstream interfaces and zones for your provider.
# No active interfaces are predefined. Enable the service only when configured.
UCI
chmod 0600 "$files/etc/config/igmpproxy"
# udpxy supplies its own option disabled '1'; additionally both services are
# disabled in ImageBuilder's startup symlinks.
echo 'PASS original ImmortalWrt signed IPTV/OpenSSL APKs exact name/version/architecture/dependencies/hash'
