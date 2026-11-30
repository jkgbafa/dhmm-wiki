#!/bin/zsh
set -eu

ROOT="/Users/joshuagbafa/conductor/workspaces/dhmm-wiki/macau"
LOG_DIR="$ROOT/.context/logs"

/bin/mkdir -p "$LOG_DIR"
/usr/bin/python3 "$ROOT/pipeline/sync_youtube_watchers.py" --max-new 1 --rebuild-corpus
