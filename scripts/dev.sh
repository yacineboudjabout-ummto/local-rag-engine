#!/usr/bin/env bash
# Starts the backend and the frontend and stops both when either ends or Ctrl+C is pressed.
set -uo pipefail
cd "$(dirname "$0")/.."

[[ -x backend/.venv/bin/python && -d frontend/node_modules ]] || { echo "Run first: make install" >&2; exit 1; }
for port in "${RAG_PORT:-8000}" 3000; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
    echo "Port $port is already in use. Stop the program that uses it and try again." >&2
    exit 1
  fi
done

set -m # each job gets its own process group, so child processes are stopped as well
(cd backend && exec .venv/bin/python -m app.main) &
backend=$!
(cd frontend && exec npm run --silent dev) &
frontend=$!

stop() {
  trap - EXIT INT TERM
  kill -TERM -- "-$backend" "-$frontend" 2>/dev/null
  wait "$backend" "$frontend" 2>/dev/null
}
trap stop EXIT
trap 'exit 130' INT TERM

echo "Interface  http://localhost:3000"
echo "API docs   http://127.0.0.1:${RAG_PORT:-8000}/docs"
wait -n "$backend" "$frontend"
