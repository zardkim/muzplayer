#!/bin/bash
# Raycast Script Command (Raycast → Settings → Extensions → Script Commands → Add Directories)
# @raycast.schemaVersion 1
# @raycast.title muz 지금 곡
# @raycast.mode compact
# @raycast.packageName muzplayer
# @raycast.icon 🎧

exec "$HOME/.local/bin/muz" now 2>&1
