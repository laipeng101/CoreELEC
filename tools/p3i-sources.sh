#!/bin/bash
# Revisions listed by pannal/CoreELEC's T5 release and component tags.
xbmc=7d692339ada6dcc16641bb75bed1b2e84b94fd17
t5_kernel=7f42d6c3739b0d14a4cdaa61326b8accd9b8a116
# The only change from T5 is the upstream HDMI VSDB fix.
vsdb_kernel=6e26178e55e887296d14a9150cfb8a29caa47872
case ${KERNEL_VARIANT:-t5} in
  t5) linux=$t5_kernel ;;
  vsdb) linux=$vsdb_kernel ;;
  *) echo "Unknown T5 kernel variant" >&2; exit 1 ;;
esac
media=1d2a122b123f0fea27ece6c4306742715cff0139
settings=5594d618541f0f011c478796347deb76e5a10d80
skin=94ccb38311d52a6244c71a2748379cee59e5d736

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
  set -euo pipefail
  checkout() {
    git init -q "$3"
    git -C "$3" fetch -q --depth 1 "https://github.com/pannal/$1.git" "$2"
    git -C "$3" checkout -q --detach FETCH_HEAD
    test "$(git -C "$3" rev-parse HEAD)" = "$2"
  }
  checkout linux-amlogic "$linux" "$HOME/linux-amlogic-local"
  [[ ${1:-all} == kernel ]] && exit 0
  checkout xbmc "$xbmc" sources/kodi/xbmc-local
  checkout media_modules-aml "$media" sources/media_modules-aml/media_modules-aml-local
  checkout service.coreelec.settings "$settings" sources/service.coreelec.settings/service.coreelec.settings-local
  checkout skin.p3i.estuary "$skin" sources/skin.p3i.estuary/skin.p3i.estuary-local
fi
