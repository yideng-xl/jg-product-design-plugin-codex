#!/usr/bin/env bash
# All repository regression suites; optional read-only baseline smoke follows.
set -euo pipefail
cd "$(dirname "$0")/.."
bid_python="${BID_CHECK_PYTHON:-python3}"
"$bid_python" -m unittest discover -s tests -v
node --test tests/*.test.cjs skills/prd2prototype/assets/editor/*.test.js
git diff --check
if [ "$#" -gt 0 ]; then
  "$bid_python" skills/write-technical-bid/scripts/bid_gate.py baseline "$@"
fi
