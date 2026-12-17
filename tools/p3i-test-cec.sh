#!/bin/bash
set -eo pipefail
. tools/p3i-sources.sh
. packages/devel/libcec/package.mk
tmp=$(mktemp -d)
curl --retry 3 -fsSL "$PKG_URL" -o "$tmp/cec.tar.gz"
echo "$PKG_SHA256  $tmp/cec.tar.gz" | sha256sum -c -
mkdir "$tmp/base"
tar -xzf "$tmp/cec.tar.gz" --strip-components=1 -C "$tmp/base"
cp -a "$tmp/base" "$tmp/src"

for p in packages/devel/libcec/patches/*.patch projects/Amlogic-ce/patches/libcec/*.patch; do
  patch --batch --fuzz=0 -d "$tmp/src" -p1 < "$p"
done
cmake -S "$tmp/src" -B "$tmp/build" $PKG_CMAKE_OPTS_TARGET -DCMAKE_BUILD_TYPE=Release
cp "$tmp/src/include/version.h" "$tmp/base/include/"
case "$1" in
  compile)
    cmake --build "$tmp/build" -j4
    cmake --install "$tmp/build" --prefix "$tmp/stage"
    readelf -d "$tmp/stage/lib/libcec.so" | grep -F '[libcec.so.8]'
    strings "$tmp/stage/bin/cec-client" | grep -Fx 'libcec.so.8'
    find "$tmp/build" -name AOCECAdapterCommunication.cpp.o -print | grep AOCEC ;;
  addresses)
    dir=drivers/amlogic/cec
    mkdir -p "$tmp/kernel/$dir"
    for f in hdmi_aocec_api.c hdmi_ao_cec.c; do
      curl --retry 3 -fsSL "https://raw.githubusercontent.com/pannal/linux-amlogic/$linux/$dir/$f" -o "$tmp/kernel/$dir/$f"
    done
    python3 packages/devel/libcec/tests/test-aocec-addresses.py --libcec-source "$tmp/base" --kernel-source "$tmp/kernel" ;;
  lifetime)
    python3 packages/devel/libcec/tests/test-cec-lifetime.py --source "$tmp/src" --output "$tmp/lifetime" ;;
  power)
    python3 packages/devel/libcec/tests/test-activation.py "$tmp/src" "$tmp"
    python3 packages/devel/libcec/tests/test-power-toggle.py --source "$tmp/src" --baseline "$tmp/base" \
      --upstream-press "$tmp/base/src/libcec/implementations/CECCommandHandler.cpp" --output "$tmp/power" ;;
  *) exit 2 ;;
esac
