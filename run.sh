#!/usr/bin/env bash
# run.sh — bot ko terminal me chalane ke liye
set -e
cd "$(dirname "$0")"

if [ ! -f ".env" ]; then
  echo "❌ .env file nahi mili."
  echo "   Pehle:  cp .env.example .env   karke usme BOT_TOKEN aur OWNER_ID daalein."
  exit 1
fi

# Aisa python dhoondho jisme python-telegram-bot installed ho
PY=""
for candidate in python3.14 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c "import telegram" >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done

if [ -z "$PY" ]; then
  echo "📦 Dependencies install kar raha hoon…"
  if command -v python3.14 >/dev/null 2>&1; then
    PY=python3.14
  else
    PY=python3
  fi
  "$PY" -m pip install -r requirements.txt
fi

echo "🤖 Bot start ho raha hai… (band karne ke liye Ctrl+C)"
exec "$PY" bot.py
