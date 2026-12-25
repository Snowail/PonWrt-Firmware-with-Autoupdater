#!/usr/bin/env bash
set -euo pipefail
# Refuse to change a feed while the formal firmware pipeline could still be
# checking a different version lock. API/network errors fail closed.
runs=$(gh api --paginate "repos/$GITHUB_REPOSITORY/actions/workflows/build.yml/runs?branch=main&per_page=100" --jq '.workflow_runs[] | .status')
if awk 'NF && $0!="completed"{busy=1} END{exit !busy}' <<<"$runs"; then
    echo 'Formal firmware workflow is active; defer Lucky publication.' >&2
    exit 1
fi
