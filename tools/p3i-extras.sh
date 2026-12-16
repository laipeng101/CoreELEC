#!/bin/bash
# Pin the three required add-ons to those shipped with T5. The public
# repository indexes track newer builds, including changes unrelated to CEC.
set -euo pipefail
tmp=$(mktemp -d)
release=Update_CoreELEC-Amlogic-ng.arm-21.3-Omega_p3i_T5_20261127221930.tar
curl --retry 3 -fsSL "https://github.com/pannal/CoreELEC/releases/download/T5/$release" -o "$tmp/$release"
echo "49de0982915c0f3ae8278226e5c666c15a909a5111ff141cea47cae8c9cbc833  $tmp/$release" | sha256sum -c -
tar -xf "$tmp/$release" -C "$tmp" --wildcards --strip-components=2 '*/target/SYSTEM'
addons=(repository.dontpanic repository.p3i service.p3i.sb)
unsquashfs -no-progress -d "$tmp/root" "$tmp/SYSTEM" "${addons[@]/#/usr/share/kodi/addons/}"
mkdir -p "$P3I_ADDONS_DIR"
for id in "${addons[@]}"; do
  dir="$tmp/root/usr/share/kodi/addons/$id"
  python3 - "$dir/addon.xml" "$id" <<'PY'
import sys
import xml.etree.ElementTree as ET
addon = ET.parse(sys.argv[1]).getroot()
if addon.get('id') != sys.argv[2]:
    raise SystemExit('Unexpected T5 add-on manifest')
print(addon.get('id'), addon.get('version'))
PY
  cp -a "$dir" "$P3I_ADDONS_DIR/"
done
for id in libdvdcss libdvdnav libdvdread; do
  meta="sources/kodi/xbmc-local/tools/depends/target/$id/${id^^}-VERSION"
  version=$(sed -n 's/^VERSION=//p' "$meta")
  digest=$(sed -n 's/^SHA512=//p' "$meta")
  mkdir -p "sources/$id"
  dest="sources/$id/$id-$version.tar.gz"
  curl --retry 3 -fsSL "https://github.com/xbmc/$id/archive/$version.tar.gz" -o "$dest"
  echo "$digest  $dest" | sha512sum -c -
done
