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
# n8n 2 needs Node 22 or newer. With an older Node, npx downloads for minutes and then fails, so check first.
if [ -s "$HOME/.nvm/nvm.sh" ]; then . "$HOME/.nvm/nvm.sh"; nvm use --silent 24 >/dev/null 2>&1 || true; fi
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)"
if [ "$NODE_MAJOR" -lt 22 ]; then
  echo "n8n needs Node 24, but this terminal has Node $(node -v 2>/dev/null || echo 'none')." >&2
  echo "Fix: nvm install 24 && nvm alias default 24   (then run this script again)" >&2
  exit 1
fi
# Prefer an installed n8n (npm install -g n8n@2): it starts in seconds. npx re-checks and may re-download every time.
if command -v n8n >/dev/null 2>&1; then
  echo "Starting n8n $(n8n --version 2>/dev/null) with Node $(node -v)..."
  exec n8n start
fi
echo "Starting n8n with Node $(node -v) via npx. The first start downloads n8n and can take several minutes."
echo "Tip: run 'npm install -g n8n@2' once so later starts are quick."
exec npx --yes n8n@2 start
