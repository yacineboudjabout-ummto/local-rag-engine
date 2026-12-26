#!/usr/bin/env bash
# Starts the backend and the interface and stops both when either ends or Ctrl+C is pressed.
#   scripts/run.sh start   the built interface, for daily use
#   scripts/run.sh dev     the development server, which follows changes in the code
set -uo pipefail
cd "$(dirname "$0")/.."
mode=${1:-start}

[[ -x backend/.venv/bin/python && -d frontend/node_modules ]] || { echo "Run first: make install" >&2; exit 1; }
port=${RAG_PORT:-$(cd backend && .venv/bin/python -c 'from app.core.config import AppConfig; print(AppConfig().port)')}
for used in "$port" 3000; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$used") 2>/dev/null; then
    echo "Port $used is already in use. Stop the program that uses it and try again." >&2
    exit 1
  fi
done

if [[ $mode == start ]]; then
  # The address of the API is part of the build, so another address needs another build.
  stamp=frontend/.next/built-for
  built_for=${NEXT_PUBLIC_API_URL:-$(grep -s '^NEXT_PUBLIC_API_URL=' .env)}
  if [[ ! -f $stamp || $(<"$stamp") != "$built_for" ]] ||
    [[ -n $(find frontend/{app,components,hooks,lib,types,public} frontend/{next.config.ts,package-lock.json} \
      -newer "$stamp" -type f -not -path '*/pdfjs/*' -print -quit) ]]; then
    echo "Building the interface. This is needed once after every update."
    (cd frontend && npm run --silent build) || exit 1
    printf '%s' "$built_for" >"$stamp"
  fi
fi

set -m # each job gets its own process group, so child processes are stopped as well
(cd backend && exec .venv/bin/python -m app.main) &
backend=$!
(cd frontend && exec npm run --silent "$mode") &
frontend=$!

stop() {
  trap - EXIT INT TERM
  kill -TERM -- "-$backend" "-$frontend" 2>/dev/null
  wait "$backend" "$frontend" 2>/dev/null
}
trap stop EXIT
trap 'exit 130' INT TERM

echo "Interface  http://localhost:3000"
echo "API docs   http://127.0.0.1:$port/docs"
wait -n "$backend" "$frontend"
