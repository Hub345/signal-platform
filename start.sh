#!/usr/bin/env bash
# start.sh  —  Launch all platform components
# Usage: bash start.sh

set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo ""
echo "=========================================="
echo "   Signal Platform — Startup"
echo "=========================================="

# Copy model from original bot if present
if [ ! -f "model/xgb_model.joblib" ]; then
  echo "[setup] model not found — training now..."
  mkdir -p model data
  python train_model.py
fi

echo ""
echo "[1/3] Starting API server on http://localhost:8000"
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload &
API_PID=$!

sleep 2

echo "[2/3] Open frontend/index.html in your browser"
echo "      (or: python -m http.server 3000 --directory frontend)"
python -m http.server 3000 --directory frontend &
FRONT_PID=$!

echo "[3/3] Telegram bot (optional)"
echo "      Set TELEGRAM_BOT_TOKEN then: python telegram_bot/bot.py"

echo ""
echo "=========================================="
echo "  Dashboard: http://localhost:3000"
echo "  API docs:  http://localhost:8000/docs"
echo "=========================================="
echo "  Press Ctrl+C to stop all services"
echo "=========================================="

trap "kill $API_PID $FRONT_PID 2>/dev/null; echo 'Stopped.'" INT TERM
wait
