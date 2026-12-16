#!/bin/bash
set -eo pipefail
if [[ ${1:-} == logs ]]; then
  df -h .
  du -sh build.*/{toolchain,.ccache*,*} 2>/dev/null | sort -h | tail -15 || true
  find build.*/.threads/logs -type f -printf '%T@ %p\n' | sort -nr | head -5 | cut -d' ' -f2- | xargs -r tail -n 70 || true
  exit 0
fi

# Only reclaim unused SDKs on disposable GitHub-hosted Linux VMs.
[[ $RUNNER_ENVIRONMENT == github-hosted && $RUNNER_OS == Linux ]]
sudo rm -rf /usr/local/lib/android /usr/share/dotnet /opt/ghc /usr/local/.ghcup /opt/hostedtoolcache/CodeQL
sudo apt-get -o Acquire::Retries=3 update -qq
sudo apt-get install -y --no-install-recommends bc gawk gperf patchutils lzop rdfind zstd libncurses-dev libjson-perl libparse-yapp-perl libxml-parser-perl xfonts-utils xsltproc default-jre-headless build-essential rpcsvc-proto unzip zip rsync squashfs-tools
df -h .
nproc
./scripts/checkdeps
