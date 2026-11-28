#!/bin/sh
# Start the API and web app for local use (plus the Firebase emulators when sign-in is on).
# Stop everything with Ctrl-C.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
[ -f .env ] || cp .env.example .env
set -a
. ./.env
set +a
[ "$APP_ENV" = "local" ] || { echo "run_local.sh needs APP_ENV=local in .env"; exit 1; }

trap 'kill 0' INT TERM EXIT
if [ "$GEMMA_BACKEND" = "ollama" ] && command -v ollama >/dev/null; then
  curl -s "$OLLAMA_URL/api/tags" >/dev/null 2>&1 || ollama serve >/dev/null 2>&1 &
fi
if [ "$AUTH_ENABLED" = "false" ]; then
  # No sign-in: history is kept in memory and no Firebase emulators are needed.
  export DB_BACKEND=memory
else
  (cd firebase && node_modules/.bin/firebase emulators:start --project demo-risk-advisor \
    --only auth,firestore) &
fi
.venv/bin/python -m uvicorn src.api.main:app_factory --factory --host 127.0.0.1 --port 8000 \
  --no-access-log &
(cd web && npm run dev) &
wait
