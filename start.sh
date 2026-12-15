#!/bin/sh
# Starts the app on this laptop: http://127.0.0.1:8020
cd "$(dirname "$0")" || exit 1
PY="${CAREER_PYTHON:-$HOME/.venvs/career/bin/python}"
[ -d web/dist ] || (cd web && npm install && npm run build) || exit 1
exec "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8020
