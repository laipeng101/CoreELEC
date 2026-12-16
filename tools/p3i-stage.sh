#!/bin/bash
set -euo pipefail
build=build.CoreELEC-Amlogic-ng.arm-21
case "$STAGE" in
  host) ./scripts/build_mt toolchain:host ;;
  sdk) ./scripts/build_mt toolchain ;;
  llvm|runtime) bash tools/p3i-payload.sh "$STAGE" ;;
  platform)
    mapfile -t goals < "$RUNNER_TEMP/goals"
    (( ${#goals[@]} > 0 ))
    ./scripts/build_mt "${goals[@]}"
    bash tools/p3i-verify.sh cec ;;
  cec)
    ./scripts/build_mt libcec
    bash tools/p3i-verify.sh cec
    mkdir -p target
    tar -C "$build/install_pkg" -cf target/T5-arm-libcec.tar libcec-8.1.7/usr
    ( cd target && sha256sum T5-arm-libcec.tar > T5-arm-libcec.tar.sha256 ) ;;
  drivers)
    if [[ $KERNEL_VARIANT == vsdb ]]; then
      ./scripts/clean opentee_linuxdriver
      ./scripts/clean linux
    fi
    ./scripts/build_mt linux-drivers opentee_linuxdriver wireguard-tools wireguard-linux-compat dovi5-prepare
    bash tools/p3i-verify.sh kernel ;;
  kodi|firmware)
    export P3I_IMPORT_DOVI="$PWD/$build/.p3i-dovi"
    P3I_DOVI_KEY=$(cat "$P3I_IMPORT_DOVI/key")
    export P3I_DOVI_KEY
    if [[ $STAGE == kodi ]]; then
      ./scripts/build_mt kodi
      bash tools/p3i-verify.sh kodi
    else
      IMAGE_SUFFIX="libcec8-$KERNEL_VARIANT" make release
      bash tools/p3i-verify.sh image
    fi ;;
  *) exit 2 ;;
esac
