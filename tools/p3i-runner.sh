#!/bin/bash
set -eo pipefail
if [[ ${1:-} == logs ]]; then
  df -h .
  du -sh build.*/{toolchain,.ccache*,*} 2>/dev/null | sort -h | tail -15 || true
  find build.*/.threads/logs -type f -printf '%T@ %p\n' | sort -nr | head -5 | cut -d' ' -f2- | xargs -r tail -n 70 || true
  exit 0
fi

# GitHub may schedule consecutive jobs on different CPU generations.
lscpu | grep -E 'Architecture:|Model name:'
sudo apt-get -o Acquire::Retries=3 update -qq
sudo apt-get -o Acquire::Retries=3 install --no-upgrade -y --no-install-recommends bc gawk gperf patchutils lzop rdfind zstd libncurses-dev libjson-perl libparse-yapp-perl libxml-parser-perl xfonts-utils xsltproc default-jre-headless build-essential rpcsvc-proto unzip zip rsync squashfs-tools
df -h .
free -h
nproc
mkdir -p .coreelec
cat > .coreelec/options <<EOF
HOST_CPU_FLAGS="-march=x86-64 -mtune=generic"
BUILDER_NAME="p3i-cec8-${KERNEL_VARIANT:-t5}"
CCACHE_CACHE_SIZE=750M
EOF
./scripts/checkdeps
(
  . config/options ""
  printf '%s\n' "$HOST_CFLAGS" "$HOST_CXXFLAGS" "$TARGET_CFLAGS" "$BUILDER_NAME"
  [[ $HOST_CFLAGS == "-march=x86-64 -mtune=generic "* ]]
  [[ $HOST_CXXFLAGS == "-march=x86-64 -mtune=generic "* ]]
  [[ $TARGET_CFLAGS == *-mfloat-abi=hard* ]]
  [[ $BUILDER_NAME == "p3i-cec8-${KERNEL_VARIANT:-t5}" ]]
)
