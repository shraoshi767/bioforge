#!/bin/sh
# Run the whole test suite with the Firebase Auth and Firestore emulators.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/firebase"
[ -x node_modules/.bin/firebase ] || npm ci
exec node_modules/.bin/firebase emulators:exec --project demo-risk-advisor \
  --only auth,firestore "cd '$ROOT' && .venv/bin/python -m pytest $*"
