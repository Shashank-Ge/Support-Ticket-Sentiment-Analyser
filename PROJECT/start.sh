#!/usr/bin/env bash
# One command to launch the whole stack: FastAPI backend + Vite frontend.
#
# Usage (from a Git Bash / WSL / Linux / macOS shell, from the PROJECT folder):
#   ./start.sh
#
# Starts the backend on :8000 and the frontend on :3000, streams both logs
# to this terminal with a [backend]/[frontend] prefix, and stops both
# cleanly on Ctrl+C (or when either process dies on its own).
#
# Windows note: this is a bash script -- run it from Git Bash, not
# PowerShell or cmd.exe. It assumes the venv at PROJECT/.venv (created with
# `python -m venv .venv --system-site-packages`, see the README) and that
# `frontend/node_modules` already exists (`npm install` once beforehand).

set -u
cd "$(dirname "${BASH_SOURCE[0]}")"

PYTHON=".venv/Scripts/python.exe"   # Windows venv layout
if [ ! -f "$PYTHON" ]; then
  PYTHON=".venv/bin/python"         # Linux/macOS venv layout
fi

if [ ! -x "$(command -v "$PYTHON")" ] && [ ! -f "$PYTHON" ]; then
  echo "Backend venv not found at .venv -- create it first:"
  echo "  python -m venv .venv --system-site-packages"
  echo "  .venv/Scripts/python.exe -m pip install -r backend/requirements.txt"
  exit 1
fi

if [ ! -d "frontend/node_modules" ]; then
  echo "Frontend dependencies not installed -- run this once first:"
  echo "  cd frontend && npm install"
  exit 1
fi

PORT_IN_USE=$(netstat -ano 2>/dev/null | grep -i "LISTENING" | grep ":8000 ")
if [ -n "$PORT_IN_USE" ]; then
  echo "WARNING: port 8000 is already in use by another process:"
  echo "$PORT_IN_USE"
  echo "The backend will fail to bind until that is freed. Continuing anyway..."
fi

echo "Starting backend  (FastAPI/Uvicorn) on :8000 ..."
"$PYTHON" -m uvicorn backend.main:app --port 8000 2>&1 | sed -u 's/^/[backend]  /' &
BACKEND_PID=$!

echo "Starting frontend (Vite dev server) on :3000 ..."
( cd frontend && npm run dev ) 2>&1 | sed -u 's/^/[frontend] /' &
FRONTEND_PID=$!

cleanup() {
  echo ""
  echo "Stopping backend and frontend..."
  kill "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null
  wait 2>/dev/null
}
trap cleanup EXIT INT TERM

echo ""
echo "Both starting up -- give the backend ~10-15s to load BERT + TF-IDF."
echo "  Frontend: http://localhost:3000"
echo "  Backend:  http://localhost:8000/docs"
echo "Press Ctrl+C to stop both."
echo ""

wait
