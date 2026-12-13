#!/bin/bash
# Signs the Siri shortcuts on a Mac (Apple opens only signed shortcuts; only a Mac signed in to
# iCloud can sign). Run it in this folder of a clone, or on its own: it then takes the unsigned
# files from the Gitea repository. The signed ones land in ~/Desktop/muzplayer-shortcuts.
#
#   bash sign.sh
#   curl -fsSL https://gitea.nurilab.pe.kr/nuricom/muzplayer/raw/branch/main/clients/shortcuts/sign.sh | bash
set -euo pipefail

RAW=https://gitea.nurilab.pe.kr/nuricom/muzplayer/raw/branch/main/clients/shortcuts/unsigned
NAMES=("뮤즈 틀어줘" "뮤즈 멈춰" "뮤즈 다음 곡" "뮤즈 이전 곡" "지금 무슨 노래야")
OUT="$HOME/Desktop/muzplayer-shortcuts"

command -v shortcuts >/dev/null || { echo "macOS의 shortcuts 명령이 없습니다(Mac에서 실행하세요)." >&2; exit 1; }
here="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$OUT"

for n in "${NAMES[@]}"; do
  src="$here/unsigned/$n.shortcut"
  if [ ! -f "$src" ]; then
    src="$work/$n.shortcut"
    curl -fsSL "$RAW/$(printf '%s' "$n" | sed 's/ /%20/g' | perl -pe 's/([^\x00-\x7f])/sprintf("%%%02X", ord($1))/ge').shortcut" -o "$src"
  fi
  # the signer reads binary plists more reliably than XML
  cp "$src" "$work/in.shortcut"
  plutil -convert binary1 "$work/in.shortcut"
  shortcuts sign --mode anyone --input "$work/in.shortcut" --output "$OUT/$n.shortcut"
  echo "✓ $n"
done
echo
echo "서명한 단축어: $OUT"
open "$OUT" 2>/dev/null || true
