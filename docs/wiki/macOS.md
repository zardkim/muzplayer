# macOS

맥에서는 Safari나 Chrome으로 그대로 쓸 수 있습니다. 여기에 더할 수 있는 것들을 정리했습니다. 전부 개인용이라 서명 없이 씁니다.

| | 하는 일 | 필요한 것 |
|---|---|---|
| [Dock에 추가](#1-safari-dock에-추가) | 브라우저 탭 대신 독 아이콘과 창 하나 | 없음 |
| [Mac 앱](#2-mac-앱) | 창을 닫아도 재생, 메뉴 막대에 지금 곡, 전역 단축키, 미니 플레이어, 로그인 때 열기 | 릴리즈에서 받아 설치 |
| [`muz` 명령](#3-muz-명령) | 아래 셋(단축어·SwiftBar·Raycast·Alfred)이 함께 쓰는 명령 | API 토큰 |
| [단축어 · Siri](#4-단축어와-siri) | "Siri야, 뮤즈 틀어줘" | `muz` (Mac) / 없음 (아이폰) |
| [SwiftBar](#5-swiftbar-메뉴-막대) | 메뉴 막대에 지금 곡과 재생 버튼 | `muz`, SwiftBar |
| [Raycast · Alfred](#6-raycast--alfred) | 단축키로 불러서 검색하고 재생 | `muz`, Raycast 또는 Alfred(파워팩) |

3~6은 [[외부 연동|외부-연동]]의 **원격 재생**을 씁니다. 소리는 "원격 재생 받기"를 켠 기기에서 납니다.

- 그 기기는 Mac 앱이어도 되고, 휴대폰이나 다른 브라우저여도 됩니다.
- 서버가 역방향 프록시 뒤에 있으면 프록시에서 WebSocket을 켜야 합니다. 방법은 [[외부 연동|외부-연동]]의 "기기가 연결되지 않을 때"에 있습니다.
- 집 안에서만 쓴다면 프록시를 거치지 않는 내부 주소(`http://NAS주소:18150`)로 넣으면 바로 됩니다.

## 1. Safari: Dock에 추가

Safari로 서버를 열고 **파일 → Dock에 추가**를 누릅니다. Chrome에서는 주소창의 설치 아이콘을 누릅니다.

- 키보드의 ⏯ ⏭ ⏮ 키와 제어 센터의 "지금 재생 중"이 그대로 동작합니다.
- 창을 닫으면 음악이 멈춥니다. 계속 재생하려면 Mac 앱을 씁니다.
- 뮤직 영상의 PiP는 Safari에서 앱 안에 떠 있는 플레이어로 열립니다. 다른 앱 위에 따로 떠 있는 창은 Chrome에서만 됩니다.

## 2. Mac 앱

Windows 앱([[Windows 앱|Windows-앱]])과 같은 앱입니다. 서버의 웹 화면을 그대로 띄우고, 다음 기능을 더합니다.

- **메뉴 막대:** 재생 중이면 아이콘 옆에 곡 이름이 보입니다. 메뉴로 재생·일시정지·다음·이전을 하고, 미니 플레이어, 서버 바꾸기, 로그인할 때 열기, 종료를 고릅니다.
- **창을 닫아도 재생:** 빨간 버튼이나 ⌘W는 창만 숨깁니다. 끝내려면 ⌘Q나 메뉴 막대 → 종료를 씁니다. Dock 아이콘을 누르면 창이 다시 열립니다.
- **전역 단축키** (다른 앱을 쓰는 중에도). 파일 → 설정에서 바꾸거나 끌 수 있습니다.

  | 단축키 | 동작 |
  |---|---|
  | ⌃⌥⌘Space | 재생/일시정지 |
  | ⌃⌥⌘→ / ⌃⌥⌘← | 다음 곡 / 이전 곡 |
  | ⌃⌥⌘M | 미니 플레이어 |

  ⌃⌥Space는 맥에서 입력 소스(한/영) 전환이라 피했습니다.
- **미니 플레이어:** 늘 다른 창 위에 떠 있는 작은 창입니다. 커버, 곡, ⏮ ⏯ ⏭, 재생 시간과 진행바, 음악에 맞춰 움직이는 막대가 있습니다.
  - 진행바를 누르거나 끌어서 위치를 옮깁니다(앱 0.7.8, 서버 0.89.2 이상).
  - 색은 재생 중인 곡의 커버를 따릅니다.
  - 아무 데나 끌어다 둡니다. 커버를 누르면 플레이어 창이 열립니다.
  - 모든 데스크톱(Space)에서 보입니다.
- **가사 창:** 미니 플레이어의 마이크 버튼으로 켜는, 따로 떠 있는 창입니다. 잠금·투명도·강조색 같은 설정은 [[Windows 앱|Windows-앱]]의 "가사 창"과 같습니다(메뉴 막대 → 가사 창, 또는 우클릭).
- **로그인할 때 열기:** 맥을 켜면 창 없이 메뉴 막대에만 떠 있습니다.
- 미디어 키와 제어 센터의 "지금 재생 중"도 동작합니다.

### 설치

1. [릴리즈](https://github.com/zardkim/muzplayer-app/releases/latest)에서 맥에 맞는 dmg를 받습니다(앱 0.7.4부터).
   - 인텔 맥과 VM: `muzplayer-<버전>-mac-x64.dmg`
   - M 칩 맥: `muzplayer-<버전>-mac-arm64.dmg`
   - 내 맥이 어느 쪽인지는 애플 메뉴 → 이 Mac에 관하여의 "칩"(Apple M…)이나 "프로세서"(Intel)로 확인합니다.
2. dmg를 열고, 창 안의 `muzplayer`를 옆의 **Applications** 폴더로 끌어 놓습니다.
3. 터미널에서 한 번 실행합니다. Apple 인증을 받지 않은 개인용 앱이라, 하지 않으면 열리지 않습니다. 터미널 대신, 한 번 열어 본 뒤 **시스템 설정 → 개인정보 보호 및 보안**의 **그래도 열기**를 눌러도 됩니다.

   ```bash
   xattr -cr /Applications/muzplayer.app   # 인터넷에서 받은 표시 지우기
   ```

   zip(`muzplayer-<버전>-mac-<칩>.zip`)으로 설치했다면 M 칩 맥은 `codesign --force --deep -s - /Applications/muzplayer.app`도 실행합니다(zip의 앱은 서명되어 있지 않음).
4. 앱을 열고 서버 주소를 넣어 연결합니다.
5. Siri나 휴대폰에서 이 맥으로 틀 수 있습니다. 앱은 원격 재생 받기가 처음부터 켜져 있습니다(서버 0.85.9 이상; 설정 → 외부 연동 → 이 기기에서 원격 재생 받기).
   - 앱은 창을 닫아도 연결을 유지합니다. 그래서 늘 켜 두는 "소리 내는 기기"로 알맞습니다.

**새 버전:** 사이드바 계정 위에 알림이 뜨면 **지금 업데이트**를 누릅니다. 설정 → 버전 정보 → **업데이트 확인**으로 직접 확인할 수도 있습니다.
- 앱이 이 맥에 맞는 zip을 받아 바꿔 넣고 다시 엽니다. 3의 명령도 앱이 알아서 하고, 설정과 로그인은 그대로 남습니다.
- 기록: `~/Library/Logs/muzplayer-update.log`

### 직접 빌드 (선택)

맥에서 빌드하면 서명까지 되어 3 없이 바로 열립니다.

```bash
# Node.js가 없으면: https://nodejs.org 에서 LTS 설치(또는 brew install node)
git clone https://github.com/zardkim/muzplayer-app.git
cd muzplayer-app
npm ci
npm start           # 바로 띄워 보기
npm run dist:mac    # release/mac*/muzplayer.app 과 zip
```

설정 파일: `~/Library/Application Support/muzplayer/settings.json`

## 3. `muz` 명령

단축어, SwiftBar, Raycast, Alfred가 모두 이 작은 명령(셸 스크립트)을 부릅니다. muzplayer 저장소의 `clients/macos`에 있습니다.

1. 서버에서 **설정 → 외부 연동 → API 토큰 만들기**를 합니다. 이름(예: Mac), "원격 재생" 체크, 기간을 고릅니다. 만든 토큰은 한 번만 보입니다.
2. 맥 터미널에서:

   ```bash
   git clone https://github.com/zardkim/muzplayer.git   # 또는 clients/macos 폴더만 복사
   bash muzplayer/clients/macos/install.sh
   ```

   - `~/.local/bin/muz`가 설치됩니다.
   - 서버 주소와 토큰을 묻습니다. 토큰은 `~/.config/muzplayer/cli.conf`에 본인만 읽을 수 있게 저장됩니다.
   - SwiftBar가 있으면 플러그인도 넣습니다.

```bash
muz play 아이유 밤편지    # 검색해서 재생(가장 잘 맞는 곡부터)
muz play                 # 멈춘 곳부터
muz toggle | pause | next | prev
muz vol 40               # 음량 0~100
muz shuffle on|off
muz now                  # 지금 곡
muz devices              # 열려 있는 기기(● 받기 켬)
muz search 아이유         # 곡 번호와 제목 → muz track <번호>
```

특정 기기로만 보내려면 `~/.config/muzplayer/cli.conf`에 `MUZ_DEVICE=기기이름`을 한 줄 넣습니다. 기기 이름은 `muz devices`로 확인합니다.

macOS 15 이상에는 `jq`가 들어 있습니다. 그보다 오래된 맥은 `brew install jq`를 합니다.

## 4. 단축어와 Siri

단축어 이름이 곧 Siri에게 하는 말입니다.

### Mac (`muz` 사용)

단축어 앱 → **+** → 이름을 정하고 동작을 넣습니다.

| 단축어 이름 (= Siri 명령) | 동작 |
|---|---|
| 뮤즈 틀어줘 | ① **텍스트 요청**(질문: "무엇을 틀까요?") → ② **셸 스크립트 실행** |
| 뮤즈 멈춰 | **셸 스크립트 실행**: `~/.local/bin/muz pause` |
| 뮤즈 다음 곡 | **셸 스크립트 실행**: `~/.local/bin/muz next` |
| 지금 무슨 노래야 | **셸 스크립트 실행**: `~/.local/bin/muz now` → **텍스트 말하기** |

"뮤즈 틀어줘"의 셸 스크립트 실행은 이렇게 설정합니다.
- 입력: "텍스트 요청"의 결과
- 입력 전달: **인수로**
- 스크립트: `~/.local/bin/muz play "$@"`

처음 실행할 때 "셸 스크립트 실행 허용"을 묻습니다. 단축어 설정 → 고급 → **스크립트 실행 허용**을 켭니다.

결과를 소리로 듣고 싶으면 마지막에 **텍스트 말하기**를 붙입니다. 결과는 "▶ 밤편지 · 아이유" 같은 한 줄입니다.

### 아이폰 · 애플워치 · 홈팟 (받아서 바로)

만들어 둔 단축어를 받아 추가합니다. 받는 곳과 자세한 설명: 저장소의 [clients/shortcuts](https://github.com/zardkim/muzplayer/tree/main/clients/shortcuts)

- 뮤즈 틀어줘 · 뮤즈 멈춰 · 뮤즈 다음 곡 · 뮤즈 이전 곡 · 지금 무슨 노래야
- 추가할 때 서버 주소(외부 https), API 토큰(**제어** 권한), 재생할 기기 이름(비워 두면 최근 기기)을 묻습니다.
- "뮤즈 틀어줘"는 Siri가 "무엇을 틀까요?"라고 물을 때 답합니다. 이름 뒤에 붙여 말한 것은 단축어로 넘어가지 않습니다.
- 소리는 muzplayer를 열어 둔 기기에서 납니다. Windows·Mac 앱은 켜 두기만 하면 되고(0.85.9부터 원격 재생 받기가 처음부터 켜짐), 브라우저·휴대폰은 원격 재생 받기를 켭니다.
- 이 단축어는 Mac에서도 그대로 씁니다(`muz` 설치 없이).
- 서버 0.85.9 이상이 필요합니다(`POST /api/v1/remote/siri`).

## 5. SwiftBar (메뉴 막대)

[SwiftBar](https://swiftbar.app)(무료, `brew install --cask swiftbar`)를 설치하고 플러그인 폴더를 고른 뒤 `install.sh`를 다시 실행합니다. `muzplayer.10s.sh`가 그 폴더에 들어갑니다.

- 10초마다 지금 곡을 메뉴 막대에 보여 줍니다(▶ 밤편지 · 아이유).
- 메뉴: 곡·가수·앨범·기기 정보, 재생/일시정지, 다음, 이전, 셔플, 음량
- 받기를 켠 기기의 상태를 보여 줍니다. 그런 기기가 없으면 아이콘만 보입니다.

> Mac 앱을 쓰면 앱 자체가 메뉴 막대에 지금 곡을 보여 줍니다. 둘 중 하나만 써도 됩니다.
> SwiftBar는 다른 기기(휴대폰, 거실 PC)에서 나는 음악을 맥에서 조작할 때 쓸모 있습니다.

## 6. Raycast · Alfred

### Raycast (무료)

Raycast → Settings → Extensions → **Script Commands** → **Add Directories** → `muzplayer/clients/macos/raycast`

| 명령 | 하는 일 |
|---|---|
| `muz 재생` | 검색어를 받아 재생 |
| `muz 재생/일시정지` · `muz 다음 곡` · `muz 이전 곡` | 재생 조작 |
| `muz 지금 곡` | 지금 곡 표시 |
| `muz 음량` | 0~100 |

각 명령에 Hotkey를 주면 단축키로도 부를 수 있습니다.

### Alfred (파워팩 필요)

Alfred 설정 → Workflows → **+** → Blank Workflow(이름: muzplayer)를 만들고 다음을 넣습니다.

1. 빈 곳 우클릭 → Inputs → **Script Filter**
   - Keyword: `muz`, "Argument Required"
   - Language: `/bin/bash`, "with input as argv"
   - Script: `~/.local/bin/muz alfred "$1"`
2. 우클릭 → Actions → **Run Script**
   - Language: `/bin/bash`, "with input as argv"
   - Script: `~/.local/bin/muz alfred-run "$1"`
3. 1의 오른쪽 점을 2로 끌어 연결합니다.
4. (선택) 2 → Outputs → **Post Notification**: 텍스트 `{query}`

이제 Alfred에서 `muz 아이유`라고 치면 곡 목록이 나옵니다.
- 첫 줄 "검색 결과 모두 재생"은 가장 잘 맞는 곡부터 목록으로 틉니다.
- 곡을 고르면 그 곡만 틉니다.

## 안 될 때

| 증상 | 확인 |
|---|---|
| `받기를 켠 기기가 없습니다` | 소리 낼 기기에서 muzplayer가 열려 있고 설정 → 외부 연동 → 받기가 켜져 있는지. 그 화면에 "서버에 연결되지 않습니다"면 프록시의 WebSocket 문제([[외부 연동|외부-연동]]) |
| `API 토큰이 맞지 않거나 만료됐습니다` | 토큰을 새로 만들고 `muz setup` |
| `이 토큰으로는 할 수 없는 일입니다` | 토큰을 만들 때 "원격 재생"을 체크했는지 |
| 명령은 갔는데 소리가 안 남 | 그 기기에서 재생 버튼을 한 번 누릅니다(브라우저 자동 재생 제한). Mac 앱은 해당 없음 |
| Mac 앱 단축키가 안 먹음 | 다른 앱이 같은 키를 쓰는 경우. 파일 → 설정에서 바꾸면 겹치는 키를 알려 줍니다 |
