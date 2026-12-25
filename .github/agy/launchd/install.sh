#!/bin/bash
# Install or update the Antigravity poller as a launchd agent for this user.
# Usage: .github/agy/launchd/install.sh [config path]
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")/.." && pwd)"          # .github/agy
CONFIG="${1:-$HOME/.config/agy-poller/config.toml}"
WORK_DIR="$HOME/agy-poller"
APP_DIR="$WORK_DIR/app"
LOG_DIR="$WORK_DIR/logs"
LABEL="com.stackbagg.agy-poller"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

PY="$(command -v python3)"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
  || { echo "Need Python 3.11+ (found $("$PY" --version)). Try: brew install python"; exit 1; }
AGY="$(command -v agy)" || { echo "agy not found on PATH"; exit 1; }
GH="$(command -v gh)" || { echo "gh not found on PATH"; exit 1; }

if [ ! -f "$CONFIG" ]; then
  mkdir -p "$(dirname "$CONFIG")"
  sed -e "s|^agy_bin = .*|agy_bin = \"$AGY\"|" -e "s|^gh_bin = .*|gh_bin = \"$GH\"|" \
    "$SRC_DIR/poller.example.toml" > "$CONFIG"
  echo "Wrote $CONFIG. Review it, then run this script again."
  exit 0
fi

# Run from a pinned copy, so switching branches in a checkout can't change it.
mkdir -p "$APP_DIR" "$LOG_DIR" "$(dirname "$PLIST")"
rm -rf "$APP_DIR/agy_poller"
cp -R "$SRC_DIR/agy_poller" "$APP_DIR/"

PATH_DIRS="$(dirname "$AGY"):$(dirname "$GH"):$(dirname "$PY"):/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
sed -e "s|@PYTHON@|$PY|" -e "s|@CONFIG@|$CONFIG|" -e "s|@APP_DIR@|$APP_DIR|" \
    -e "s|@PATH@|$PATH_DIRS|" -e "s|@LOG_DIR@|$LOG_DIR|" \
    "$SRC_DIR/launchd/$LABEL.plist.template" > "$PLIST"

(cd "$APP_DIR" && PATH="$PATH_DIRS" "$PY" -m agy_poller check --config "$CONFIG") \
  || { echo "Fix the items above, then run this script again."; exit 1; }

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Installed. Log: $LOG_DIR/poller.log"
