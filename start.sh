#!/usr/bin/env bash
# One-command dev startup for macOS/Linux: installs deps on first run, then runs API (:8000) + web (:5173).
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
[ -d backend/.venv ] || "$PY" -m venv backend/.venv
backend/.venv/bin/python -m pip install -q --disable-pip-version-check -r backend/requirements.txt
[ -d frontend/node_modules ] || (cd frontend && npm install)
(cd backend && .venv/bin/python -m uvicorn app.main:app --port 8000) &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT INT TERM
echo "PulsePath -> http://localhost:5173  (API: http://localhost:8000/docs)"
cd frontend && npm run dev -- --port 5173
