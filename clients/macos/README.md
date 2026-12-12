# muzplayer: macOS 도구

원격 재생 API(위키 "외부 연동")로 맥에서 muzplayer를 조작하는 작은 도구들입니다. 설치와 사용법은 위키 **macOS** 페이지(`docs/wiki/macOS.md`)에 있습니다.

| 파일 | |
|---|---|
| `muz` | 명령줄 도구(bash 3.2, curl, jq). 다른 것들이 모두 이걸 부릅니다 |
| `install.sh` | `~/.local/bin/muz` 설치, 서버·토큰 설정, SwiftBar 플러그인 복사 |
| `swiftbar/muzplayer.10s.sh` | SwiftBar·xbar 메뉴 막대 플러그인 |
| `raycast/*.sh` | Raycast Script Commands |

Mac 데스크톱 앱은 `muzplayer-windows` 저장소에 있습니다(같은 Electron 앱).
