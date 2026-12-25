#!/usr/bin/env bash
# Read exact official GitHub repository file at an immutable commit. Prefer
# authenticated Contents API in CI; raw endpoint fallback uses same commit.
# This helper retrieves PUBLIC source files only. mktemp starts at 0600;
# uhttpd refuses static resources without S_IROTH, even if running as root.
# Set an explicit mode before the atomic rename on both download paths.
set -euo pipefail
repo=${1:?}; pin=${2:?}; path=${3:?}; output=${4:?}
[[ "$repo" =~ ^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$ && "$pin" =~ ^[0-9a-f]{40}$ && "$path" =~ ^[a-zA-Z0-9_./-]+$ && "$path" != /* && "$path" != *..* ]]
tmp=$(mktemp "${output}.XXXXXX"); trap 'rm -f "$tmp"' EXIT
if [[ -n "${GH_TOKEN:-}" ]] && command -v gh >/dev/null; then
    for delay in 0 2 5; do
        sleep "$delay"
        if gh api -H 'Accept: application/vnd.github.raw+json' "repos/$repo/contents/$path?ref=$pin" > "$tmp" && [[ -s "$tmp" ]]; then
            chmod 0644 "$tmp"
            mv -f "$tmp" "$output"; exit 0
        fi
    done
fi
curl -fsSL --retry 5 --retry-all-errors "https://raw.githubusercontent.com/$repo/$pin/$path" -o "$tmp"
[[ -s "$tmp" ]]
chmod 0644 "$tmp"
mv -f "$tmp" "$output"
