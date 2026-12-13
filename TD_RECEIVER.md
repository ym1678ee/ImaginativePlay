# TouchDesigner 수신부 가이드 (라이다 → TD, B안)

대상: TD를 만지는 사람 (병합 담당).
전제: **B안** — 해적 장면은 웹캠(`swing_out` → `count_event` → `pirate_switch`)이 계속 구동하고,
라이다는 **별도 장면**(발 위치 표시, 발판 이벤트)만 구동한다.
**2026-12-12 변경 (장면 흐름, 3-1)**: 3면 배경이 거실 ↔ 바다로 바뀌고, 해적은 **정면**에 나온다.
존 0~3 중 하나를 밟으면 바다, 존 3을 밟으면 해적 등장, 웹캠 스윙 3회에 쓰러짐과 엄마 목소리, 그 뒤 거실로 돌아온다.
단계는 `scene_ctl` 한 곳에서만 바꾼다. 스윙 횟수와 해적 동작(휘청/쓰러짐)은 여전히 웹캠이 구동한다.

**투사 구조**: 프로젝션 **정면, 측면, 바닥 3곳**. 면마다 **별도 출력(Window COMP)** 으로 보낸다 (2026-12-07 확정).
2026-12-12부터 출력 노드는 `front_out`(배경 + 해적), `side_out`(배경), `floor_out`(배경 + 물결)이다.
예전 `wall_out`(측면 해적)과 `lidar/out`(검은 배경 + 발 원)은 더 이상 프로젝터에 연결하지 않는다.
`wall_out`과 그 입력인 `over`, `sea_loop2`는 아무 데서도 쓰지 않으므로 지워도 된다. `front_comp`가 이미 있으면 장면 설치 스크립트도 `over`를 찾지 않는다.

> 이 문서의 TD 노드·파라미터 이름은 TD 버전에 따라 조금 다를 수 있다. 막히면 해당 노드 Info(가운데 클릭)를 보고 알려 달라.

---

## 0. 먼저 알아둘 것

| 항목 | 값 |
| --- | --- |
| 프로토콜 / 주소 | OSC over UDP, `127.0.0.1:7000` (TD가 **수신**) |
| 좌표계 (`/foot/pos`) | **0~1, 원점 왼쪽 아래, +v 위쪽**. 4점 보정을 마친 뒤 값. 보정 파일이 없으면 센서 mm가 그대로 나가니 주의 |
| 발이 사라질 때 | 브릿지는 **"사라졌다"는 메시지를 보내지 않는다.** 메시지가 멈출 뿐이다 → TD가 일정 시간 갱신 없으면 지워야 한다 |
| 연결 상태 | `/bridge/status` 1=정상, 0=센서 끊김. 0.5초마다 전송. **메시지 자체가 오지 않으면 브릿지 프로세스가 죽은 것** |
| 포트 점유 | 웹캠 쪽이 7000을 쓰고 있지 않은지 확인 |

### 받는 메시지

| 주소 | 인자 | 빈도 | 의미 |
| --- | --- | --- | --- |
| `/foot/pos` | `id(int) u(float) v(float)` | 약 10Hz, 발마다 1개 | 발 위치 |
| `/step/zone` | `zone_id(int)` + (보정이 있으면) `u v` | 이벤트 1회 | 해당 발판 밟음. `u v`는 존 중심의 투사 좌표 (물결 이펙트용, [TD_RIPPLE.md](TD_RIPPLE.md)). `config.json`의 `zones.effect_offset_mm`(mm, 바닥 그림 u/v 방향)만큼 옮겨서 보냄 (2026-12-14 현장 v +100: 발목 대신 발끝 쪽) |
| `/trigger/pirate` | `1` | 이벤트 1회 | **B안에서는 사용하지 않음** (`zones.pirate_zone`을 null로 두면 아예 안 나감) |
| `/bridge/status` | `0` 또는 `1` | 0.5초마다 | 브릿지 상태 |
| `/zone/in` | `o0 o1 o2 o3` (0/1) | 바뀔 때 + 0.5초마다 | 존마다 지금 발이 올라가 있으면 1 (반경 x 1.2). TD `lidar/zone_in`(z0~z3, seen)에 저장, `swing_logic`이 존 3 위에서만 스윙을 셈 (2026-12-14, 설치: `Scripts/td/scene/zone_in_setup.py`) |

---

## 1. 라이다 없이 테스트하기

라이다 없이도 TD 쪽을 전부 만들고 검증할 수 있다.

```
cd Scripts\lidar_bridge
python fake_sender.py --demo      # 발 하나가 지그재그로 걸으며 존 0~3을 밟음 (반복)
python fake_sender.py             # 대화형: f 0 0.5 0.3 / z 2 / s 0 ...
```

실제 브릿지(`main.py`)와 **동시에 켜지 말 것.**

---

## 2. TD에서 만들 노드 (컨테이너 `lidar` 하나에 모으기)

웹캠 네트워크와 섞이지 않게 **새 Base COMP `lidar`** 안에서 작업한다. 이름 충돌을 피하려고 노드 이름 앞에 `l_`을 붙여도 좋다.

```
lidar (Base COMP)
 ├─ oscin           OSC In DAT   (포트 7000)  + 콜백 DAT oscin_callbacks
 ├─ feet            Table DAT    (헤더 id,u,v,seen,y)
 ├─ feet_chop       DAT to CHOP  (feet → 채널)
 ├─ zone_evt        Constant CHOP (zone, n)
 ├─ zone_handler    CHOP Execute DAT (zone_evt의 n 변화 → 발판 이벤트)
 ├─ bridge_status   Constant CHOP (ok, seen)
 ├─ watchdog        Execute DAT  (발 만료 + 상태 감시 + 빈 화면일 때 렌더 끔)
 ├─ mat1 / geo1 / cam1 / render1   발 표시 (2-4)
 └─ out             Null TOP     (최종 출력, 아직 미구성)
```

> **검증 상태 (2026-12-06)**: 2~4장의 구성은 TD에서 `fake_sender.py`로 직접 따라 해서 확인했다
> (OSC 수신, `feet` 저장·만료, 원 표시, 발판 이벤트, `bridge_status` 끊김 감시). 6장 체크리스트 참고.
> 확인한 TD는 최신 버전이라 파라미터 이름이 예전 문서와 다를 수 있다 (예: Instance 페이지의 `Translate OP`).

### 2-1. OSC 수신 (`oscin`)
1. **OSC In DAT** 생성. `Network Port` = `7000`, `Local Address`는 비워 둔다 (또는 `127.0.0.1`).
2. `Active`가 켜져 있는지 확인.
3. 콜백 DAT(`oscin_callbacks`)의 내용을 아래로 교체한다.

```python
# oscin_callbacks: 라이다 브릿지 OSC 수신
ASPECT = 9 / 16          # 투사 화면 세로/가로 (16:9). 캔버스 비율이 다르면 바꾼다

def onReceiveOSC(dat, rowIndex, message, bytes, timeStamp, address, args, peer):
    now = absTime.seconds
    if address == '/foot/pos' and len(args) >= 3:
        feet = op('feet')
        tid = str(int(args[0]))
        u, v = float(args[1]), float(args[2])
        vals = [tid, u, v, now, v * ASPECT]       # 5번째 열 y = 렌더용 세로 좌표 (비율 보정 포함)
        if feet.row(tid) is None:                 # 첫 열(id)로 찾기
            feet.appendRow(vals)
        else:
            feet.replaceRow(tid, vals)
    elif address == '/step/zone' and len(args) >= 1:
        c = op('zone_evt')
        c.par.value0 = int(args[0])               # 마지막으로 밟은 발판
        c.par.value1 = c.par.value1.eval() + 1    # 이벤트 카운터 (바뀌면 이벤트 발생)
    elif address == '/bridge/status' and len(args) >= 1:
        s = op('bridge_status')
        s.par.value0 = int(args[0])
        s.par.value1 = now                        # 마지막 수신 시각
    return
```

### 2-2. 데이터 보관 노드
- **`feet`**: Table DAT. 첫 행(0행)이 헤더 `id  u  v  seen  y`여야 한다.
  **새 Table DAT에는 `r1c1` 같은 기본 셀이 들어 있으므로 먼저 비우고 넣는다.** Textport(`Alt+T`)에서 한 번만:
  ```python
  op('/project1/lidar/feet').clear(); op('/project1/lidar/feet').appendRow(['id','u','v','seen','y'])
  ```
  경로는 네트워크 창 위쪽에 보이는 현재 경로로 바꾼다 (Textport에서 상대 경로 `op('feet')`는 안 잡힐 수 있다).
  헤더가 0행이 아니면 `watchdog`가 `feet[r, 'seen']`을 못 읽는다.
- **`zone_evt`**: Constant CHOP. 채널 2개: `zone`(값0), `n`(값1) — Name0=`zone`, Name1=`n`.
- **`bridge_status`**: Constant CHOP. 채널 2개: `ok`(값0), `seen`(값1). 초기값 `ok`=0.

### 2-3. 발 만료 + 끊김 감시 (`watchdog`)
브릿지는 발이 사라지면 메시지를 그냥 멈춘다. 갱신이 없는 발은 TD가 직접 지운다.
**Execute DAT** 생성, `Frame Start` 켜기, 아래 스크립트:

```python
FOOT_TIMEOUT = 0.5      # 이 시간 이상 갱신이 없으면 발 제거(초)
STATUS_TIMEOUT = 2.0    # 이 시간 이상 상태 메시지가 없으면 브릿지 죽음으로 간주(초)

def onFrameStart(frame):
    now = absTime.seconds
    feet = op('feet')
    for r in range(feet.numRows - 1, 0, -1):          # 0행은 헤더
        try:
            stale = now - float(feet[r, 'seen']) > FOOT_TIMEOUT
        except (TypeError, ValueError):               # 셀이 없거나 숫자가 아님: 이상한 행은 지운다
            stale = True
        if stale:
            feet.deleteRow(r)
    op('geo1').render = feet.numRows > 1              # 발이 없으면 렌더 끔 (2-4의 모서리 원 방지)
    s = op('bridge_status')
    if now - s.par.value1.eval() > STATUS_TIMEOUT:
        s.par.value0 = 0                              # 메시지 자체가 없음 = 브릿지 다운
    return
```

이렇게 하면 `bridge_status/ok`는 **센서 끊김(0 수신)**과 **브릿지 프로세스 죽음(수신 없음)**을 둘 다 0으로 보여 준다.
`try/except`는 `feet`에 이상한 행이 들어와도 매 프레임 오류가 반복되지 않게 하는 안전장치다.

### 2-4. 발 위치 보기 (최소 구성)
1. **DAT to CHOP** `feet_chop`: Input=`feet`, `First Row is`=Names, `Output`=Channel per Column. 채널 `id`, `u`, `v`, `seen`, `y`가 발 개수만큼의 샘플로 나온다.
2. **Constant MAT** `mat1`: 밝은 색(흰색/빨강). 없으면 조명이 없어 검게 그려져 안 보일 수 있다.
3. **Geometry COMP** `geo1`: 안의 Torus SOP를 지우고 **Circle SOP**(`Radius`=`0.015`)를 넣고 표시/렌더 플래그를 켠다.
   - `Render` 탭: `Material`=`mat1`
   - `Instance` 탭: `Instancing` 켜기, **`Translate OP`=`feet_chop`**, `Translate X`=`u`, **`Translate Y`=`y`**(`v`가 아님), `Translate Z`는 비움.
     (이전 버전 이름은 `Instance CHOP/DAT`다.) `Default Instance OP`, `Rotate OP`, `Scale OP` 등은 비워 둔다.
     `Instance Count Mode`는 기본 `Instance OP(s) Length`로 두면 `feet_chop` 샘플 수만큼 원이 복제된다.
4. **Camera COMP** `cam1`: Projection=Orthographic, `Ortho Width`=`1`, `Translate X`=`0.5`, `Translate Y`=`0.28125` (0.5 × 9/16), `Translate Z`=`5`.
5. **Render TOP** `render1`: `Geometry`=`geo1`, `Camera`=`cam1`, 조명은 비움.
   해상도는 투사 비율(16:9)에 맞춘다. **TD Non-Commercial은 해상도가 1280×1280으로 제한되므로 1280×720을 쓴다** (LIDAR.md 7장, 라이선스 수치는 공식 사이트로 재확인 필요). 해상도는 보정에 영향이 없다 — 좌표가 0~1 비율이기 때문이다.
6. **세로 비율 보정**은 `y = v × 9/16`을 콜백이 미리 계산해 `feet`의 `y` 열에 넣는 방식이다 (TD 캔버스는 16:9 가로 그대로이고, 센서가 투사 화면 옆에 있어도 보정이 처리하므로 TD 쪽 값은 같다).
   캔버스 비율이 다르면 콜백의 `ASPECT`와 `cam1`의 `Translate Y`(= 0.5 × ASPECT)를 함께 바꾼다.
7. **발이 없을 때 모서리(0,0)에 원이 남는 문제**: `feet`가 헤더만 남으면 `feet_chop`이 값 0짜리 샘플 1개를 내서 (0, 0) 위치에 원이 그려진다 (확인됨).
   `watchdog`의 `op('geo1').render = feet.numRows > 1`이 이를 막는다 (2-3). 예비 방법: `Instance Count Mode`=Manual, `Num Instances`=`op('feet').numRows - 1` (미검증).
8. 원 크기는 Circle SOP `Radius`로 조절한다 (반경 0.015는 화면 가로의 지름 약 3%).

> 이 보정은 4점 보정 때 "투사 화면의 `0.1/0.9` 네 모서리에 마커를 놓았다"는 전제와 맞아야 한다. 마커를 놓은 방식이 다르면 알려 달라 — `calibration.targets`를 바꾸면 된다.

---

## 3. 발판 이벤트 쓰기 (`/step/zone`)

`zone_evt/n`이 1씩 올라갈 때가 이벤트다 (같은 발판을 연속으로 밟으면 `zone`은 안 바뀌고 `n`만 오르므로 기준은 항상 `n`).
**CHOP Execute DAT** `zone_handler`를 만들어 `zone_evt`를 감시한다.

| 파라미터 | 값 |
| --- | --- |
| `CHOPs` (또는 `CHOP`) | `zone_evt` |
| `Channel Names` | **`n`** (비우거나 `*`면 `zone`, `n` 둘 다 반응해서 한 번 밟는데 두 번 호출됨) |
| `Value Change`, `Active` | 켜기 |
| 나머지 (`Off to On` 등) | 꺼 둠 |

```python
def onValueChange(channel, sampleIndex, val, prev):
    zone = int(op('zone_evt')['zone'].eval())     # Channel 객체는 .eval()로 값을 읽는다
    print('발판 밟음: zone', zone, ' (n =', int(val), ')')
    # TODO: 여기서 해당 발판의 연출(소리, 파티클, 장면 전환 등)을 실행
    return
```

초기 테스트는 `print`만으로 충분하다. 연출은 팀이 정하는 대로 이 함수에서 분기한다.

> **알려진 한계**: 같은 TD 프레임에 `/step/zone`이 두 번 들어오면 (발 두 개가 한 스캔에서 각자 존에 머무름 조건을 채우는 경우) `zone`은 마지막 값으로 덮어쓰이고 `n`만 2 올라가서 핸들러가 한 번만 호출된다. 데모에서는 발생하지 않는다.
> 물결 이펙트처럼 이벤트마다 위치가 필요하면 `n`/`zone` 대신 **이벤트를 Table DAT 큐에 행으로 쌓고 핸들러가 한 행씩 처리**하는 방식으로 바꾼다.

### 3-1. 장면 흐름: 거실 → 바다 → 해적 → 엔딩 (2026-12-12)

코드는 [Scripts/td/scene/](Scripts/td/scene/)에 있고, TD에는 설치 스크립트로 넣는다. (같은 날 먼저 만든 "해적 등장 게이트"는 이것으로 대체됨)

| 단계 | 시작 조건 | 정면 `front_out` | 측면 `side_out` | 바닥 `floor_out` | 웹캠 스윙 |
| --- | --- | --- | --- | --- | --- |
| 0 거실 | 처음, 엔딩 뒤 | 거실 | 거실 | 거실 (+ 물결) | 무시 |
| 1 바다 | 존 0~3 중 하나 | 바다 | 바다 | 바다 + 물결 | 무시 |
| 2 해적 | 존 3 | 바다 + 해적 대기 | 바다 | 바다 + 물결 | 셈: 휘청 → 크게 휘청 → 쓰러짐 |
| 3 엔딩 | 스윙 3회 | 쓰러진 해적 + 엄마 목소리 | 바다 | 바다 | 무시 |

- 거실 ↔ 바다는 **5초 크로스페이드**로 3면이 함께 바뀐다 (`scene_mix` 하나를 3면이 같이 씀). 해적도 같은 값으로 투명도가 바뀌어 거실로 돌아갈 때 함께 사라진다.
- 엔딩: 쓰러진 뒤 **5초** 지나면 거실로 전환 시작. 엄마 목소리는 쓰러지는 순간 재생.
- 예외: 바다 단계에서 **발이 20초 동안 없으면** 거실로 / 해적 단계에서 **스윙이 60초 동안 없으면** 거실로 / 거실로 돌아온 뒤에는 **영역에서 발이 3초 동안 사라져야** 다음 체험을 받음 (같은 관람객이 내려오며 다시 밟는 것 방지)
- **발 원(빨간 원)은 출력하지 않는다.** `floor_out`에는 물결(`lidar/ripple_img`)만 들어간다.
- **스태프 키** (TD 창이 선택되어 있어야 함): **S** = 바다, **P** = 해적(거실이면 바다로 바꾸며 등장), **O** = 거실로 초기화(바로 다음 체험 받음). 라이다가 끊기면(`ok` = 0) 자동으로 넘어가지 않으니 스태프가 키로 진행한다. Textport나 파라미터 칸에 s/p/o를 입력할 때도 반응할 수 있다.
- 설정값은 `scene_ctl` 맨 위: `START_ZONES`, `PIRATE_ZONE = 3`, `FADE_S = 2`(거실 -> 바다), `RETURN_FADE_S = 2`(-> 거실), `SEA_IDLE_S = 20`, `PIRATE_IDLE_S = 60`, `ENDING_HOLD_S = 0`(쓰러짐과 동시에 거실 전환), `REARM_EMPTY_S = 3`. 바꾸면 `Scripts/td/scene/scene_ctl.py`도 같이 고친다.

**에셋**: 임시 이미지와 소리는 `python Scripts/td/scene/make_temp_assets.py`로 `assets/temp/`에 만든다
(`living_front/side/floor.png`, `sea_front/side/floor.png` 1280×720, `mom_voice.wav` Windows 한국어 음성 합성 "얘야, 밥 먹자! 이제 들어와.").
엄마 목소리만 다시 만들 때는 `--voice`를 붙인다.
- **엄마 목소리 앞에는 무음 1초를 둔다.** 소리 장치가 절전에서 깨어나는 동안 첫 음절이 잘리기 때문이다 (2026-12-12 사용자 확인: 오래 조용하다가 재생하면 앞이 잘리고 바로 다시 재생하면 온전함. 0.5초로는 여전히 조금 잘림). 임시 음성은 자동으로 붙고, **실제 에셋도 앞에 1초 무음을 넣어 받는다**. 말 끝이 `ENDING_HOLD_S`(5초)를 넘지 않게 한다.
실제 에셋은 `assets/temp/`에 **같은 이름(확장자 자유)** 으로 넣고 Textport에서 한 줄 실행하면 다시 연결된다 (영상이 있으면 이미지보다 우선).
```python
exec(open(project.folder + '/Scripts/td/scene/relink_assets.py', encoding='utf-8').read())
```
- 배경은 **영상(mp4, mov 등)도 된다** (파일 찾기·재생 관리 코드는 가짜 TD 환경으로 확인, 이미지 상태로 TD 재설치 후 장면 흐름 정상 확인 2026-12-12. 실제 영상 파일로는 아직 미확인). 영상이면 Play Mode = Sequential, 끝나면 처음부터 반복으로 설정되고, `scene_ctl`이 **보이는 쪽만 재생**한다 (거실이면 바다 영상 정지, 바다면 거실 영상 정지, 전환 중에는 둘 다).
- 영상 권장: **1280×720 이하, HAP 코덱**(그래픽 카드로 풀어 CPU 부담이 적음, 파일은 큼). H.264도 되지만 크로스페이드 중에는 6개 중 최대 6개가 동시에 재생되니 **하나 넣을 때마다 FPS를 확인**한다. 영상 속 소리는 재생되지 않는다.
- **해적 영상 모드** (2026-12-14): 해적 단계에서 **정면 전체를 해적 영상으로 바꾼다** (배경 위에 겹치는 방식이 아니라 통째로 교체, 투명도 필요 없음).
  `assets/temp/`에 `pirate_idle`, `pirate_hit`, `pirate_fall` 영상(확장자 자유)을 넣고 한 번 설치한다. 이후 파일만 바꿀 때는 `relink_assets.py`.
  ```python
  exec(open(project.folder + '/Scripts/td/scene/pirate_video_setup.py', encoding='utf-8').read())
  ```
  - 연결: `front_comp` → `front_scene` (Cross, 입력 1 = `pirate_vsel`) → `front_map`(비율 맞춤) → `front_out`. 해적 영상도 정면 배경과 똑같이 1.6x1.5 스크린에 맞춰진다.
  - `pirate_vsel` 입력 0 idle(반복) / 1 hit / 2 fall. `pirate_vstate`: `pmix`(0 배경, 1 해적 영상), `hit_len`, `fall_len`(`relink_assets.py`의 `PIRATE_LEN`, 지금 2초. 없으면 파일 길이).
  - 흐름: 해적 등장 = 바다 → idle 1초 전환(`PIRATE_FADE_S`) / 스윙 1, 2회 = hit 처음부터 재생 후 idle / 3회 = fall 재생 후 마지막 장면 유지 + 엄마 목소리 / 쓰러짐과 동시에 배경과 함께 2초 동안 거실로(`ENDING_HOLD_S = 0`, `RETURN_FADE_S`. `ENDING_WAIT_FALL = True`면 fall 길이만큼 기다림).
  - 이미지 해적(`pirate_switch`)은 이 모드에서 계속 숨긴다. 되돌리기: `front_map`(없으면 `front_out`) 입력 0을 `front_comp`로 다시 연결하고 `pirate_vsel` 삭제.
  - 가짜 TD 환경으로 흐름 확인, 실제 TD와 영상으로는 미확인.

- **배경음 / 효과음** (2026-12-14, `sound_ctl`): 엄마 목소리와 같은 **winsound** 방식 (Windows 기본 출력 장치). TD 소리 노드는 프로젝터 연결 뒤 소리가 안 나는 일이 반복되어 쓰지 않음. MCI 방식도 TD 안에서 소리가 안 나서 바꿈.
  - winsound는 한 프로세스에 한 소리만 나므로 소리마다 `sound_player.py`를 `pythonw`(Python314)로 따로 띄운다. TD가 꺼지면 배경음 프로세스도 스스로 끝남
  - 파일 `assets/temp/` (**wav만**, mp3는 wav로 바꿔 넣음): `living_music`(거실 반복), `sea_music`(바다+해적 반복), `sfx_hit`(스윙 1, 2, 3회), `sfx_fall`(3회)
  - 배경음은 `scene_mix` 0.5에서 바로 바뀜 (볼륨 조절이 없어 교차 페이드 없음). 볼륨은 wav 파일 자체 크기
  - 설치: `exec(open(project.folder + '/Scripts/td/scene/sound_setup.py', encoding='utf-8').read())` (sound_ctl 만들기, scene_ctl/count_event 교체, 백업 `Backup/sound_<시각>/`)
  - Textport: `m = op('/project1/sound_ctl').module` → `m.status()`, `m.reopen()`(출력 장치/파일을 바꾼 뒤), `m.sfx('hit')`, `m.mute(True)`
  - 이 노트북에서 무음 wav로 시작, 바다 전환(이전 프로세스 종료), 효과음 2개 동시, 정지, TD 종료 시 자동 종료 확인. TD 안에서는 미확인

- **바다 조각 (바닥)** (2026-12-14, 디자인 팀 ocean1.8): `exec(open(project.folder + '/Scripts/td/ocean/ocean_install.py', encoding='utf-8').read())`
  - `/project1/ocean`: ocean1.8의 노드 92개를 `Scripts/td/ocean/ocean_net_18.json`대로 그대로 만든다 (이미지 `assets/ocean_parts2/`, 배경 base.jpg는 빼고 투명)
  - 바닥 바다 쪽 = `ocean_floor`(Over: 조각 위 / `bg_floor_sea` 바다 영상 아래, 1280x720 채움) → `bg_floor` 입력 1. **빛 링 물결 끔** (`floor_out` ← `bg_floor`)
  - 움직임은 `ocean_motion.py` (라이다 발 밀림, 발판 물결, 대기 출렁임, 거실 단계에서는 계산 멈춤). 1.8은 1280x1280에 배치 후 가운데 640폭만 보이므로 좌표 배율 `kxy` (2, 1)
  - `setup.py`를 다시 실행해도 이 연결은 유지. 되돌리기는 `ocean_install.py` 맨 위
  - **빛 파형은 처음 밟을 때만** (12/14): `Scripts/td/scene/ripple_gate_setup.py`. `ripple_gate`(gate) → `floor_ripple_gate`(Cross: 투명 ↔ 빛 파형) → `floor_comp` → `floor_out`. `scene_ctl`이 거실 다음 체험 대기(ready) 중과 처음 밟은 뒤 `FIRST_RIPPLE_S` 2.6초 동안만 켬(0.4초 페이드. 엔딩 뒤 걸어 나갈 때는 꺼짐). 바다/해적 단계에서 밟으면 조각 일렁임만

**설치**: 병합본 `.toe`에서 Textport(`Alt+T`)에 한 줄 실행 → 출력 확인 → `Ctrl+S`.
```python
exec(open(project.folder + '/Scripts/td/scene/setup.py', encoding='utf-8').read())
```
바꾸는 스크립트는 `Backup/scene_날짜시각/`에 백업된다. 여러 번 실행해도 노드가 중복으로 생기지 않는다. 만드는 노드 (`/project1`):

| 노드 | 역할 |
| --- | --- |
| `scene_state` (Constant CHOP) | `stage` 0~3, `t` 마지막 활동 시각, `ready` 다음 체험 받음 |
| `scene_mix` (Constant CHOP) | `mix` 0 거실 ~ 1 바다 |
| `scene_ctl` (Text DAT), `scene_tick` (Execute DAT) | 단계 전환 함수, 매 프레임 타이머와 크로스페이드 |
| `bg_<면>_living`, `bg_<면>_sea` (Movie File In), `bg_<면>` (Cross TOP) | 면별 배경 (front, side, floor) |
| `pirate_level` (Level TOP), `front_comp` (기존 `over` 복사), `front_out` | 정면: 해적 + 배경. 해적 이미지(400x600 세로)가 잘리지 않게 `front_comp`의 Pre-Fit Overlay = **Best Fit** (복사해 온 Fit Horizontal은 위아래가 잘림, 2026-12-12 사용자 수정). 크기/위치는 같은 페이지의 Scale, Translate, Justify |
| `side_out` | 측면: 배경 |
| `floor_ripple` (Select TOP → `lidar/ripple_img`), `floor_comp` (Over TOP), `floor_out` | 바닥: 물결 + 배경 |
| `mom_voice` (Audio Play CHOP, 없으면 Audio File In + `mom_voice_out`) | 엄마 목소리 |
| `pirate_keys` (Keys `s p o`), `scene_keys_exec` | 스태프 키. 이전 게이트 노드(`pirate_gate`, `pirate_gate_ctl`, `pirate_keys_exec`)는 삭제 |

**현장 배치에서 바뀌는 것**: 해적이 정면에 나오므로 **웹캠은 정면 쪽에서 존 3에 선 관람객을 보도록** 둔다(거리 기준 `MIN_SW` 확인). 존 3은 **정면 벽 쪽 마지막 발판**이 되게 `config.json` `zones.list`를 잡는다 (2026-12-12부터 투사 좌표 u, v로 적음: 바닥 그림 왼쪽에서 오른쪽으로 0 -> 3. 바닥 그림의 오른쪽이 정면 벽 쪽이 되게 바닥 투사 방향을 맞춘다). Window COMP 3개를 `front_out`, `side_out`, `floor_out`에 각각 연결한다 (3-2).

**검증** (`fake_sender`와 웹캠으로)

| # | 입력 | 기대 결과 |
| --- | --- | --- |
| S1 | 설치 직후 | 3면 거실, `scene_state/stage` = 0 |
| S2 | 거실에서 스윙 | 변화 없음 |
| S3 | `walk` 또는 `z 0` | 5초 동안 3면이 바다로, 바닥에 물결 |
| S4 | 바다에서 스윙 | 변화 없음 |
| S5 | `z 3` | 정면에 해적 대기 |
| S6 | 스윙 1, 2, 3회 | 휘청 → 크게 휘청 → 쓰러짐 + 엄마 목소리. 5초 뒤 5초 동안 3면 거실로, 해적도 사라짐 |
| S7 | 거실 전환이 끝나고 3초가 지나기 전에 `z 1` → 그 뒤 다시 `z 1` | 처음엔 변화 없음, 두 번째엔 바다로 (발이 계속 들어오면 `walk`를 끄고 확인) |
| S8 | `z 2` 후 아무것도 보내지 않음 | 20초 뒤 거실로 |
| S9 | 키 S / P / O | 바다 / 해적 / 거실 |

> 가짜 TD 환경 시뮬레이션으로 S1~S9 흐름을 통과했고, 이후 TD에 설치("설치 완료")해 `fake_sender`와 웹캠으로 확인했다 (2026-12-12, 사용자 확인). 엄마 목소리 노드는 Audio Play CHOP이며 재생 펄스 이름은 `trigger`다.

### 3-2. 프로젝터 출력: 면마다 Window COMP (2026-12-12)

`front_out`, `side_out`, `floor_out`을 프로젝터 3대에 하나씩 전체 화면으로 띄운다. 노트북 화면은 운영자용(TD 편집 화면)으로 남긴다.

**하드웨어 (현장 노트북 LG gram 15ZB90Q: HDMI 1, USB-C 2)**
- 그래픽(Iris Xe)은 노트북 화면 포함 **최대 4화면**: 노트북 + 프로젝터 3대가 한계다.
- USB-C 하나는 충전에 써야 하므로, **충전 통과(PD pass-through) 기능이 있는 USB-C 허브(HDMI 포함)** 를 그 포트에 꽂고 충전기를 허브의 PD 단자에 꽂는다.
  연결 예: 노트북 HDMI -> 프로젝터 1 / USB-C 1 -> USB-C to HDMI -> 프로젝터 2 / USB-C 2 -> PD 허브(충전기 + HDMI) -> 프로젝터 3.
  허브는 충전 전력 일부를 자기가 쓰므로 노트북 충전기 출력(65W 이상)을 그대로 받을 수 있는 제품으로 고르고, **TD를 켠 채 1시간 이상 배터리가 줄지 않는지** 확인한다.
- 라이다, 웹캠은 USB-A 단자에 꽂는다. 오디오는 유선 출력 권장 (블루투스는 깨어나는 지연이 김, 3-1 엄마 목소리 참고).
- 노트북을 여러 대 쓰는 방식(대당 TD 하나, 장면 상태를 네트워크로 맞춤)은 동기화와 고장 지점이 늘어 권하지 않는다. 허브로 안 될 때의 대안으로만 둔다.

**Windows**
1. `Win + P` -> **확장**. 설정 > 디스플레이 > **식별**로 번호를 보고 프로젝터마다 어느 면인지 적는다.
2. 프로젝터마다 해상도는 프로젝터 기본 해상도, 배율 **100%**. 노트북 화면을 **주 모니터**로 둔다.
3. **Parsec 가상 디스플레이를 끈다** (장치 관리자 > 디스플레이 어댑터 > Parsec Virtual Display Adapter > 사용 안 함). 화면 한 칸을 차지하고 번호를 꼬이게 한다.
4. 전원 설정에서 화면 끄기와 절전을 **안 함**.
5. 천장 설치/후면 투사 반전과 사다리꼴 보정은 프로젝터 메뉴에서 먼저 맞춘다.

**설치** (장면 설치 3-1 뒤에, Textport 한 줄)
```python
exec(open(project.folder + '/Scripts/td/output/setup.py', encoding='utf-8').read())
```

| 노드 | 역할 |
| --- | --- |
| `monitors` (Monitors DAT) | 연결된 화면 목록 |
| `win_front`, `win_side`, `win_floor` (Window COMP) | `front_out`, `side_out`, `floor_out`을 지정 화면에 전체 화면으로. 기준 = Specify Display(화면 번호로 지정), 꽉 채움, 테두리 없음, 항상 위, 커서 숨김, 화면 절전 막기, Esc로 안 닫힘(Shift+Esc는 닫힘) |
| `out_ctl` (Text DAT) | 창 관리 함수 (아래) |
| `out_start` (Execute DAT, Start) | TD를 켜면 약 2초 뒤 창 자동 열기. 보정 모드로 저장됐어도 `floor_out`으로 되돌림 (`out_ctl`의 `AUTO_OPEN = False`로 끔) |

설치 스크립트는 창을 열지 않는다. 화면 번호는 처음 만들 때만 1, 2, 3으로 넣고, 다시 실행해도 바꾸지 않는다.

**사용** (Textport, 한 줄씩)
```python
m = op('/project1/out_ctl').module
m.monitors()                          # 화면 번호, 해상도, 위치, 주 모니터 여부
m.assign(front=1, side=2, floor=3)    # 위 목록의 번호로 면 지정
m.open_all()                          # 창 열기
m.close_all()                         # 창 닫기
m.calib(True)                         # 바닥 보정: win_floor에 lidar/out(발 원) 출력
m.calib(False)                        # 보정 끝: win_floor에 floor_out
m.status()                            # 지금 상태
```
- `open_all()`은 연결되지 않은 화면, **주 모니터(노트북 화면)**, 다른 면과 겹친 화면이면 그 창을 열지 않고 이유를 출력한다 (노트북 화면을 전체 화면으로 덮지 않게). 노트북 화면 하나로 시험할 때만 `m.open_all(force=True)`.
- 화면 번호(Windows 식별 번호와 다를 수 있음)는 `monitors()`의 해상도와 위치로 맞춘다. 맞춘 뒤 `Ctrl+S`.
- 출력은 1280x720(16:9)이고 창에 맞춰 늘어난다. 프로젝터가 16:10(1280x800 등)이면 위아래로 조금 늘어난다.
- 3개 창을 연 상태에서 FPS를 다시 잰다 (전시 중 실제 부담).
- TD 화면 번호는 **0부터** 센다 (노트북 0, 프로젝터 1, 2, ...). 없는 면은 목록에 없는 번호(예: `floor=9`)로 두면 건너뛴다.
- **Windows에서 해상도, 주사율, 화면 배치를 바꾸거나 프로젝터를 새로 연결하면 TD를 다시 켠다.** 켜 둔 채로 바꾸면 창이 노트북 화면 왼쪽 위에 아주 작게(159x27) 열려 프로젝터에는 바탕화면만 보인다 (2026-12-13 현장).
- 프로젝터는 Windows에서 1920x1080 **60Hz**, 배율 100%. LG 초단초점은 처음 연결하면 4K 30Hz로 잡혔다.

**격자와 정면 비율 맞춤 (2026-12-13)** (Textport)
```python
exec(open(project.folder + '/Scripts/td/output/grid.py', encoding='utf-8').read())
grid()                     # 열린 창에 격자 (흰 테두리, 정사각 칸, 초록 정원, 빨간 십자). grid(False)로 끄기
exec(open(project.folder + '/Scripts/td/output/aspect.py', encoding='utf-8').read())
aspect('front', screen_w=1.6, screen_h=1.5, proj_w=2.66, offset_x=0)   # 정면: 투사 2.66m 중 스크린 1.6 x 1.5m 칸에만 영상, 양옆 검정
aspect_off('front')        # 원래대로
```
- `aspect`는 `front_comp -> front_map(GLSL) -> front_out`으로 끼운다. 창과 격자는 계속 `front_out`을 보며, 값은 `front_map`에 저장된다 (`Ctrl+S`).
- 비율 맞춤한 면에서 `grid()`는 스크린 칸 안에만 격자를 넣는다. 흰 테두리가 스크린 끝에 맞도록 `proj_w`(넓으면 크게), `offset_x`(오른쪽 +)를 고치고 `grid(faces='front')`를 다시 한다.
- 격자를 켠 채로 저장하지 않는다 (`grid(False)` 뒤 `Ctrl+S`).
- 다시 실행하면 넣지 않은 값은 지난번 값(`front_map`에 저장)을 쓴다. 바꿀 값만 넣는다.
- 정면 스크린은 1.6 x 1.5m (2026-12-13 현장 확인). 거실 정면 영상(1080x1080, 1:1)은 칸(약 16:15)을 채우느라 위아래가 약 3% 잘린다. 잘림 없이 하려면 그림을 16:15(768x720)로 받는다.
- 측면은 2.66 x 1.5m(16:9) 전체를 쓰므로 비율 맞춤이 필요 없다.
- 바닥: `aspect('floor', screen_w=2.3, screen_h=2.3, proj_w=3.68, proj_h=2.3)`로 16:10 프로젝터(PT-VMZ61, Windows 1920x1200) 가운데 정사각 칸에 바닥 영상(1:1)을 넣을 수 있다. 배경(`bg_floor -> floor_map -> floor_comp` 입력 1)만 바꾸므로 물결과 라이다 좌표는 그대로. 2026-12-13 현장에서 시험 후 `aspect_off('floor')`로 되돌림 (사용 여부 미정). 켜면 존(발판)이 칸 안(u 약 0.19~0.81)에 있어야 한다.

> 파라미터 이름은 이 노트북의 TD 2025.33550 설치 폴더(`bin/Lib/tdi/ops/comps/windowCOMP.py`)에서 확인했다. 메뉴 값(Specify Display, 꽉 채움, 커서 숨김)은 이름으로 찾아 넣고, 못 찾으면 "확인 필요"에 메뉴 목록을 출력한다. TD 설치 확인(2026-12-12, 노트북 화면만 연결): 위치 기준 메뉴는 primarydisplay / specifydisplay / alldisplays. 실제 프로젝터로는 아직 미확인.

## 4. 끊김 폴백 (`/bridge/status`)

`bridge_status/ok`가 0이면 라이다 입력을 믿을 수 없다. B안에서는 해적 장면이 웹캠으로 계속 돌아가므로,
**라이다 쪽 연출만** 안전한 상태로 돌리면 된다.

| 상황 | TD 동작 (권장) |
| --- | --- |
| `ok` = 1 | 정상: 발 표시, 발판 이벤트 처리 |
| `ok` = 0 (센서 끊김/브릿지 죽음) | 발 표시 숨김(발 테이블 비우기) + 라이다 연출을 **대기/자동 재생 루프**로 전환 |
| 다시 `ok` = 1 | 자동으로 정상 모드 복귀 (브릿지는 스스로 재연결함) |

`ok` 0→1/1→0 변화는 CHOP Execute로 잡아서 연출 전환 스위치(Switch TOP의 Index)를 바꾸면 된다.
이 스위치는 `pirate_switch`와 **별개의 새 노드**로 만든다.

---

## 5. 웹캠 네트워크와 병합할 때 주의

### 5-1. 병합 전에 고칠 것 (웹캠 쪽, 라이다와 무관)
`count_event` 스크립트가 찾는 노드 이름이 현재 네트워크 이름과 다르다. `play()`는 이름이 없으면 **오류 없이 넘어가서** 클립이 처음부터 재생되지 않을 수 있다.

| 스크립트가 찾는 이름 | 실제 노드 이름 |
| --- | --- |
| `pirate_idle` | `pirate_idle1` |
| `pirate_hit1` | `pirate_hit2` |
| `pirate_hit2` | `pirate_hit3` |
| `pirate_fall` | `pirate_fall4` |
| `mom_voice` | (확인 필요) |

노란 경고(⚠)가 있는 `pirate_*` 노드는 무비 파일 경로가 깨졌을 수 있으니 Info 팝업으로 확인한다.
웹캠 담당자의 원본에서는 이름이 맞았을 가능성이 크니, 이 PC에서 이름이 바뀐 것인지 먼저 확인한다.
(MediaPipe 노드의 빨간 X는 플러그인/모델 경로가 이 PC에 없는 경우가 많다.)

### 5-2. 병합 원칙
- 웹캠 네트워크는 **그대로 두고** 라이다 컨테이너(`lidar`)를 따로 추가한다. `.toe`를 갈아 끼우지 말고, 라이다 컨테이너는 `.tox`로 저장해서 가져오면 병합이 쉽다.
- **출력은 면마다 따로 나간다** (바닥 = 라이다 물결 `lidar` 컨테이너의 `out`, 측면 = 해적 웹캠 장면). 한 영상으로 합성(Composite/Switch)하지 않으므로 두 장면이 서로의 화면을 가리거나 바꾸지 않는다.
  라이다의 끊김 폴백(`bridge_status/ok` = 0이면 대기/자동 재생, 4장)도 **바닥면에만** 영향을 준다. 장면 전환의 소유자는 면별로 따로 정하면 되고, 정면 면의 내용을 누가 맡는지는 팀에서 확인한다.
- 한 PC의 TD 프로젝트 하나가 여러 출력(Window COMP 3개 이상)을 낸다. TD 프로젝트는 하나만 열어 둔다. 웹캠 Spout 입력과 라이다 OSC는 서로 독립이다.

**병합 순서** (웹캠 `.toe`를 기준으로 열고 라이다를 `.tox`로 가져온다)

0. **백업**: 웹캠 `.toe`와 라이다 `.toe`를 각각 복사해 둔다 (예: `webcam_original.toe`). 문제가 생기면 여기로 돌아간다.
1. **라이다 `.tox` 내보내기**: 라이다 `.toe`에서 `/project1/lidar`를 우클릭, Save Component .tox로 `lidar.tox` 저장.
   컨테이너 안에 `oscin1`, `feet`, `zone_evt`, `ripples`, `ripple_img`, `render1` 등 라이다 노드가 모두 들어 있어야 한다.
2. **웹캠 파일 먼저 정리** (라이다를 넣기 전에): 5-1의 노란 경고/빨간 X와 `count_event` 이름 불일치를 고치고,
   웹캠 단독으로 스윙 -> 횟수 -> 해적 클립이 처음부터 재생되는지 눈으로 확인한다 (`play()`는 이름이 없으면 오류 없이 넘어감).
   스크립트를 고칠지 노드 이름을 고칠지는 웹캠 담당자와 정한다. 이때 웹캠 단독 FPS(5-3의 A)도 기록한다.
3. **`.tox` 가져오기**: 웹캠 `.toe`의 `/project1`에 `lidar.tox`를 끌어다 놓는다.
   컨테이너 이름이 `lidar`, 위치가 `/project1/lidar`인지 확인한다 (라이다 코드가 이 절대 경로를 씀). 웹캠 쪽에 `lidar` 이름이 이미 있으면 웹캠 쪽을 바꾼다.
4. **병합 직후 확인**

   | 항목 | 확인 | 문제일 때 |
   | --- | --- | --- |
   | 포트 충돌 | 웹캠 쪽 OSC In/UDP In 노드를 모두 열어 포트가 7000이 아닌지 | 한쪽을 다른 포트로 옮기고 송신 쪽도 맞춤 |
   | 경고/빨간 X | 새로 생긴 것이 없는지 | 라이다 쪽이면 노드 경로, 웹캠 쪽이면 2번 |
   | 이름 충돌 | 웹캠의 `out`, `oscin1` 등과 겹치지 않는지 | 라이다는 컨테이너 안이라 대부분 안전, 겹치면 웹캠 쪽을 바꿈 |
   | Window COMP | 면(바닥/측면/정면)마다 하나씩이고 같은 면에 두 개가 겹치지 않는지 | 출력 창은 `win_front`, `win_side`, `win_floor` 3개만 (3-2) |

5. **라이다 동작 확인 (fake_sender)**: `python fake_sender.py`로 `walk`(발 원이 걷는지), `z 0`(물결이 뜨는지), `s 0`/`s 1`(`bridge_status/ok`가 바뀌는지)을 확인한다.
   단독으로 통과한 1~5단계와 R1~R6을 병합된 파일에서 다시 보는 것이며, 하나라도 안 되면 경로나 이름이 틀어진 것이다.
6. **웹캠 해적 장면 확인**: 스윙 -> 횟수 -> 해적 재생이 병합 전과 똑같은지 본다 (6장 체크리스트 항목).
7. **면별 출력 연결**: 2026-12-12부터 3-2의 출력 설치 스크립트로 한다 (`front_out` -> 정면, `side_out` -> 측면, `floor_out` -> 바닥).
   예전 구성(라이다 `out` -> 바닥, 해적 웹캠 장면 -> 측면)은 쓰지 않는다. 라이다 `out`은 바닥 보정 때만 `calib(True)`로 띄운다.
   출력 해상도는 1280x720 (Non-Commercial은 1280x1280 제한).
8. **FPS 측정**: 5-3의 표(C1~C3)대로 잰다.
9. **저장**: 병합된 `.toe`는 날짜가 든 이름으로 따로 저장한다 (예: `merged_1207.toe`). `.toe`는 바이너리라 git에서 충돌을 합칠 수 없으므로 관리 위치와 담당을 정한다.

**막히기 쉬운 곳**: 라이다는 되는데 해적이 안 됨 -> 2번 이름 불일치. `.tox`를 넣었는데 OSC가 안 들어옴 -> 웹캠 쪽이 7000 점유.
`op('/project1/lidar/...')` 오류 -> 컨테이너 이름이나 위치가 달라짐.

### 5-3. 병합 후 FPS 확인

원칙: **단독 기준값 2개를 먼저 재고, 합친 뒤 같은 조건으로 재서 비교**한다. 합쳤을 때만 떨어지면 원인이 합친 쪽에 있다.

**도구**: 창 오른쪽 아래 FPS 표시(빠른 확인), Perform CHOP(fps와 프레임 쿡 시간 채널. 이름은 TD 버전별로 직접 확인, Trail CHOP으로 추이 보기),
Dialogs > Performance Monitor(어느 노드가 시간을 쓰는지 순위). Project Settings의 FPS 목표 60, Realtime 켜짐.

**병합 직후 먼저 확인** (측정 전에 해결, 오류 상태에서는 쿡 시간이 왜곡됨)
- 웹캠 파일의 OSC In/UDP In 노드가 7000번을 쓰지 않는지 (포트 충돌)
- 라이다 컨테이너 이름과 위치를 유지했는지 (코드가 `/project1/lidar/...` 절대 경로를 씀)
- 노란 경고, 빨간 X가 없는지
- Window COMP가 면마다 하나씩인지

**측정** (각 5분, 같은 조건)

| 측정 | 조건 | 결과 (fps 평균 / 최저) |
| --- | --- | --- |
| A. 웹캠 `.toe` 단독 | 사람이 카메라 앞에서 스윙 (MediaPipe 동작) | 60 (2026-12-07, 사용자 측정) |
| B. 라이다 단독 | `fake_sender`로 걷기, 물결 6개 동시 | 60 (2026-12-06 측정) |
| C1. 병합, 웹캠만 | 라이다 입력 없음, 스윙 | 60 (2026-12-07, 사용자 측정) |
| C2. 병합, 최악 조건 | 스윙 + `z 0`~`z 3` 연타로 물결 6개 동시 + `walk` | 60 (2026-12-07, 사용자 측정) |
| C3. 병합, 실센서 | `python main.py`로 실제 발걸음 | 59~60 (2026-12-07, 사용자 측정, 임시 보정) |

표의 값은 사용자가 알려 준 대략값(평균 또는 눈으로 본 값)이고 정확한 평균/최저는 기록하지 않았다. 측정 때 **열려 있던 창이 몇 개였는지**(3면 출력을 모두 켠 상태였는지)는
확인되지 않았으므로, 3면 출력을 모두 연결한 뒤에 한 번 더 잰다 (6장 체크리스트).

**판정(제안)**: 60 유지면 통과. 평균 30 이상에 가끔만 떨어지면 육안으로 끊겨 보이는지 확인해 허용 여부 결정. 평균 30 미만이거나 최저 10 이하면 개선 필요. 전시 요구 사양이 따로 있으면 그쪽을 따른다.

**떨어졌을 때 줄일 곳** (효과 큰 순): ① 웹캠 입력 해상도나 MediaPipe 추론 빈도 ② 렌더 출력 해상도(1280x720에서 낮춤) ③ `ripple_img` 해상도(640x360에서 480x270), `MAX_RIPPLES`(6에서 4) ④ Performance Monitor 상위 노드 중 라이다 쪽이 아닌 것부터

---

## 6. 체크리스트

`fake_sender.py`만으로 확인한 항목 (2026-12-06, TD에서 직접 확인):

- [x] OSC가 포트 7000으로 TD에 도착한다 (1단계)
- [x] `fake_sender.py --demo` 실행 시 `feet` 테이블에 행이 생기고, 발이 사라지면 행이 지워진다 (2단계)
- [x] 발 원이 화면에서 지그재그로 걸어가고, 걷기가 끝나면 사라진다 (모서리에 원이 남지 않음) (3단계)
- [x] 존 0~3을 밟을 때마다 콘솔에 `발판 밟음: zone N`이 한 번씩 찍히고 `n`이 1씩 오른다 (4단계)
- [x] 송신기에서 `s 0` → `bridge_status/ok`가 0, `s 1` → 1 (5단계)
- [x] 송신기를 끄면 2초 뒤 `ok`가 0이 된다 (5단계)
- [x] 네 모서리 확인: `f 0 0.1 0.1`, `f 0 0.9 0.1`, `f 0 0.9 0.9`, `f 0 0.1 0.9`가 화면 모서리에서 10% 안쪽에 대칭으로 뜬다 (사용자 확인)

병합 후 확인 (2026-12-07, 사용자 확인):

- [x] 병합 전 웹캠 파일 정리와 웹캠 단독 동작 확인, 백업 (5-2의 0~2번)
- [x] 병합 직후: OSC 포트 7000은 `lidar/oscin1`만 사용, 라이다 노드 경로 모두 정상, `lidar` 아래 경고 없음 (5-2의 4번)
  - 병합 직후 조회에서는 웹캠 쪽 경고가 있었음: `null7`/`cache1`(입력 없음), MediaPipe 내부 render의 Non-Commercial 해상도 제한, OpenPose `Text Offset` export
  - 이후 **웹캠 쪽 경고는 해결해서 없앴다고 사용자가 알려 줌** (2026-12-07, 어떻게 고쳤는지와 재조회 결과는 기록하지 않음)
- [x] 병합된 파일에서 라이다 동작 확인 (`fake_sender`로 `walk`, `z 0`, `s 0`/`s 1`) (5-2의 5번)
- [x] 웹캠 쪽 해적 장면(`count_event`)이 라이다 컨테이너 추가 후에도 그대로 동작한다 (5-2의 6번)
- [x] FPS 기준값: 웹캠 단독(A) 60, 라이다 단독(B) 60
- [x] 병합 후 FPS: C1 60 / C2(물결 6개 최악 조건) 60 / C3(실센서) 59~60 (5-3)

아직 안 한 항목:

- [ ] **3면 출력 연결**: `front_out` -> 정면, `side_out` -> 측면, `floor_out` -> 바닥 (3-2의 출력 설치 스크립트, `out_ctl.assign`/`open_all`)
- [ ] 충전 통과(PD) USB-C 허브로 프로젝터 1대 + 충전, TD를 켠 채 1시간 이상 배터리가 줄지 않는지
- [ ] 3면 출력을 모두 켠 상태에서 FPS 재측정 (지금까지 값은 열린 창 수가 확인되지 않음)
- [ ] OpenPose `window_interface` 2개가 `winopen = True`인 점을 웹캠 담당자와 확인 (전시 때 별도 창이 뜨는지)
- [ ] 실제 라이다로 `main.py`를 켜서 같은 결과가 나온다 (현장에서 배경 학습·4점 보정을 다시 한 뒤. C3는 임시 보정 상태에서 측정함)

## 7. 막히면 확인할 것

| 증상 | 확인 |
| --- | --- |
| `feet`에 아무것도 안 들어옴 | OSC In DAT 포트 7000, `Active`, 송신기 실행 여부, 다른 프로그램이 7000을 점유 중인지 |
| 값은 오는데 화면에 안 보임 | Camera 설정(Ortho Width 1, 이동값), 원 크기, Render TOP 해상도 |
| 발이 화면에서 거꾸로 움직임 | v 방향 확인: 이 시스템은 +v가 위쪽 |
| 위치가 어긋남 | 4점 보정 시 마커 위치와 `targets`가 투사 화면과 일치하는지, 투사 비율(16:9) 보정을 넣었는지 |
| 값이 0~1이 아니라 수백~수천 | `calibration.json`이 없어서 센서 mm가 나가는 상태 (브릿지 시작 시 경고가 뜸) |
