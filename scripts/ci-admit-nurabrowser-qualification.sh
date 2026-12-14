#!/bin/bash
# Admit only a pinned, independently authorized qualification receipt run.
# With no explicit receipt selection, this step never accesses the network.
set -euo pipefail
: "${GITHUB_OUTPUT:?missing output channel}"
run=${QUALIFICATION_RUN_ID:-}
pin=${QUALIFICATION_RECEIPT_SHA256:-}
workflow=${QUALIFICATION_WORKFLOW:-}
if [[ -z "$run" && -z "$pin" ]]; then
  echo 'BROWSER_RUNTIME=UNQUALIFIED: no same-source sandbox qualification receipt selected'
  printf 'ready=0\n' >> "$GITHUB_OUTPUT"
  exit 0
fi
if [[ ! "$run" =~ ^[1-9][0-9]{0,18}$ || ! "$pin" =~ ^[0-9a-f]{64}$ ]]; then
  echo 'BROWSER_RUNTIME=UNQUALIFIED: exact qualification run ID and trusted receipt SHA256 required together' >&2
  exit 1
fi
if [[ -z "$workflow" ]]; then
  echo 'BROWSER_RUNTIME=UNQUALIFIED: no independent qualification workflow authorized' >&2
  exit 1
fi
: "${GITHUB_SHA:?}" "${GITHUB_REPOSITORY:?}" "${GITHUB_API_URL:?}" "${GH_TOKEN:?}"
run_json=$(mktemp)
trap 'rm -f "$run_json"' EXIT
curl --fail --silent --show-error --max-time 60 \
  -H 'Accept: application/vnd.github+json' \
  -H "Authorization: Bearer $GH_TOKEN" \
  -H 'X-GitHub-Api-Version: 2022-11-28' \
  "$GITHUB_API_URL/repos/$GITHUB_REPOSITORY/actions/runs/$run" > "$run_json"
python3 scripts/admit_nurabrowser_qualification.py --run-json "$run_json" \
  --run-id "$run" --repository "$GITHUB_REPOSITORY" \
  --workflow "$workflow" --source-sha "$GITHUB_SHA"
printf 'ready=1\n' >> "$GITHUB_OUTPUT"
