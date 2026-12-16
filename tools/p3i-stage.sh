#!/bin/bash
set -euo pipefail
build=build.CoreELEC-Amlogic-ng.arm-21
case "$STAGE" in
  sdk) ./scripts/build_mt toolchain ;;
  llvm) ./scripts/build_mt llvm:host ;;
  runtime) ./scripts/build_mt libdovi ;;
  cec) ./scripts/build_mt libcec ;;
  kodi)
    ./scripts/build_mt libcec
    bash tools/p3i-verify.sh cec
    ./scripts/build_mt kodi ;;
  firmware)
    if [[ $KERNEL_VARIANT == vsdb ]]; then ./scripts/clean linux; fi
    IMAGE_SUFFIX="libcec8-$KERNEL_VARIANT" make release ;;
  *) exit 2 ;;
esac
bash tools/p3i-verify.sh compiler
case "$STAGE" in
  llvm)
    export LD_LIBRARY_PATH="$PWD/$build/toolchain/lib"
    targets=$("$build/toolchain/bin/llvm-config" --targets-built)
    echo "LLVM targets $targets"
    [[ " $targets " == *" ARM "* && " $targets " == *" X86 "* ]] ;;
  runtime)
    test -x "$build/toolchain/bin/cargo"
    "$build/toolchain/bin/rustc" --version
    find "$build/toolchain/lib/rustlib" -path '*/arm*-libreelec-linux-gnueabihf/lib/libstd-*.rlib' | grep libstd
    find "$build/toolchain" -name libdovi.a | grep libdovi.a ;;
  cec)
    bash tools/p3i-verify.sh cec
    mkdir -p target
    tar -C "$build/install_pkg" -cf target/T5-arm-libcec.tar libcec-8.1.7/usr
    ( cd target && sha256sum T5-arm-libcec.tar > T5-arm-libcec.tar.sha256 ) ;;
  kodi) bash tools/p3i-verify.sh kodi ;;
  firmware) bash tools/p3i-verify.sh image ;;
esac
