#!/bin/bash
# Raycast Script Command (Raycast → Settings → Extensions → Script Commands → Add Directories)
# @raycast.schemaVersion 1
# @raycast.title muz 재생
# @raycast.mode compact
# @raycast.packageName muzplayer
# @raycast.icon 🎵
# @raycast.argument1 { "type": "text", "placeholder": "가수나 곡" }

exec "$HOME/.local/bin/muz" play "$1" 2>&1
