#!/usr/bin/env bash
# Source helper; both refs are fast-forward or neither changes.
push_lucky_refs() {
    local root=$1 feed=$2 old_main=$3 old_feed=$4 remote_main remote_feed new_main new_feed
    remote_main=$(git -C "$root" ls-remote --exit-code origin refs/heads/main | cut -f1) || return 1
    remote_feed=$(git -C "$root" ls-remote --exit-code origin refs/heads/lucky-apk-v1 | cut -f1) || return 1
    [[ "$remote_main" == "$old_main" && "$remote_feed" == "$old_feed" ]] || { echo 'Remote refs changed; refuse publication.' >&2; return 1; }
    new_main=$(git -C "$root" rev-parse HEAD)
    new_feed=$(git -C "$feed" rev-parse HEAD)
    [[ "$new_main" != "$old_main" && "$new_feed" != "$old_feed" ]] || return 1
    # Import only the local feed metadata/packaged files into the trusted git
    # repo; git treats these as objects and never runs package code.
    git -C "$root" fetch --no-tags --update-shallow "$feed" HEAD:refs/heads/lucky-daily-staged || return 1
    if git -C "$root" push --atomic origin HEAD:refs/heads/main refs/heads/lucky-daily-staged:refs/heads/lucky-apk-v1; then
        return 0
    fi
    # Connection can fail after the atomic server transaction. Verify both
    # server tips before declaring failure; never force-push either ref.
    remote_main=$(git -C "$root" ls-remote --exit-code origin refs/heads/main | cut -f1) || return 1
    remote_feed=$(git -C "$root" ls-remote --exit-code origin refs/heads/lucky-apk-v1 | cut -f1) || return 1
    [[ "$remote_main" == "$new_main" && "$remote_feed" == "$new_feed" ]]
}
