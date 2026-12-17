#!/bin/bash
# Keep both CoreELEC installations in sync: Kodi links against sysroot,
# while scripts/install copies the stripped install_pkg into SYSTEM.
set -euo pipefail
export LC_ALL=C
build=build.CoreELEC-Amlogic-ng.arm-21
pkg=$build/install_pkg/libcec-8.1.7
stamp=$build/.stamps/libcec/build_target
paths=(include/libcec lib/pkgconfig/libcec.pc lib/cmake/libcec)
archive=$RUNNER_TEMP/cec/tree.tar.zst
verify() {
  bash tools/p3i-verify.sh cec
  local lib=$pkg/usr/lib/libcec.so.8.1.7
  readelf -h "$lib" | grep 'hard-float ABI'
  readelf --dyn-syms -W "$lib" |
    awk '$7 != "UND" && ($5 == "GLOBAL" || $5 == "WEAK") {print $4, $5, $6, $8}' |
    sort -u > "$RUNNER_TEMP/cec-exports"
  grep -E ' CECInitialise$' "$RUNNER_TEMP/cec-exports"
  grep -E ' CECDestroy$' "$RUNNER_TEMP/cec-exports"
  test -s "$pkg/usr/include/libcec/cec.h"
  test -s "$pkg/usr/lib/pkgconfig/libcec.pc"
  test -s "$stamp"
  # ICECAdapter uses virtual methods. A matching SONAME alone is insufficient.
  (cd "$pkg/usr"
   find "${paths[@]}" -type f -print0 | sort -z | xargs -0 sha256sum
   cat "$RUNNER_TEMP/cec-exports"
   readelf -d "$OLDPWD/$lib" | grep SONAME
  ) | sha256sum | cut -c1-32 > "$RUNNER_TEMP/cec-api"
  echo "abi=$(cat "$RUNNER_TEMP/cec-api")" >> "$GITHUB_OUTPUT"
  sha256sum "$lib" | tee -a "$GITHUB_STEP_SUMMARY"
}
case "$1" in
  kit)
    ./scripts/build_mt systemd swig:host
    test -s "$build/.stamps/systemd/build_target"
    test -s "$build/.stamps/swig/build_host"
    test ! -e "$stamp"
    tar -cf - "$build"/{toolchain,.stamps} | zstd -T2 -2 -o "$RUNNER_TEMP/kit.tar.zst" ;;
  export)
    verify
    sysroots=("$build"/toolchain/arm*-libreelec-linux-gnueabihf/sysroot/usr)
    sys=${sysroots[0]}
    diff -qr "$sys/include/libcec" "$pkg/usr/include/libcec"
    mkdir -p "$RUNNER_TEMP/cec"
    tar -cf - "$pkg" "$stamp" "$sys"/{include/libcec,lib/pkgconfig/libcec.pc,lib/cmake/libcec,lib/libcec.so*,bin/cec-client*,bin/cecc-client*} |
      zstd -T2 -2 -o "$archive" ;;
  import)
    ./scripts/clean libcec
    sysroots=("$build"/toolchain/arm*-libreelec-linux-gnueabihf/sysroot/usr)
    [[ ${#sysroots[@]} == 1 && -d ${sysroots[0]} ]]
    sys=${sysroots[0]}
    rm -rf -- "$sys"/{include/libcec,lib/pkgconfig/libcec.pc,lib/cmake/libcec,lib/libcec.so*,bin/cec-client*,bin/cecc-client*}
    tar --zstd -xf "$archive"
    verify
    diff -qr "$sys/include/libcec" "$pkg/usr/include/libcec"
    bash -ec '
      . config/options libcec
      . "$STAMPS/libcec/build_target"
      test "$STAMP_PKG_NAME" = libcec
      test "$STAMP_PKG_DEEPHASH" = "$(calculate_stamp)"
      test "$STAMP_BUILD_WITH_DEBUG" = "$BUILD_WITH_DEBUG"
    ' ;;
  inspect)
    tar --zstd -xf "$archive"
    verify
    mkdir -p target
    tar -C "$build/install_pkg" -cf target/T5-arm-libcec.tar libcec-8.1.7/usr
    ( cd target && sha256sum T5-arm-libcec.tar > T5-arm-libcec.tar.sha256 ) ;;
  *) exit 2 ;;
esac
