#!/bin/bash
set -euo pipefail
check_lib() {
  local lib=$1/usr/lib/libcec.so.8
  test "$(readlink "$lib")" = libcec.so.8.1.7
  readelf -h "$lib" | grep 'Machine:.* ARM$'
  readelf -d "$lib" | grep -F '[libcec.so.8]'
  strings "$lib" | grep -F AOCEC > /dev/null
  test ! -L "$1/usr/lib/libcec.so.6"
}

check_kodi() {
  local bin=$1/usr/lib/kodi/kodi.bin
  readelf -h "$bin" | grep 'Machine:.* ARM$'
  readelf -A "$bin" | grep 'Tag_ABI_VFP_args: VFP registers'
  local libraries
  libraries=$(readelf -d "$bin" | grep -F '[libcec.so.')
  echo "$libraries"
  [[ $libraries == *'[libcec.so.8]' && $libraries != *$'\n'* ]]
}

case "$1" in
  compiler)
    compiler=(build.CoreELEC-*/toolchain/bin/arm*-libreelec-linux-gnueabihf-g++)
    test "${#compiler[@]}" = 1
    echo 'int main() { return 0; }' | "${compiler[0]}" -x c++ - -o "$RUNNER_TEMP/probe"
    readelf -h "$RUNNER_TEMP/probe" | grep 'Machine:.* ARM build.CoreELEC-*/install_pkg/libcec-* ;;
  kodi)
    check_lib build.CoreELEC-*/install_pkg/libcec-*
    check_kodi build.CoreELEC-*/install_pkg/kodi-aml-*
    grep -F 'iButtonRepeatDelayMs = GetSettingInt("double_tap_timeout_ms")' \
      build.CoreELEC-*/build/kodi-aml-*/xbmc/peripherals/devices/PeripheralCecAdapter.cpp
    mkdir -p target
    tar -cf target/T5-ARM-components.tar -C "$(echo build.CoreELEC-*/install_pkg)" \
      libcec-8.1.7/usr/lib libcec-8.1.7/usr/bin kodi-aml-4.9-21.3/usr/lib/kodi/kodi.bin
    ( cd target && sha256sum T5-ARM-components.tar > T5-ARM-components.tar.sha256 ) ;;
  image)
    . tools/p3i-sources.sh
    edid=drivers/amlogic/media/vout/hdmitx/hdmi_tx_20/hdmi_tx_edid.c
    test "$(git -C "$HOME/linux-amlogic-local" rev-parse HEAD)" = "$linux"
    cmp "$HOME/linux-amlogic-local/$edid" build.CoreELEC-*/build/linux-amlogic-*/"$edid"
    sha256sum build.CoreELEC-*/install_pkg/{kodi-aml-*/usr/lib/kodi/kodi.bin,libcec-*/usr/lib/libcec.so.8.1.7}
    cd target
    set -- CoreELEC-*.tar
    test "$#" = 1
    sha256sum "$1" | tee "$1.sha256"
    tmp=$(mktemp -d)
    tar -xf "$1" --strip-components=1 -C "$tmp"
    cd "$tmp"
    md5sum -c target/{KERNEL,SYSTEM}.md5
    unsquashfs -no-progress -d root target/SYSTEM etc/os-release usr/lib/kodi usr/lib/libcec.so\* usr/bin/cec-client\*
    grep -F "BUILD_ID=\"$GITHUB_SHA\"" root/etc/os-release
    grep -F 'COREELEC_ARCH="Amlogic-ng.arm"' root/etc/os-release
    grep -F "BUILDER_NAME=\"$BUILDER_NAME\"" root/etc/os-release
    check_lib root
    check_kodi root
    # The command-line client uses cecloader.h and dlopen, unlike Kodi.
    strings root/usr/bin/cec-client | grep -Fx 'libcec.so.8'
    test -f root/usr/lib/kodi/kodi-config
    if grep -F 'libcec.so.6' root/usr/lib/kodi/kodi-config; then exit 1; fi ;;
  *) exit 2 ;;
esac
 ;;
  cec) check_lib build.CoreELEC-*/install_pkg/libcec-* ;;
  kodi)
    check_lib build.CoreELEC-*/install_pkg/libcec-*
    check_kodi build.CoreELEC-*/install_pkg/kodi-aml-*
    grep -F 'iButtonRepeatDelayMs = GetSettingInt("double_tap_timeout_ms")' \
      build.CoreELEC-*/build/kodi-aml-*/xbmc/peripherals/devices/PeripheralCecAdapter.cpp
    mkdir -p target
    tar -cf target/T5-ARM-components.tar -C "$(echo build.CoreELEC-*/install_pkg)" \
      libcec-8.1.7/usr/lib libcec-8.1.7/usr/bin kodi-aml-4.9-21.3/usr/lib/kodi/kodi.bin
    ( cd target && sha256sum T5-ARM-components.tar > T5-ARM-components.tar.sha256 ) ;;
  image)
    . tools/p3i-sources.sh
    edid=drivers/amlogic/media/vout/hdmitx/hdmi_tx_20/hdmi_tx_edid.c
    test "$(git -C "$HOME/linux-amlogic-local" rev-parse HEAD)" = "$linux"
    cmp "$HOME/linux-amlogic-local/$edid" build.CoreELEC-*/build/linux-amlogic-*/"$edid"
    sha256sum build.CoreELEC-*/install_pkg/{kodi-aml-*/usr/lib/kodi/kodi.bin,libcec-*/usr/lib/libcec.so.8.1.7}
    cd target
    set -- CoreELEC-*.tar
    test "$#" = 1
    sha256sum "$1" | tee "$1.sha256"
    tmp=$(mktemp -d)
    tar -xf "$1" --strip-components=1 -C "$tmp"
    cd "$tmp"
    md5sum -c target/{KERNEL,SYSTEM}.md5
    unsquashfs -no-progress -d root target/SYSTEM etc/os-release usr/lib/kodi usr/lib/libcec.so\* usr/bin/cec-client\*
    grep -F "BUILD_ID=\"$GITHUB_SHA\"" root/etc/os-release
    grep -F 'COREELEC_ARCH="Amlogic-ng.arm"' root/etc/os-release
    grep -F "BUILDER_NAME=\"$BUILDER_NAME\"" root/etc/os-release
    check_lib root
    check_kodi root
    # The command-line client uses cecloader.h and dlopen, unlike Kodi.
    strings root/usr/bin/cec-client | grep -Fx 'libcec.so.8'
    test -f root/usr/lib/kodi/kodi-config
    if grep -F 'libcec.so.6' root/usr/lib/kodi/kodi-config; then exit 1; fi ;;
  *) exit 2 ;;
esac
