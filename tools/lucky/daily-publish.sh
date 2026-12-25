#!/usr/bin/env bash
# Trusted production step, called only after signing and before/after HTTPS validation.
set -euo pipefail
root=$PWD
feed=$PWD/feed
old_main=${GITHUB_SHA:?}
old_feed=$(cat "$RUNNER_TEMP/old-feed-sha")
old_cfg="$RUNNER_TEMP/old-config.json"
old_lock="$RUNNER_TEMP/old-lock.json"
pub="$RUNNER_TEMP/lucky-keys/lucky.pem"
arch=$(jq -er .arch lucky-feed.json)
url="$(jq -er .base_url lucky-feed.json)/packages.adb"
source tools/lucky/atomic-refs.sh
[[ "$GITHUB_REF" == refs/heads/main ]]
[[ "$(git rev-parse HEAD)" == "$old_main" && "$(git -C "$feed" rev-parse HEAD)" == "$old_feed" ]]
# No bootstrap and no signing step here; prepared existing feed must be present.
git -C "$feed" show "$old_feed:$arch/packages.adb" > "$RUNNER_TEMP/old-packages.adb"
"$APK" --keys-dir "$RUNNER_TEMP/lucky-keys" verify "$RUNNER_TEMP/old-packages.adb"
python3 -m http.server 16428 --bind 127.0.0.1 --directory "$feed" > "$RUNNER_TEMP/daily-http.log" 2>&1 &
pid=$!; trap 'kill "$pid" || true' EXIT
curl --retry 5 --retry-connrefused -fsS "http://127.0.0.1:16428/$arch/packages.adb" -o /dev/null
bash tools/lucky/verify-http.sh "http://127.0.0.1:16428/$arch/packages.adb" "$pub" lucky-feed.json
# Any unresolved formal firmware build or ref mutation means no switch.
tools/lucky/no-active-firmware.sh
gh auth setup-git
for repo in "$root" "$feed"; do
    git -C "$repo" config user.name 'github-actions[bot]'
    git -C "$repo" config user.email 'github-actions[bot]@users.noreply.github.com'
done
git -C "$feed" add -- "$arch"
git -C "$feed" commit -qm "Publish daily verified Lucky packages [skip ci]"
git add -- lucky-feed.json sources.lock.json
git commit -qm "Refresh Lucky stable version and exact official recipe [skip ci]"
new_main=$(git rev-parse HEAD)
new_feed=$(git -C "$feed" rev-parse HEAD)
cp lucky-feed.json "$RUNNER_TEMP/new-config.json"
cp sources.lock.json "$RUNNER_TEMP/new-lock.json"
push_lucky_refs "$root" "$feed" "$old_main" "$old_feed"
verify_public() {
    local cfg=$1 delay
    for delay in 0 10 30 60 120 120; do
        sleep "$delay"
        bash tools/lucky/verify-http.sh "$url" "$pub" "$cfg" && return 0
    done
    return 1
}
if verify_public lucky-feed.json; then
    echo 'Daily Lucky version published; no firmware Release dispatched.' >> "$GITHUB_STEP_SUMMARY"
    exit 0
fi
# Actual public verification still failed after propagation retries. Restore
# the previous signed index and version locks without changing a key or
# removing even briefly reachable new APK assets. If a later main commit
# changed unrelated content, keep it; refuse to overwrite a newer Lucky update.
echo 'Public verification failed; restoring previous signed index.' >&2
git fetch -q --depth=1 origin refs/heads/main
main_tip=$(git rev-parse FETCH_HEAD)
git checkout -q --detach "$main_tip"
cmp lucky-feed.json "$RUNNER_TEMP/new-config.json"
cmp sources.lock.json "$RUNNER_TEMP/new-lock.json"
[[ "$(git -C "$feed" rev-parse HEAD)" == "$new_feed" ]]
[[ "$(git ls-remote --exit-code origin refs/heads/lucky-apk-v1 | cut -f1)" == "$new_feed" ]]
cp "$RUNNER_TEMP/old-packages.adb" "$feed/$arch/packages.adb"
cp "$old_cfg" lucky-feed.json
cp "$old_lock" sources.lock.json
(cd "$feed/$arch"; sha256sum packages.adb *.apk ponwrt-lucky-v1.pem > sha256sums)
bash tools/lucky/verify-http.sh "http://127.0.0.1:16428/$arch/packages.adb" "$pub" lucky-feed.json
git -C "$feed" add -- "$arch/packages.adb" "$arch/sha256sums"
git -C "$feed" commit -qm "Restore last verified Lucky index [skip ci]"
git add -- lucky-feed.json sources.lock.json
git commit -qm "Restore last verified Lucky version locks [skip ci]"
# Local staging ref already points at earlier feed commit; rollback adds a
# forward commit on both refs, never force-push.
push_lucky_refs "$root" "$feed" "$main_tip" "$new_feed"
verify_public lucky-feed.json || echo 'Previous index restored atomically; HTTPS verification remains unavailable.' >&2
echo 'New public feed was not verified; previous signed index and locks restored.' >> "$GITHUB_STEP_SUMMARY"
exit 1
