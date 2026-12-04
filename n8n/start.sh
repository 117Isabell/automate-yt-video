#!/usr/bin/env bash
# Start n8n directly with Node (no Docker; see docs/adr/0003). Open http://localhost:5678
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
export REPO_DIR="$REPO"
# Your own settings (GEMINI_API_KEY, and optionally VIDEO_MAKER_PYTHON or FFMPEG_DIR) live in .env, never in git.
if [ -f "$REPO/.env" ]; then set -a; . "$REPO/.env"; set +a; fi
export VIDEO_MAKER_PYTHON="${VIDEO_MAKER_PYTHON:-$REPO/.venv/bin/python}"
if [ -n "${FFMPEG_DIR:-}" ]; then export PATH="$FFMPEG_DIR:$PATH"; fi
export QUEUE_DIR="${QUEUE_DIR:-$REPO/queue}"
export DONE_DIR="${DONE_DIR:-$REPO/done}"
mkdir -p "$QUEUE_DIR" "$DONE_DIR"
export GENERIC_TIMEZONE="Europe/Budapest"
export TZ="Europe/Budapest"
# The flows read QUEUE_DIR/DONE_DIR and may only touch files inside the repo.
export N8N_BLOCK_ENV_ACCESS_IN_NODE=false
export N8N_RESTRICT_FILE_ACCESS_TO="$REPO"
# n8n 2 hides the Execute Command node by default; the flows need it (mkdir, running the video maker).
export NODES_EXCLUDE="[]"
exec npx --yes n8n@2 start
