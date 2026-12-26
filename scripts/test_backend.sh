#!/usr/bin/env bash
# Runs the backend tests in independent groups at the same time. Each group loads the models
# once, so more groups would cost memory (about 700 MB each) without saving time.
set -uo pipefail
cd "$(dirname "$0")/../backend"

groups=(
  "tests/test_extraction.py tests/test_formats.py tests/test_pdf_layout.py tests/test_follow_ups.py tests/test_chunking.py tests/test_language.py tests/test_lexical.py tests/test_metrics.py tests/test_migrations.py tests/test_positions.py tests/test_generation.py tests/test_retrieval.py"
  "tests/test_api.py"
  "tests/test_api_documents.py tests/test_scope.py tests/test_conversations.py"
  "tests/test_runs.py tests/test_lab.py tests/test_mcp.py tests/test_backup.py"
)
logs=$(mktemp -d)
trap 'rm -rf "$logs"' EXIT
export OMP_NUM_THREADS=${OMP_NUM_THREADS:-3}

# A test file that no group lists would silently never run.
for file in tests/test_*.py; do
  [[ " ${groups[*]} " == *" $file "* ]] || { echo "$file is not part of any test group" >&2; exit 1; }
done

pids=()
for i in "${!groups[@]}"; do
  # shellcheck disable=SC2086
  .venv/bin/python -m pytest ${groups[$i]} "$@" >"$logs/$i" 2>&1 &
  pids+=($!)
done
status=0
for i in "${!groups[@]}"; do
  wait "${pids[$i]}" || status=1
  cat "$logs/$i"
done
exit $status
