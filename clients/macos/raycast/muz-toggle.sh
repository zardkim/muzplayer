#!/bin/bash
# Raycast Script Command (Raycast → Settings → Extensions → Script Commands → Add Directories)
# @raycast.schemaVersion 1
# @raycast.title muz 재생/일시정지
# @raycast.mode compact
# @raycast.packageName muzplayer
# @raycast.icon ⏯

exec "$HOME/.local/bin/muz" toggle 2>&1
