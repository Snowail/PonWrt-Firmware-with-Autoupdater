#!/usr/bin/env bash
# Verify both API and raw download branches under restrictive umask.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
mkdir "$work/bin"
cat > "$work/bin/gh" <<'EOF'
#!/bin/sh
[ "$FAKE_GH" = ok ] || exit 1
printf 'public API fixture\n'
EOF
cat > "$work/bin/curl" <<'EOF'
#!/bin/sh
[ "$FAKE_CURL" = ok ] || exit 1
while [ "$#" -gt 0 ]; do
  if [ "$1" = -o ]; then printf 'public raw fixture\n' > "$2"; exit 0; fi
  shift
done
exit 1
EOF
# Failed API fallback normally sleeps; do not delay local fake fixtures.
printf '#!/bin/sh\nexit 0\n' > "$work/bin/sleep"
chmod 0755 "$work/bin/"*
export PATH="$work/bin:$PATH" GH_TOKEN=fixture FAKE_GH=ok FAKE_CURL=fail
umask 077
fetch=(bash "$repo/tools/fetch-pinned-github.sh" example/public aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa path/public.js "$work/public.js")
"${fetch[@]}"
[[ $(stat -c %a "$work/public.js") == 644 && $(cat "$work/public.js") == 'public API fixture' ]]
export FAKE_GH=fail FAKE_CURL=ok
"${fetch[@]}"
[[ $(stat -c %a "$work/public.js") == 644 && $(cat "$work/public.js") == 'public raw fixture' ]]
export FAKE_CURL=fail
if "${fetch[@]}"; then echo 'Unexpected failed fetch success'; exit 1; fi
[[ $(stat -c %a "$work/public.js") == 644 && $(cat "$work/public.js") == 'public raw fixture' ]]
[[ $(find "$work" -maxdepth 1 -name 'public.js*' | wc -l) == 1 ]]
echo 'PASS pinned public-source fetch API/raw 0644 under umask 077, atomic failure preservation'
