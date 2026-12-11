#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
VENV_PY="$BACKEND_DIR/.venv/bin/python"
SMOKE_TEST=false

if [[ "${1:-}" == "--smoke-test" ]]; then
  SMOKE_TEST=true
fi

echo "============================================================"
echo "  NYAYA VISION - Local Linux Deployment Launcher            "
echo "============================================================"

command -v python3 >/dev/null 2>&1 || { echo "[ERROR] python3 (3.11+) is required."; exit 1; }
command -v npm >/dev/null 2>&1 || { echo "[ERROR] Node.js 20+ / npm is required."; exit 1; }

# 1. Create virtualenv if missing (fresh clone)
if [[ ! -x "$VENV_PY" ]]; then
  echo "[1/5] Creating Python virtual environment and installing requirements..."
  python3 -m venv "$BACKEND_DIR/.venv"
  "$VENV_PY" -m pip install --upgrade pip
  "$VENV_PY" -m pip install -r "$BACKEND_DIR/requirements.txt"
else
  echo "[1/5] Python virtual environment found at backend/.venv"
fi

# 2. Provision backend/.env from .env.example if missing
if [[ ! -f "$BACKEND_DIR/.env" && -f "$BACKEND_DIR/.env.example" ]]; then
  cp "$BACKEND_DIR/.env.example" "$BACKEND_DIR/.env"
  echo "[2/5] Created backend/.env from backend/.env.example"
else
  echo "[2/5] Using existing backend/.env configuration"
fi

# 3. Install frontend npm dependencies if missing
if [[ ! -d "$FRONTEND_DIR/node_modules" ]]; then
  echo "[3/5] Installing frontend npm dependencies..."
  (cd "$FRONTEND_DIR" && npm install)
else
  echo "[3/5] Frontend node_modules found"
fi

# 4. Verify MongoDB Community Edition on 127.0.0.1:27017
echo "[4/5] Checking local MongoDB (127.0.0.1:27017)..."
if ! "$VENV_PY" -c "import socket; s=socket.create_connection(('127.0.0.1', 27017), 2); s.close()" 2>/dev/null; then
  if command -v systemctl >/dev/null 2>&1; then
    echo "      Attempting: sudo systemctl start mongod"
    sudo systemctl start mongod || true
    sleep 2
  fi
fi

if ! "$VENV_PY" -c "import socket; s=socket.create_connection(('127.0.0.1', 27017), 2); s.close()" 2>/dev/null; then
  echo "[ERROR] MongoDB is not reachable at 127.0.0.1:27017. See SETUP.md for installation instructions."
  exit 1
fi

# 5. Initialize DB, indexes, storage, and seed rules
echo "[5/5] Initializing MongoDB indexes, local storage, and Legal Metrology rules..."
"$VENV_PY" "$BACKEND_DIR/scripts/init_db.py"
"$VENV_PY" "$BACKEND_DIR/scripts/seed_rules.py"

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  echo ""
  echo "Shutting down NYAYA VISION servers..."
  [[ -n "$FRONTEND_PID" ]] && kill "$FRONTEND_PID" 2>/dev/null || true
  [[ -n "$BACKEND_PID" ]] && kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

(cd "$BACKEND_DIR" && "$VENV_PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000) &
BACKEND_PID=$!

(cd "$FRONTEND_DIR" && npm run dev -- --host 127.0.0.1 --port 5173) &
FRONTEND_PID=$!

READY=false
for _ in $(seq 1 60); do
  sleep 1
  if "$VENV_PY" -c "import urllib.request; assert urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2).status == 200; assert urllib.request.urlopen('http://127.0.0.1:5173', timeout=2).status == 200" 2>/dev/null; then
    READY=true
    break
  fi
done

if [[ "$READY" != "true" ]]; then
  echo "[ERROR] Timed out waiting for backend (:8000) or frontend (:5173)."
  exit 1
fi

echo ""
echo "============================================================"
echo "  NYAYA VISION IS LIVE"
echo "  Frontend UI : http://localhost:5173"
echo "  Backend API : http://127.0.0.1:8000/docs"
echo "  Health URL  : http://127.0.0.1:8000/api/v1/health"
echo "============================================================"

if [[ "$SMOKE_TEST" == "true" ]]; then
  echo "[SMOKE TEST] Verified backend health & frontend serving."
  exit 0
fi

wait "$BACKEND_PID" "$FRONTEND_PID"
