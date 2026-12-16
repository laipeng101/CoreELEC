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
sed -i 's/^HOST_CFLAGS="-march=native /HOST_CFLAGS="-march=x86-64 -mtune=generic /' config/optimize
grep -F 'HOST_CFLAGS="-march=x86-64 -mtune=generic ' config/optimize
sudo apt-get -o Acquire::Retries=3 update -qq --error-on=any
sudo apt-get -o Acquire::Retries=3 install --no-upgrade -y --no-install-recommends bc gawk gperf patchutils lzop rdfind zstd libncurses-dev libjson-perl libparse-yapp-perl libxml-parser-perl xfonts-utils xsltproc default-jre-headless build-essential rpcsvc-proto unzip zip rsync squashfs-tools
df -h .
free -h
nproc
mkdir -p .coreelec
# T5 sources this after the distro defaults, which reset BUILDER_NAME.
printf 'BUILDER_NAME="%s"\nCCACHE_CACHE_SIZE=750M\n' "${BUILDER_NAME:-p3i}" > .coreelec/options
./scripts/checkdeps
