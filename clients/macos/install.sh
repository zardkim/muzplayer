#!/bin/bash
# Puts the muz command in ~/.local/bin, asks for the server and API token once, and copies the
# SwiftBar plugin to SwiftBar's plugin folder when SwiftBar is set up. Run it again after a pull.
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
BIN="$HOME/.local/bin"

command -v jq >/dev/null || { echo "jq가 없습니다. macOS 15 이상에는 들어 있고, 아니면 brew install jq"; exit 1; }
mkdir -p "$BIN"
cp "$HERE/muz" "$BIN/muz"
chmod +x "$BIN/muz" "$HERE"/raycast/*.sh "$HERE"/swiftbar/*.sh
echo "✓ $BIN/muz"
case ":$PATH:" in *":$BIN:"*) ;; *)
  echo "  터미널에서 'muz'로 쓰려면 ~/.zshrc 에 다음 줄을 넣으세요:  export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
esac

if [ ! -f "$HOME/.config/muzplayer/cli.conf" ]; then
  "$BIN/muz" setup
else
  echo "✓ 설정 있음 (~/.config/muzplayer/cli.conf). 바꾸려면: $BIN/muz setup"
fi

PLUGINS=$(defaults read com.ameba.SwiftBar PluginDirectory 2>/dev/null || true)
if [ -n "$PLUGINS" ] && [ -d "$PLUGINS" ]; then
  cp "$HERE/swiftbar/muzplayer.10s.sh" "$PLUGINS/"
  echo "✓ SwiftBar 플러그인 → $PLUGINS"
else
  echo "· SwiftBar: 설치하고 플러그인 폴더를 고른 뒤 이 스크립트를 다시 실행하세요 (brew install --cask swiftbar)"
fi
echo "· Raycast: Settings → Extensions → Script Commands → Add Directories → $HERE/raycast"
echo
"$BIN/muz" devices || true
