#!/usr/bin/env bash
# Run from the repository root. Keep the report small enough for a GitHub issue.
set -euo pipefail

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export GDELT_CACHE_DIR="$work/cache"
export GDELT_BIGQUERY_PROJECT='' GDELT_BIGQUERY_CREDENTIALS='' GDELT_FALLBACK_TO_BIGQUERY=false
export GDELT_MAX_RETRIES=2 GDELT_TIMEOUT=25

failed=0
for example in examples/*.py; do
  name=${example##*/}
  case "$name" in
    bigquery_example.py)
      echo "SKIP: $example (requires BigQuery credentials)"
      continue
      ;;
    async_concurrent_example.py|basic_client_usage.py|events_endpoint_example.py|gkg_example.py|parquet_export.py|query_mentions.py)
      # Limit inputs before the client's full-day download and prefetch logic.
      command=(pytest -s --no-showlocals "tests/integration/test_weekly_examples.py::test_weekly_example[$name]")
      ;;
    ngrams_example.py)
      echo "Using sample NGrams NDJSON (matched and sparse filters)"
      command=(pytest --no-showlocals tests/unit/test_example_sync.py::test_ngrams_script)
      ;;
    download_gdelt_files.py)
      command=(python "$example" specific)
      ;;
    context_api_example.py|geo_api_example.py|tv_api_example.py)
      command=(python "$example")
      ;;
    *)
      echo "FAILED: $example (choose a bounded invocation in scripts/verify_examples.sh)"
      failed=1
      continue
      ;;
  esac

  if timeout 120 uv run "${command[@]}" > "$work/log" 2>&1; then
    if grep -Fxq "SKIP: $example (requires BigQuery credentials)" "$work/log"; then
      echo "SKIP: $example (requires BigQuery credentials)"
    elif grep -q '^UNAVAILABLE:' "$work/log"; then
      echo "UPSTREAM UNAVAILABLE: $example"
      grep '^UNAVAILABLE:' "$work/log"
    else
      echo "SUCCESS: $example"
    fi
  else
    echo "FAILED: $example (exit code: $?)"
    tail -c 3000 "$work/log"
    echo
    failed=1
  fi
done

exit "$failed"
