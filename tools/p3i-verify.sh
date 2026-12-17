#!/bin/bash
set -euo pipefail
verify_dir=$(cd "$(dirname "$0")" && pwd)
check_lib() {
  local lib=$1/usr/lib/libcec.so.8
  test "$(readlink "$lib")" = libcec.so.8.1.7
  readelf -h "$lib" | grep 'Machine:.* ARM$'
  readelf -d "$lib" | grep -E '\(SONAME\).*\[libcec\.so\.8\]'
  strings "$lib" | grep -F AOCEC > /dev/null
  test ! -L "$1/usr/lib/libcec.so.6"
}

check_kodi() {
  local bin=$1/usr/lib/kodi/kodi.bin
  python3 "$verify_dir/p3i-check-cec-menu.py" "$1/usr/share/kodi"
  strings "$bin" | grep -Fx 'special://xbmc/system/settings/cec-zh-cn.po' > /dev/null
  strings "$bin" | grep -F 'GUI PCM negotiated' > /dev/null
  readelf -h "$bin" | grep 'Machine:.* ARM$'
  readelf -A "$bin" | grep 'Tag_ABI_VFP_args: VFP registers'
  local libraries
  libraries=$(readelf -d "$bin" | grep -E '\(NEEDED\).*\[libcec\.so\.')
  echo "$libraries"
  [[ $libraries == *'[libcec.so.8]' && $libraries != *$'\n'* ]]
}

case "$1" in
  compiler)
    bin=(build.CoreELEC-*/toolchain/bin)
    export PATH="$PWD/$bin:$PATH"
    run_probe() {
      echo 'int main() { return 0; }' | "$1" -x "$2" - -o "$RUNNER_TEMP/probe"
      readelf -h "$RUNNER_TEMP/probe" | grep "Machine:.*$3"
    }
    run_probe "$bin"/host-gcc c X86-64
    run_probe "$bin"/host-g++ c++ X86-64
    [[ ${2:-} == host ]] && exit 0
    run_probe "$bin"/arm*-libreelec-linux-gnueabihf-gcc c ' ARM$'
    run_probe "$bin"/arm*-libreelec-linux-gnueabihf-g++ c++ ' ARM$' ;;
  cec) check_lib build.CoreELEC-*/install_pkg/libcec-* ;;
  checkpoint)
    case "$2" in
      host|llvm) bash "$0" compiler host ;;
      *) bash "$0" compiler ;;
    esac
    tools=$PWD/build.CoreELEC-Amlogic-ng.arm-21/toolchain
    case "$2" in
      host|sdk) ;;
      drivers)
        pkg=$PWD/build.CoreELEC-Amlogic-ng.arm-21/install_pkg
        for f in Image.lzo System.map Module.symvers; do
          test -s "$pkg"/linux-amlogic-*/.image/"$f"
        done
        cmp "$pkg"/linux-amlogic-*/.image/Module.symvers \
          "$pkg"/dovi5-prepare-*/usr/lib/coreelec/dovi5-Module.symvers ;;
      platform) bash "$0" cec ;;
      llvm)
        targets=$("$tools/bin/llvm-config" --targets-built)
        [[ " $targets " == *" ARM "* && " $targets " == *" X86 "* ]] ;;
      runtime)
        "$tools/bin/cargo" --version
        "$tools/bin/rustc" --version
        find "$tools/lib/rustlib" -path '*/arm*-libreelec-linux-gnueabihf/lib/libstd-*.rlib' | grep libstd
        find "$tools" -name libdovi.a | grep libdovi.a ;;
      kodi) bash "$0" kodi-input ;;
      *) exit 2 ;;
    esac ;;
  kodi|kodi-input|kodi-bundle)
    check_lib build.CoreELEC-*/install_pkg/libcec-*
    check_kodi build.CoreELEC-*/install_pkg/kodi-aml-*
    if [[ $1 != kodi-bundle ]]; then
      grep -F 'iButtonRepeatDelayMs = GetSettingInt("double_tap_timeout_ms")' \
      build.CoreELEC-*/build/kodi-aml-*/xbmc/peripherals/devices/PeripheralCecAdapter.cpp
    fi
    [[ $1 == kodi-input ]] && exit 0
    mkdir -p target
    tar -cf target/T5-ARM-components.tar -C "$(echo build.CoreELEC-*/install_pkg)" \
      libcec-8.1.7/usr/lib libcec-8.1.7/usr/bin kodi-aml-4.9-21.3/usr/lib/kodi/kodi.bin \
      kodi-aml-4.9-21.3/usr/share/kodi/{system/settings/cec-zh-cn.po,addons/resource.language.en_gb/resources/strings.po,system/peripherals.xml}
    ( cd target && sha256sum T5-ARM-components.tar > T5-ARM-components.tar.sha256 ) ;;
  kernel|image)
    . tools/p3i-sources.sh
    edid=drivers/amlogic/media/vout/hdmitx/hdmi_tx_20/hdmi_tx_edid.c
    test "$(git -C "$HOME/linux-amlogic-local" rev-parse HEAD)" = "$linux"
    cmp "$HOME/linux-amlogic-local/$edid" build.CoreELEC-*/build/linux-amlogic-*/"$edid"
    [[ $1 == kernel ]] && exit 0
    installed=$PWD/build.CoreELEC-Amlogic-ng.arm-21/install_pkg
    kodi=$installed/kodi-aml-4.9-21.3/usr/lib/kodi/kodi.bin
    lib=$installed/libcec-8.1.7/usr/lib/libcec.so.8.1.7
    sha256sum "$kodi" "$lib"
    cd target
    set -- CoreELEC-*.tar
    test "$#" = 1
    if [[ ! -f $1.sha256 ]]; then sha256sum "$1" > "$1.sha256"; fi
    sha256sum -c "$1.sha256"
    tee -a "$GITHUB_STEP_SUMMARY" < "$1.sha256"
    tmp=$(mktemp -d)
    tar -xf "$1" --strip-components=1 -C "$tmp"
    cd "$tmp"
    md5sum -c target/{KERNEL,SYSTEM}.md5
    cmp target/KERNEL "$installed"/linux-amlogic-*/.image/Image.lzo
    addons=(repository.dontpanic repository.p3i service.p3i.sb)
    unsquashfs -no-progress -d root target/SYSTEM opt etc/os-release usr/lib/kodi \
      usr/share/kodi/{system/settings/cec-zh-cn.po,addons/resource.language.en_gb/resources/strings.po,system/peripherals.xml} \
      usr/lib/libcec.so\* usr/bin/cec-client\* "${addons[@]/#/usr/share/kodi/addons/}"
    test "$(readlink root/opt)" = /storage/.opt
    cmp "$kodi" root/usr/lib/kodi/kodi.bin
    cmp "$lib" root/usr/lib/libcec.so.8.1.7
    for id in "${addons[@]}"; do
      cmp "$P3I_ADDONS_DIR/$id/addon.xml" "root/usr/share/kodi/addons/$id/addon.xml"
    done
    grep -F "BUILD_ID=\"$GITHUB_SHA\"" root/etc/os-release
    grep -F 'COREELEC_ARCH="Amlogic-ng.arm"' root/etc/os-release
    grep -F "BUILDER_NAME=\"p3i-cec8-$KERNEL_VARIANT\"" root/etc/os-release
    check_lib root
    check_kodi root
    # The command-line client uses cecloader.h and dlopen, unlike Kodi.
    strings root/usr/bin/cec-client | grep -Fx 'libcec.so.8'
    test -f root/usr/lib/kodi/kodi-config
    if grep -F 'libcec.so.6' root/usr/lib/kodi/kodi-config; then exit 1; fi ;;
  *) exit 2 ;;
esac
