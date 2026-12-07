#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export CHAT_WEB_URL="${CHAT_WEB_URL:-http://127.0.0.1:8000}"
exec uv run --project dev/chat_ui chainlit run dev/chat_web.py --host 127.0.0.1 --port 8080 --headless
