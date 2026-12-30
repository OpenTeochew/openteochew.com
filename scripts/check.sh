#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 -m unittest discover -s scripts/tests -p 'test_*.py'
if [ "${1:-}" = full ]; then
  if [ ! -x backend/node_modules/.bin/vitest ]; then
    (cd backend && npm ci)
  fi
  (cd backend && npm test)
elif [ "$#" -ne 0 ]; then
  echo 'usage: scripts/check.sh [full]' >&2
  exit 2
fi
