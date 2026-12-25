#!/bin/bash
# Stop and remove the poller's launchd agent. Leaves ~/agy-poller in place.
set -euo pipefail
LABEL="com.stackbagg.agy-poller"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
echo "Removed $LABEL."
