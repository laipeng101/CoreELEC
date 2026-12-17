#!/bin/bash
# Build each diagnostics bundle from the packages marked FAIL by pkgbuilder.
set -eu
dest=$RUNNER_TEMP/diagnostics
mkdir -p "$dest"
df -h . > "$dest/disk.txt"
free -h > "$dest/memory.txt"
for dir in build.CoreELEC-*/.threads; do
  [[ -f "$dir/joblog" ]] || continue
  cp "$dir"/{joblog,plan,plan.json} "$dest/"
  while read -r name logfile; do
    pkg=${name%%:*}
    # Artifact paths cannot contain the package:target separator.
    name=${name//:/-}
    [[ -f $logfile ]] && cp "$logfile" "$dest/$name.log"
    for config in build.CoreELEC-*/build/"$pkg"-*/.*/config.log; do
      [[ -f $config ]] && cp "$config" "$dest/$name-$(basename "$(dirname "$config")").log"
    done
  done < <(awk '$1=="FAIL" {print $5,$12}' "$dir/joblog")
done
if [[ -d $RUNNER_TEMP/downloads ]]; then
  grep -lE 'Cannot get|FAILURE|Incorrect checksum' "$RUNNER_TEMP"/downloads/*.log | xargs -r cp -t "$dest" || true
fi
