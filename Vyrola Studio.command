#!/usr/bin/env bash
# Vyrola Music Video Studio — macOS double-click launcher (Apple Silicon & Intel).
# 1) dependency detection + automatic diagnostics
# 2) starts the studio through the existing Mondo launcher
# 3) opens the studio in your browser
# Close the Terminal window or press Ctrl+C to stop the studio.
set -euo pipefail
cd "$(dirname "$0")"

VYROLA_PY=""
if [ -x ".venv/bin/python" ]; then
  VYROLA_PY=".venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  VYROLA_PY="python3"
fi

if [ -z "$VYROLA_PY" ]; then
  echo "Python 3.11+ is required. Install it from python.org or Homebrew, or run: bash install.sh" >&2
  read -r -p "Press Enter to close." _ || true
  exit 1
fi

echo "=== VYROLA — automatic diagnostics ==="
PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}" "$VYROLA_PY" -m mmv.vyrola.diagnostics || true
echo
echo "=== Starting Vyrola Music Video Studio ==="

# Open the studio in the default browser once the server answers.
( for _ in $(seq 1 60); do
    if curl -s -m 2 "http://127.0.0.1:8091/api/version" >/dev/null 2>&1; then
      open "http://127.0.0.1:8091"
      break
    fi
    sleep 1
  done ) &

exec bash start.command "$@"
