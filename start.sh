#!/usr/bin/env bash
# start.sh — cloud (Render / Railway) ke liye launcher
# 1) Health server background me (Render ko port chahiye)
# 2) Bot foreground me (band hua to container bhi band)
set -e

python3 health.py &
exec python3 bot.py
