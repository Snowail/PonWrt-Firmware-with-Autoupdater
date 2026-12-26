#!/bin/sh
# Run on OLD firmware before intentionally flashing the manual test artifact.
# Read-only. Does not print user configuration, credentials, DNS hosts or IPs.
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
bad=0
for spec in 'openclash:clash_meta:openclash.config.enable' 'adguardhome:AdGuardHome:adguardhome.config.enabled' 'tailscale:tailscaled:tailscale.settings.service_enabled' 'lucky:lucky:lucky.@lucky[0].enabled'; do
    app=${spec%%:*}; rest=${spec#*:}; proc=${rest%%:*}; opt=${rest#*:}
    value="$(uci -q get "$opt" 2>/dev/null)"
    running=no; pidof "$proc" >/dev/null 2>&1 && running=yes
    if [ "$app" = openclash ]; then
        for name in clash clash_meta mihomo; do pidof "$name" >/dev/null 2>&1 && running=yes; done
    fi
    if [ ! -x "/etc/init.d/$app" ] && [ "$running" = no ]; then
        printf '%s: absent\n' "$app"; continue
    fi
    if [ "$app" = lucky ]; then
        path="$(uci -q get lucky.@lucky[0].configdir)"
        case "$path" in ""|/etc/config/lucky.daji) ;; *) echo "lucky: custom config path requires private manual backup"; bad=1;; esac
        echo "lucky: review DDNS, proxy, port forwarding, ACME, WoL and other configured services before migration"
    fi
    case "$value" in 0|off|false|disabled|no) enabled=no;; 1|on|true|enabled|yes) enabled=yes;; *) enabled=unknown;; esac
    # ubus procd state is a second signal; cannot claim a safe stopped state
    # when the service registry is inaccessible.
    report="$(ubus call service list "{\"name\":\"$app\"}" 2>/dev/null)" || { enabled=unknown; report=''; }
    if [ -n "$report" ]; then
        printf '%s' "$report" | jsonfilter -q -e "@.$app.instances[*].running" 2>/dev/null | grep -qx true && running=yes
    fi
    printf '%s: enabled=%s running=%s\n' "$app" "$enabled" "$running"
    [ "$enabled" = no ] && [ "$running" = no ] || bad=1
done
dhcp="$(uci -q show dhcp 2>/dev/null)" || { echo 'dns-config: unknown'; exit 2; }
# If dnsmasq DNS is disabled, or it forwards to a loopback service on a
# custom port, removing an old proxy/filter may strand the router. Do not
# reveal the actual upstream configuration and do not automatically edit it.
if printf '%s\n' "$dhcp" | grep -Eq '\.port=.0.$|\.server=.*(127\.|::1|\[::1\])'; then
    echo 'dns-config: requires manual verification'; bad=1
else
    echo 'dns-config: no obvious old local upstream reference (verify DNS yourself)'
fi
if [ "$bad" = 1 ]; then
    echo 'STOP: intentionally disable/migrate former services and verify local LAN/DNS first.'
    exit 2
fi
echo 'Preflight passed basic checks. Verify local LAN management, DNS and private config backup before manually flashing.'
