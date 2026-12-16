#!/bin/bash
# Resolve only the packages in the selected build graph and their unpack inputs.
set -euo pipefail
mkdir -p "$RUNNER_TEMP/downloads"
jq -r '.[] | (.name, .unpacks[]) | split(":")[0]' "$RUNNER_TEMP/plan.json" |
  sort -u > "$RUNNER_TEMP/packages"
get_source() {
  local pkg=$1 log="$RUNNER_TEMP/downloads/$1.log"
  if ! timeout 6m ./scripts/get "$pkg" > "$log" 2>&1; then
    echo "::error title=Source fetch failed::$pkg"
    tail -18 "$log"
    return 1
  fi
}
export -f get_source
xargs -r -n1 -P4 bash -c 'get_source "$1"' _ < "$RUNNER_TEMP/packages"
du -sh sources
find sources -type f -name '*.sha256' | wc -l
