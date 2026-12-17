#!/bin/bash
# Overlay on the exact SDK + LLVM pair. Keep Cargo's tools, not registry state.
set -euo pipefail
export LC_ALL=C
build=build.CoreELEC-Amlogic-ng.arm-21
tools=$PWD/$build/toolchain
rust=$(bash -ec '. config/options rust; get_build_dir rust')
cargo=${rust#"$PWD/"}"/cargo_home"
inventory() {
  find "$build/toolchain" ! -type d -print0 | sort -z
}
verify() {
  local pkg target
  export CARGO_HOME=$PWD/$cargo RUST_TARGET_PATH=$tools/lib/rustlib
  export PATH="$CARGO_HOME/bin:$tools/bin:$PATH" LD_LIBRARY_PATH="$tools/lib:${LD_LIBRARY_PATH:-}"
  for pkg in rust cargo cargo-c; do
    bash -ec '
      . config/options "$1"
      . "$STAMPS/$1/build_host"
      test "$STAMP_PKG_NAME" = "$1"
      test "$STAMP_BUILD_WITH_DEBUG" = "$BUILD_WITH_DEBUG"
      test "$STAMP_PKG_DEEPHASH" = "$(calculate_stamp)"
    ' _ "$pkg"
  done
  test -s "$cargo/config.toml"
  test -x "$cargo/bin/cargo-cbuild"
  test -x "$cargo/bin/cargo-cinstall"
  "$tools/bin/rustc" --version
  "$tools/bin/cargo" --version
  "$tools/bin/cargo" cbuild --version
  "$tools/bin/cargo" cinstall --version
  target=$(basename "$RUST_TARGET_PATH"/arm*-libreelec-linux-gnueabihf.json .json)
  test -s "$RUST_TARGET_PATH/$target.json"
  echo 'pub fn probe() -> usize { std::mem::size_of::<usize>() }' |
    "$tools/bin/rustc" --target "$target" --crate-type lib --emit obj -o "$RUNNER_TEMP/probe.o" -
  readelf -h "$RUNNER_TEMP/probe.o" | grep 'Machine:.* ARM$'
}
case "$1" in
  build)
    inventory > "$RUNNER_TEMP/rust-before"
    ./scripts/build_mt cargo-c:host
    inventory > "$RUNNER_TEMP/rust-after"
    comm -z -13 "$RUNNER_TEMP/rust-before" "$RUNNER_TEMP/rust-after" > "$RUNNER_TEMP/rust-added"
    printf '%s\0' "$build"/.stamps/{rust,cargo,cargo-c}/build_host \
      "$cargo/bin" "$cargo/config.toml" >> "$RUNNER_TEMP/rust-added"
    verify
    tar -cf - --null -T "$RUNNER_TEMP/rust-added" |
      zstd -T2 -2 -o "$RUNNER_TEMP/rust.tar.zst" ;;
  restore)
    tar --zstd --keep-old-files --exclude='*/__pycache__/*' -xf "$RUNNER_TEMP/rust/rust.tar.zst"
    verify ;;
  *) exit 2 ;;
esac
