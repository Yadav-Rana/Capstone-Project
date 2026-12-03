#!/bin/bash
# Sehat Sathi - launcher for macOS / Linux
# macOS: double-click this file in Finder (first time: right-click > Open).
# Linux: ./run_mac.command
# Starts the FastAPI backend (port 8000) and the Next.js frontend (port 3000),
# opens http://localhost:3000, and stops both when this window is closed / Ctrl+C.
cd "$(dirname "$0")" || exit 1
ROOT="$(pwd)"

fail() { echo "[!] $*"; read -r -p "Press Enter to close..."; exit 1; }

# ---- prerequisites ----------------------------------------------------------
# Finder-launched shells may miss the user's PATH additions.
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

command -v uv >/dev/null 2>&1 || fail "uv not found. Install it with:
    curl -LsSf https://astral.sh/uv/install.sh | sh      (or: brew install uv)
    uv also installs the right Python for you."
command -v npm >/dev/null 2>&1 || fail "Node.js not found. Install Node 20+ LTS from https://nodejs.org/ (or: brew install node)"
[ -f backend/.env ] || fail "backend/.env is missing - it holds the database URL and API keys.
    Copy it in from your private backup; it is never stored in git."
[ -f frontend/.env.local ] || fail "frontend/.env.local is missing. Create it from frontend/.env.example."

# ---- stale servers ----------------------------------------------------------
for port in 8000 3000; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    fail "Port $port is already in use - an old server may still be running.
    Find it with: lsof -nP -iTCP:$port -sTCP:LISTEN"
  fi
done

# ---- dependencies -----------------------------------------------------------
echo "[*] Installing / checking backend dependencies..."
(cd backend && uv sync) || fail "Backend dependency install failed."

if [ ! -d frontend/node_modules ]; then
  echo "[*] First run: installing frontend dependencies - this takes a few minutes..."
  (cd frontend && npm install) || fail "npm install failed. Check your internet connection."
fi

# ---- start ------------------------------------------------------------------
cleanup() {
  echo
  echo "[*] Stopping Sehat Sathi..."
  [ -n "$BACKEND_PID" ] && kill "$BACKEND_PID" 2>/dev/null
  [ -n "$FRONTEND_PID" ] && kill "$FRONTEND_PID" 2>/dev/null
  wait 2>/dev/null
}
trap cleanup EXIT INT TERM

echo "[*] Starting backend  at http://127.0.0.1:8000  (API docs: /docs)"
(cd "$ROOT/backend" && exec uv run python -m app) &
BACKEND_PID=$!

echo "[*] Starting frontend at http://localhost:3000"
(cd "$ROOT/frontend" && exec npm run dev) &
FRONTEND_PID=$!

echo "[*] Waiting for the app to come up..."
for _ in $(seq 1 60); do
  if curl -s -o /dev/null http://127.0.0.1:8000/health && curl -s -o /dev/null http://localhost:3000/; then
    echo "[+] Sehat Sathi is running at http://localhost:3000  (Ctrl+C or close this window to stop)"
    if command -v open >/dev/null 2>&1; then open http://localhost:3000
    elif command -v xdg-open >/dev/null 2>&1; then xdg-open http://localhost:3000 >/dev/null 2>&1
    fi
    wait
    exit 0
  fi
  kill -0 "$BACKEND_PID" 2>/dev/null || fail "Backend exited - see the errors above."
  kill -0 "$FRONTEND_PID" 2>/dev/null || fail "Frontend exited - see the errors above."
  sleep 2
done
fail "Still not up after 2 minutes - see the errors above."
