#!/bin/zsh
set -eu

ROOT="/Users/joshuagbafa/conductor/workspaces/dhmm-wiki/macau"
START_MARKER="# BEGIN dhmm-wiki YouTube watcher"
END_MARKER="# END dhmm-wiki YouTube watcher"
CRON_LINE="17 */6 * * * /bin/zsh '$ROOT/pipeline/run_youtube_watcher.sh' >> '$ROOT/.context/logs/youtube-watcher.log' 2>&1"
TMP_FILE="$(/usr/bin/mktemp /tmp/dhmm-watcher-cron.XXXXXX)"
CURRENT_FILE="$(/usr/bin/mktemp /tmp/dhmm-current-cron.XXXXXX)"
trap '/bin/rm -f "$TMP_FILE" "$CURRENT_FILE"' EXIT

/usr/bin/crontab -l > "$CURRENT_FILE" 2>/dev/null || true
/usr/bin/awk -v start="$START_MARKER" -v end="$END_MARKER" '
  $0 == start { skipping = 1; next }
  $0 == end { skipping = 0; next }
  !skipping { print }
' "$CURRENT_FILE" > "$TMP_FILE"

/usr/bin/printf '%s\n%s\n%s\n' "$START_MARKER" "$CRON_LINE" "$END_MARKER" >> "$TMP_FILE"
/usr/bin/crontab "$TMP_FILE"
/usr/bin/printf 'Installed DHMM YouTube watcher (every 6 hours at minute 17).\n'
