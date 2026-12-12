#!/bin/bash
# Raycast Script Command (Raycast → Settings → Extensions → Script Commands → Add Directories)
# @raycast.schemaVersion 1
# @raycast.title muz 음량
# @raycast.mode compact
# @raycast.packageName muzplayer
# @raycast.icon 🔊
# @raycast.argument1 { "type": "text", "placeholder": "0~100" }

exec "$HOME/.local/bin/muz" vol "$1" 2>&1
