#!/bin/sh
set -eu
source="$1"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/lock" "$tmp/run"
export FIXTURE="$tmp"
export PATH="$tmp/bin:$PATH"
cat > "$tmp/bin/uci" <<'MOCK'
#!/bin/sh
case "$*" in
 *'get lucky.@lucky[0].watchdog') [ ! -e "$FIXTURE/uci-failed" ] || exit 1; cat "$FIXTURE/enabled";;
 *'get lucky.@lucky[0].enabled') cat "$FIXTURE/service";;
 *) echo "Unexpected UCI access" >&2; exit 51;;
esac
MOCK
cat > "$tmp/bin/crontab" <<'MOCK'
#!/bin/sh
[ "$1" = "-u" ] && [ "$2" = "root" ] && [ -f "$3" ] || exit 52
cp "$3" "$FIXTURE/root"
printf 'install\n' >> "$FIXTURE/crontab-calls"
MOCK
cat > "$tmp/bin/pidof" <<'MOCK'
#!/bin/sh
[ "$1" = crond ]
MOCK
cat > "$tmp/rc.common" <<'MOCK'
#!/bin/sh
[ "$2" = watchdog ] || exit 53
printf 'watchdog\n' >> "$FIXTURE/rc-calls"
MOCK
chmod +x "$tmp/bin/"*
sed -e "s|ROOT_CRONTAB=/etc/crontabs/root|ROOT_CRONTAB=$tmp/root|" \
 -e "s|/var/lock/lucky-watchdog.lock|$tmp/lock/watchdog.lock|" \
 -e "s|/var/run/lucky.stopped|$tmp/run/lucky.stopped|" \
 -e "s|/bin/sh /etc/rc.common /etc/init.d/lucky watchdog|/bin/sh $tmp/rc.common /etc/init.d/lucky watchdog|" \
 "$source" > "$tmp/watchdog"
chmod 755 "$tmp/watchdog"
entry='* * * * * [ -x /usr/libexec/lucky-watchdog ] && /usr/libexec/lucky-watchdog check # lucky-watchdog'
printf '%s\n' '5 * * * * /usr/local/bin/user-job' '* * * * * /usr/local/bin/lucky-user-custom' > "$tmp/expected"
cat "$tmp/expected" > "$tmp/root"
printf '%s\n' "$entry" "$entry" >> "$tmp/root"
printf '0\n' > "$tmp/enabled"; printf '0\n' > "$tmp/service"
"$tmp/watchdog" status | grep -q '"enabled":false,"scheduled":true,"paused":true'
"$tmp/watchdog" check
cmp "$tmp/root" "$tmp/expected"
[ "$(wc -l < "$tmp/crontab-calls")" -eq 1 ]
[ ! -e "$tmp/rc-calls" ]
"$tmp/watchdog" status | grep -q '"enabled":false,"scheduled":false,"paused":true'
"$tmp/watchdog" check
[ "$(wc -l < "$tmp/crontab-calls")" -eq 1 ]
printf '1\n' > "$tmp/enabled"; printf '1\n' > "$tmp/service"
printf '%s\n' "$entry" >> "$tmp/root"
cp "$tmp/root" "$tmp/expected-enabled"
"$tmp/watchdog" check
cmp "$tmp/root" "$tmp/expected-enabled"
[ "$(wc -l < "$tmp/rc-calls")" -eq 1 ]
[ "$(wc -l < "$tmp/crontab-calls")" -eq 1 ]
"$tmp/watchdog" status | grep -q '"enabled":true,"scheduled":true,"paused":false'
# A transient UCI read failure or unknown value must not delete an active job.
touch "$tmp/uci-failed"
"$tmp/watchdog" check
"$tmp/watchdog" sync
cmp "$tmp/root" "$tmp/expected-enabled"
[ "$(wc -l < "$tmp/crontab-calls")" -eq 1 ]
rm "$tmp/uci-failed"
printf 'invalid\n' > "$tmp/enabled"
"$tmp/watchdog" check
"$tmp/watchdog" sync
cmp "$tmp/root" "$tmp/expected-enabled"
[ "$(wc -l < "$tmp/crontab-calls")" -eq 1 ]
echo 'PASS watchdog: UCI failure/unknown option preserves active job'
echo 'PASS watchdog: disabled stale self-entry removed only, duplicates removed, users jobs preserved, idempotent, enabled recovery delegated'
