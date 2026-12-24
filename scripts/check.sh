#!/usr/bin/env bash
# check.sh: every offline check that GitHub runs on a pull request, at once, in about 40 seconds.
#
#   bash scripts/check.sh
#
# Run it from anywhere in the repo, with the virtual environment active. It needs no key, no database and no
# network. The checks run side by side, and a failed one prints its whole output. Exit status: 0 when all passed.
# tests/test_check_script.py fails when .github/workflows/ci.yml runs a check that is missing here.
set -u
cd "$(dirname "$0")/.." || exit 1
logs=$(mktemp -d)
trap 'rm -rf "$logs"' EXIT

checks=(
  "ruff check src tests"
  "pytest -q"
  "bash tests/hooks/test_block_secrets.sh"
  "bash tests/hooks/test_offline_checks.sh"
)
if ! command -v dbt >/dev/null && [ ! -x "$HOME/.local/bin/dbt" ]; then
  unset 'checks[3]'                         # its test needs the real dbt, which the cloud machine doesn't have
  echo "skip  the Stop hook's test: dbt is not installed here. GitHub runs it on the pull request"
fi

pids=()
for i in "${!checks[@]}"; do
  ${checks[$i]} >"$logs/$i" 2>&1 &
  pids[i]=$!
done

failed=0
for i in "${!checks[@]}"; do
  if wait "${pids[$i]}"; then
    echo "pass  ${checks[$i]}: $(tail -n 1 "$logs/$i")"
  else
    failed=1
    echo "FAIL  ${checks[$i]}"
    cat "$logs/$i"
  fi
done
exit $failed
