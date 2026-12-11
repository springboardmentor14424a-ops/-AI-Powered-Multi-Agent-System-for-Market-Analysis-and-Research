#!/usr/bin/env bash
set -e

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
VENV_DIR="$BACKEND_DIR/venv"

echo "======================================================================"
echo "   MULTI-AGENT STOCK RESEARCH PLATFORM - macOS LAUNCHER"
echo "======================================================================"

# 1. Setup Backend Virtual Environment & Dependencies if needed
if [ ! -d "$VENV_DIR" ]; then
  echo "[1/4] Creating Python virtual environment in backend/venv..."
  python3 -m venv "$VENV_DIR"
fi

if ! "$VENV_DIR/bin/python" -c "import fastapi, uvicorn, sqlalchemy, pydantic_settings, bcrypt, jwt, httpx" 2>/dev/null; then
  echo "[2/4] Installing backend Python dependencies..."
  "$VENV_DIR/bin/pip" install --upgrade pip
  "$VENV_DIR/bin/pip" install -r "$BACKEND_DIR/requirements.txt"
else
  echo "[2/4] Backend Python dependencies already installed."
fi

# 2. Setup Frontend Dependencies if needed
if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
  echo "[3/4] Installing frontend npm dependencies..."
  (cd "$FRONTEND_DIR" && npm install)
else
  echo "[3/4] Frontend npm dependencies already installed."
fi

# 3. Start Backend and Frontend
echo "[4/4] Starting FastAPI Backend (http://127.0.0.1:8000) & React Frontend (http://localhost:5173)..."

cleanup() {
  echo ""
  echo "Shutting down servers..."
  if [ -n "${BACKEND_PID:-}" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
  if [ -n "${FRONTEND_PID:-}" ] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

(
  cd "$BACKEND_DIR"
  export PYTHONPATH="$BACKEND_DIR"
  export DISABLE_SQLALCHEMY_CEXT=1
  exec "$VENV_DIR/bin/python" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
) &
BACKEND_PID=$!

sleep 2

(
  cd "$FRONTEND_DIR"
  exec npm run dev -- --host 127.0.0.1
) &
FRONTEND_PID=$!

echo "======================================================================"
echo "Platform is running!"
echo " - Frontend:     http://localhost:5173"
echo " - Backend API:  http://127.0.0.1:8000"
echo " - Swagger Docs: http://127.0.0.1:8000/docs"
echo "Press Ctrl+C to stop both servers."
echo "======================================================================"

wait "$BACKEND_PID" "$FRONTEND_PID"
