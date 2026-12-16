#!/bin/bash
set -euo pipefail
for script in tools/p3i-*.sh; do bash -n "$script"; done
shellcheck --severity=error tools/p3i-*.sh
file=actionlint_1.7.12_linux_amd64.tar.gz
curl --retry 3 -fsSL "https://github.com/rhysd/actionlint/releases/download/v1.7.12/$file" -o "$RUNNER_TEMP/$file"
echo "8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8  $RUNNER_TEMP/$file" | sha256sum -c -
tar -xzf "$RUNNER_TEMP/$file" -C "$RUNNER_TEMP" actionlint
"$RUNNER_TEMP/actionlint" .github/workflows/p3i-cec.yml
