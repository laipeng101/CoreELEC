#!/bin/bash
# Send just the installed compiler files to the SDK, or just libdovi to Kodi.
# Never overlay a second sysroot, package database or compiler over a live one.
set -euo pipefail
export LC_ALL=C
build=build.CoreELEC-Amlogic-ng.arm-21
archive=$RUNNER_TEMP/tree.tar.zst
inventory() {
  find "$build/toolchain" ! -type d -print0 | sort -z
}
case $1 in
  llvm)
    inventory > "$RUNNER_TEMP/before"
    ./scripts/build_mt llvm:host
    bash tools/p3i-verify.sh checkpoint llvm
    inventory > "$RUNNER_TEMP/after"
    comm -z -13 "$RUNNER_TEMP/before" "$RUNNER_TEMP/after" > "$RUNNER_TEMP/added"
    # scripts/build checks this stamp against the current calculate_stamp.
    printf '%s\0' "$build/.stamps/llvm/build_host" >> "$RUNNER_TEMP/added"
    grep -zFx "$build/toolchain/bin/llvm-config" "$RUNNER_TEMP/added" > /dev/null
    tar -cf - --null -T "$RUNNER_TEMP/added" | zstd -T2 -2 -o "$archive" ;;
  runtime)
    export P3I_EXPORT_DOVI="$RUNNER_TEMP/dovi"
    ./scripts/build_mt libdovi
    bash tools/p3i-verify.sh checkpoint runtime
    cd "$P3I_EXPORT_DOVI"
    find usr -name libdovi.a | grep libdovi.a
    find usr -name '*.h' | grep -F '.h'
    find usr -name '*.pc' | grep -F '.pc'
    tar -cf - usr | zstd -T2 -2 -o "$archive" ;;
  *) exit 2 ;;
esac
