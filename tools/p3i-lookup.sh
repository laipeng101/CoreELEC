#!/bin/bash
# Reuse only a verified checkpoint from this repository's own workflow.
set -euo pipefail
[[ $GITHUB_REF == refs/heads/p3i-t5-libcec8 && $COLD != true ]] || exit 0
case "$STAGE" in inputs|host|sdk|llvm|rust|runtime|kit|cec|platform|drivers|kodi) ;; *) exit 0 ;; esac
url="repos/$GITHUB_REPOSITORY/actions"
for candidate in "$CHECKPOINT" "${EXACT_CHECKPOINT:-}"; do
  [[ -n $candidate ]] || continue
  matches=$(gh api "$url/artifacts?name=$candidate&per_page=10" --jq '
    .artifacts[] | select(.expired == false and
      .workflow_run.head_branch == "p3i-t5-libcec8" and
      .workflow_run.repository_id == .workflow_run.head_repository_id)
    | [.id, .workflow_run.id, .expires_at] | @tsv') || exit 0
  while read -r artifact run expires; do
    [[ -n "$artifact" ]] || continue
    # Do not pass on an artifact about to expire while a downstream job waits.
    (( $(date -d "$expires" +%s) > $(date +%s) + 86400 )) || continue
    origin=$(gh api "$url/runs/$run" --jq '[.event,.path] | join(" ")') || continue
    case "$origin" in
      'push .github/workflows/p3i-cec.yml'|'workflow_dispatch .github/workflows/p3i-cec.yml')
        echo "Reusing $candidate (run $run, artifact $artifact)"
        if [[ $candidate != "$CHECKPOINT" ]] || (( $(date -d "$expires" +%s) < $(date +%s) + 7*86400 )); then
          echo "renew=true" >> "$GITHUB_OUTPUT"
        fi
        echo "id=$artifact" >> "$GITHUB_OUTPUT"
        echo "run=$run" >> "$GITHUB_OUTPUT"
        exit 0 ;;
    esac
  done <<< "$matches"
done
