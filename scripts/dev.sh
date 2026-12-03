#!/usr/bin/env bash
# Run everything on this computer: API (:8000), worker, and the frontend (:5173).
# Open http://localhost:5173. Ctrl+C stops all three.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f .env ]; then set -a; . ./.env; set +a; fi
export DEBUG="${DEBUG:-1}"
(cd backend && uv sync -q && .venv/bin/python manage.py migrate -v0)
[ -d frontend/node_modules ] || (cd frontend && npm install)
trap 'kill 0' EXIT INT TERM
(cd backend && exec .venv/bin/python manage.py runserver 127.0.0.1:8000) &
(cd backend && exec .venv/bin/python manage.py worker) &
(cd frontend && exec npm run dev -- --host 127.0.0.1 --port 5173 --strictPort) &
wait
