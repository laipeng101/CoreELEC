#!/bin/bash
# Some hosted runners cannot reach the upstream Oregon servers. Seed the
# archive cache only for affected packages with a digest pinned in T5.
set -eo pipefail
. config/options "$1"
[[ $PKG_URL == https://* && $PKG_SHA256 =~ ^[[:xdigit:]]{64}$ && $PKG_SOURCE_NAME == "${PKG_URL##*/}" ]] || exit 0
file=$PKG_SOURCE_NAME
dir=$SOURCES/$PKG_NAME
mkdir -p "$dir"
urls=()
case "$PKG_URL" in
  *zlib.net/fossils/*) urls+=("https://github.com/madler/zlib/releases/download/v$PKG_VERSION/$file") ;;
  *xkeyboard-config*) urls+=("https://mirror.metanet.ch/BLFS/conglomeration/Xorg/$file") ;;
  */individual/*)
    part=${PKG_URL#*/individual/}
    urls+=("https://www.mirrorservice.org/sites/ftp.x.org/pub/individual/$part"
           "https://ftp.gwdg.de/pub/x11/x.org/individual/$part") ;;
  *tuxera.com/*) urls+=("https://download.tuxera.com/opensource/$file" "https://tuxera.com/opensource/$file") ;;
esac
urls+=("https://sources.buildroot.net/$PKG_NAME/$file"
       "https://distfiles.macports.org/$PKG_NAME/$file"
       "https://distfiles.alpinelinux.org/distfiles/edge/$file"
       "https://tarballs.nixos.org/sha256/$PKG_SHA256")
tmp=$(mktemp "$RUNNER_TEMP/$PKG_NAME.XXXXXX")
trap 'rm -f "$tmp"' EXIT
for url in "${urls[@]}"; do
  echo "Trying $url"
  if curl --proto '=https' --connect-timeout 6 --max-time 40 -fsSL "$url" -o "$tmp" &&
     echo "$PKG_SHA256  $tmp" | sha256sum -c -; then
    mv "$tmp" "$dir/$file"
    printf '%s\n' "$url" > "$dir/$file.url"
    printf '%s\n' "$PKG_SHA256" > "$dir/$file.sha256"
    echo "Verified $PKG_NAME from $url"
    exit 0
  fi
done
# Fall through to scripts/get and its normal upstream/mirror list.
exit 0
