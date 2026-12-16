#!/bin/bash
# Keep the sysroot, installed packages, stamps, cargo_home and unfinished work.
# Compiler build trees would otherwise dominate the next runner's cache.
set -eu
cd build.CoreELEC-Amlogic-ng.arm-21
for pkg in gcc binutils cmake llvm rust; do
  [[ -f .stamps/$pkg/build_host ]] || continue
  for src in build/"$pkg"-*; do
    [[ -f $src/.libreelec-package ]] || continue
    grep -qx "INFO_PKG_NAME=\"$pkg\"" "$src/.libreelec-package" || continue
    if [[ $pkg == rust ]]; then
      rm -rf "$src/build" "$src/rust-snapshot"
    elif [[ $pkg == gcc ]]; then
      # gcc:target and gcc:init copy shared runtime libraries from this directory.
      find "$src/.x86_64-linux-gnu" -type f -name '*.o' -delete
      rm -rf "$src"/.x86_64-linux-gnu-bootstrap
    else
      rm -rf "$src"/.x86_64-linux-gnu "$src"/.x86_64-linux-gnu-bootstrap
    fi
  done
done
for pkg in cargo cargo-c; do
  if [[ -f .stamps/$pkg/build_host ]]; then
    rm -rf build/"$pkg"-[0-9]*/.x86_64-unknown-linux-gnu/target
  fi
done
du -sh .
df -h .
