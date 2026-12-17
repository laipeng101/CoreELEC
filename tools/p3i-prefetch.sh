#!/bin/bash
# Resolve only the packages in the selected build graph and their unpack inputs.
set -euo pipefail
mkdir -p "$RUNNER_TEMP/downloads"
jq -r '.[] | (.name, .unpacks[]) | split(":")[0]' "$RUNNER_TEMP/plan.json" |
  sort -u > "$RUNNER_TEMP/packages"
get_source() {
  local pkg=$1 log="$RUNNER_TEMP/downloads/$1.log"
  case "$pkg" in
    ncurses|pigz|zlib|busybox|cairo|dbus|libdrm|libpciaccess|ntfs-3g_ntfsprogs|pixman|util-macros|xkeyboard-config)
      bash tools/p3i-mirror.sh "$pkg" > "$log.mirror" 2>&1 || { cat "$log.mirror"; return 1; }
      grep '^Verified ' "$log.mirror" || cat "$log.mirror" ;;
  esac
  if ! timeout 4m ./scripts/get "$pkg" > "$log" 2>&1; then
    if [[ ! -f $log.mirror ]] &&
       bash tools/p3i-mirror.sh "$pkg" > "$log.mirror" 2>&1 &&
       grep '^Verified ' "$log.mirror" && timeout 20s ./scripts/get "$pkg"; then
      return 0
    fi
    echo "::error title=Source fetch failed::$pkg"
    tail -18 "$log"
    echo
    return 1
  fi
  echo "Fetched $pkg"
}
export -f get_source
xargs -r -n1 -P6 bash -c 'get_source "$1"' _ < "$RUNNER_TEMP/packages"
du -sh sources
find sources -type f -name '*.sha256' | wc -l
