#!/bin/bash
# <xbar.title>muzplayer</xbar.title>
# <xbar.desc>What muzplayer plays now, with play / pause / next / previous (through the muz command)</xbar.desc>
# <xbar.dependencies>jq,curl</xbar.dependencies>
# <swiftbar.hideRunInTerminal>true</swiftbar.hideRunInTerminal>
# <swiftbar.hideLastUpdated>true</swiftbar.hideLastUpdated>
# <swiftbar.hideDisableP>true</swiftbar.hideDisableP>
# SwiftBar (or xbar) menu bar plugin: refreshes every 10 s (the 10s in the file name).
MUZ="$HOME/.local/bin/muz"
export PATH="/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if [ ! -x "$MUZ" ]; then
  echo "♫ | sfimage=music.note"; echo "---"; echo "muz 명령이 없습니다: clients/macos/install.sh 를 실행하세요"; exit 0
fi
if ! J=$("$MUZ" now --json 2>/tmp/muz-swiftbar.err); then
  echo " | sfimage=music.note.list"; echo "---"
  sed 's/|/∣/g' /tmp/muz-swiftbar.err | head -3
  echo "다시 확인 | refresh=true"; exit 0
fi

ACT="bash=$MUZ terminal=false refresh=true"
printf '%s' "$J" | jq -r --arg act "$ACT" '
  def clean: tostring | gsub("\\|"; "∣") | gsub("\n"; " ");
  if . == null then
    " | sfimage=music.note", "---", "받기를 켠 기기가 없습니다", "소리 낼 기기에서 설정 → 외부 연동 → 받기를 켜세요 | size=11"
  else
    .state as $s
    | ($s.track // null) as $t
    | (if $t and $s.playing then (($t.title | clean) + " · " + ($t.artist // "" | clean) + " | sfimage=play.fill length=32")
       elif $t then (" | sfimage=pause.fill") else " | sfimage=music.note" end),
      "---",
      (if $t then ($t.title | clean) + " | size=14", ($t.artist // "" | clean) + " | color=gray", (($t.album // "") | clean) + " | color=gray size=11"
       else "재생 중인 곡 없음" end),
      "기기: " + (.device_name | clean) + " | size=11 color=gray",
      "---",
      (if $s.playing then "일시정지 | sfimage=pause.fill \($act) param1=pause" else "재생 | sfimage=play.fill \($act) param1=play" end),
      "다음 곡 | sfimage=forward.fill \($act) param1=next",
      "이전 곡 | sfimage=backward.fill \($act) param1=prev",
      "---",
      "셔플 " + (if $s.shuffle then "끄기" else "켜기" end) + " | sfimage=shuffle \($act) param1=shuffle param2=" + (if $s.shuffle then "off" else "on" end),
      "음량",
      ("--100% | \($act) param1=vol param2=100", "--70% | \($act) param1=vol param2=70", "--40% | \($act) param1=vol param2=40", "--20% | \($act) param1=vol param2=20")
  end'
URL=$(sed -n 's/^MUZ_URL=//p' "$HOME/.config/muzplayer/cli.conf" 2>/dev/null | tail -n 1)
echo "---"
[ -n "$URL" ] && echo "muzplayer 열기 | href=$URL"
echo "새로 고침 | refresh=true"
