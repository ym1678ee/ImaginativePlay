# 물결 이펙트 가이드 (존 중심에서 퍼지는 물결, TD)

대상: TD를 만지는 사람. 전제: [TD_RECEIVER.md](TD_RECEIVER.md)의 1~5단계가 이미 동작한다 (OSC 수신, `feet`, `zone_evt`, `watchdog`, 발 원).
범위: 발판(존)을 밟으면 **그 존의 중심에서** 동심원이 퍼진다. 필수 범위(LIDAR.md 1장)이며, 지금은 임시 비주얼이고 크레파스 스타일은 나중에 교체한다.

> **검증 상태 (2026-12-06)**: 2장의 구성과 3장의 R1~R6를 TD에서 `fake_sender.py`로 직접 따라 해서 모두 통과했다
> (물결 시작, 네 모서리의 위아래·좌우 방향, 연속 이벤트, 걷기, 연타 상한, 빈 화면). FPS는 60 유지.
> 물결을 그리는 파이썬 함수(`Scripts/td/ripple_img.py`의 `render_ripples`)는 TD 밖에서도 테스트했다 (위치·방향·대칭, 수명, 성능).
> 2026-12-07 추가: 웹캠 `.toe`와 병합한 뒤에도 FPS 60 (실센서 59~60, 사용자 측정). 투사는 정면/바닥/측면 3면이고 물결은 바닥면, 해적 웹캠은 측면이라 두 장면을 합성하지 않는다.
> 아직 확인하지 않은 것: 3면 출력을 모두 켠 상태의 FPS, 실제 바닥 투사에서의 보정 + 물결 위치.
> 확인한 TD는 최신 버전이라 파라미터 이름이 예전 문서와 다르다 (예: Composite TOP의 `Operation`, Script TOP의 해상도는 자동).

---

## 0. 바뀐 것 (브릿지 쪽, 이미 반영됨)

`/step/zone`에 **존 중심의 투사 좌표**가 붙었다.

| 메시지 | 이전 | 지금 |
| --- | --- | --- |
| `/step/zone` | `zone_id` | `zone_id u v` (보정 파일이 있을 때). 보정이 없으면 `zone_id`만 |

- 앞의 `zone_id`는 그대로라서 기존 수신부(`zone_handler`)는 영향이 없다.
- 존 위치를 TD에 따로 적어 둘 필요가 없다. **현장에서 재보정하면 존 중심도 자동으로 따라온다.**
- `u`, `v`는 `/foot/pos`와 같은 좌표계다 (0~1, 원점 왼쪽 아래, +v 위쪽).
- 브릿지가 시작할 때 `존 N 중심 -> 투사 좌표 (u, v)`를 출력하고, 0~1 밖이면 `!! 화면 밖`이라고 경고한다. **경고가 뜨면 물결이 안 보인다.**
  (지금 `calibration.json`은 연습용이라 경고가 뜬다. 투사 환경에서 다시 보정하면 해결된다.)
- 테스트 송신기: `z 2` (기본 중심), `z 3 0.15 0.85` (직접 지정). `--demo`/`walk`는 존마다 기본 중심을 보낸다.

## 1. 구조

```
OSC /step/zone zone u v
   └→ oscin 콜백 ──→ ripples (Table DAT: zone,u,y,t0 한 행 = 물결 1개)
                          └→ ripple_img (Script TOP, 640x360) ─┐
                               watchdog가 매 프레임 다시 그림 + 오래된 행 삭제   ├→ scene (Composite, Add) → out (Null TOP)
                          render1 (발 원, 3단계) ─────────────────────────────┘
```

존 이벤트마다 **행을 하나씩 쌓으므로** 같은 프레임에 이벤트가 여러 개 와도 물결이 빠지지 않는다 (TD_RECEIVER.md 3장의 "알려진 한계"가 물결에는 해당 없다).

---

## 2. 만들기

### 2-1. `ripples` 테이블
1. `lidar` 안에 **Table DAT**를 만들고 이름을 `ripples`로 바꾼다.
2. Textport(`Alt+T`)에서 한 번만 (경로는 본인 것으로):

```python
op('/project1/lidar/ripples').clear(); op('/project1/lidar/ripples').appendRow(['zone','u','y','t0'])
```

0행이 헤더 `zone u y t0`여야 한다 (`feet`와 같은 이유로 `clear()`를 먼저).

### 2-2. OSC 콜백 교체 (`oscin_callbacks`)
`/step/zone` 쪽에 물결 행 추가가 들어간다. 전체를 아래로 교체한다 (`/foot/pos`, `/bridge/status`는 기존과 같다).

```python
ASPECT = 9 / 16          # 투사 화면 세로/가로 (16:9). ripple_img.py의 ASPECT와 같아야 한다
MAX_RIPPLES = 6          # 동시에 유지할 최대 물결 수 (넘으면 가장 오래된 것부터 버림)

def onReceiveOSC(dat, rowIndex, message, bytes, timeStamp, address, args, peer):
    now = absTime.seconds
    if address == '/foot/pos' and len(args) >= 3:
        feet = op('feet')
        tid = str(int(args[0]))
        u, v = float(args[1]), float(args[2])
        vals = [tid, u, v, now, v * ASPECT]
        if feet.row(tid) is None:
            feet.appendRow(vals)
        else:
            feet.replaceRow(tid, vals)
    elif address == '/step/zone' and len(args) >= 1:
        c = op('zone_evt')
        c.par.value0 = int(args[0])
        c.par.value1 = c.par.value1.eval() + 1
        if len(args) >= 3:                               # 존 중심 (u, v)가 있을 때만 물결
            rip = op('ripples')
            rip.appendRow([int(args[0]), float(args[1]), float(args[2]) * ASPECT, now])
            while rip.numRows > MAX_RIPPLES + 1:         # 0행은 헤더
                rip.deleteRow(1)
    elif address == '/bridge/status' and len(args) >= 1:
        s = op('bridge_status')
        s.par.value0 = int(args[0])
        s.par.value1 = now
    return
```

### 2-3. `ripple_img` (Script TOP)
1. `lidar` 안에 **Script TOP**를 만들고 이름을 `ripple_img`로 바꾼다.
2. 노드를 더블클릭하면 열리는 콜백 DAT(`ripple_img_callbacks`)의 **내용 전체를** [Scripts/td/ripple_img.py](Scripts/td/ripple_img.py) 내용으로 교체한다 (파일을 열어 전체 복사).
3. **해상도는 직접 지정하지 않는다.** 이 TD 버전의 Script TOP는 `Resolution`이 회색(비활성)이고 `Output Resolution` 줄도 없다. 코드가 넘기는 배열 크기를 따라가므로,
   2-4에서 `watchdog`가 처음 그린 뒤에 `256 x 256`에서 **`640 x 360`으로 자동으로 바뀐다** (확인됨). 그 전에는 `256`으로 보여도 정상이다.
4. 노드 뷰어는 점무늬(투명 배경)여야 한다. 이 시점엔 아직 물결이 없다. (2-4 후에 `z 0`을 보내면 링이 보인다.)

> `numpy`는 TD에 들어 있다. `copyNumpyArray`가 없다는 오류가 나면 TD 버전을 알려 달라.

### 2-4. `watchdog` 교체 (물결 정리 + 매 프레임 다시 그리기)
Script TOP는 입력이 안 바뀌면 다시 계산하지 않는다. 물결은 시간에 따라 변하므로 `watchdog`가 매 프레임 `cook(force=True)`를 호출한다.
`watchdog` 전체를 아래로 교체한다.

```python
FOOT_TIMEOUT = 0.5      # 이 시간 이상 갱신이 없으면 발 제거(초)
STATUS_TIMEOUT = 2.0    # 이 시간 이상 상태 메시지가 없으면 브릿지 죽음으로 간주(초)
RIPPLE_LIFE = 2.6       # ripple_img.py의 TOTAL_LIFE(2.5)보다 크게

def onFrameStart(frame):
    now = absTime.seconds
    feet = op('feet')
    for r in range(feet.numRows - 1, 0, -1):          # 0행은 헤더
        try:
            stale = now - float(feet[r, 'seen']) > FOOT_TIMEOUT
        except (TypeError, ValueError):
            stale = True
        if stale:
            feet.deleteRow(r)
    op('geo1').render = feet.numRows > 1              # 발이 없으면 렌더 끔

    rip = op('ripples')
    for r in range(rip.numRows - 1, 0, -1):
        try:
            old = now - float(rip[r, 't0']) > RIPPLE_LIFE
        except (TypeError, ValueError):
            old = True
        if old:
            rip.deleteRow(r)
    op('ripple_img').cook(force=True)                 # 물결은 매 프레임 다시 그림

    s = op('bridge_status')
    if now - s.par.value1.eval() > STATUS_TIMEOUT:
        s.par.value0 = 0
    return
```

### 2-5. 합성 (`scene`)
1. **Composite TOP** `scene`: 입력 1 = `ripple_img`, 입력 2 = `render1`. `Operation`=**Add** (검은 배경이라 더하면 겹쳐 보인다). 이 TD 버전의 파라미터 이름은 `Operand`가 아니라 `Operation`이고 기본값이 `Multiply`다. `Multiply`로 두면 검은 배경과 곱해져 아무것도 안 보인다.
2. **Null TOP** `out`: 입력 = `scene`.
3. 지금부터 `out`이 라이다 쪽 최종 화면이다.

> `out`은 **바닥면 프로젝터** 전용 출력이다. 해적 웹캠 장면은 측면에 따로 나가므로 서로 합성하지 않는다 (TD_RECEIVER.md 맨 위 투사 구조).

---

## 3. 검증 (단계별, 라이다 없이)

송신기는 터미널에서 직접 실행한다: `cd Scripts\lidar_bridge` → `python fake_sender.py`.

| # | 입력 | 기대 결과 (`out` 뷰어) |
| --- | --- | --- |
| R1 | `z 0` | 화면 **왼쪽 아래 쪽(u 0.4, v 0.25)**에서 하늘색 동심원 3겹이 퍼지다가 약 2.5초에 사라진다. `ripples` 테이블에 행이 1개 생기고 사라진다 |
| R2 | `z 3 0.1 0.1` → `z 3 0.9 0.1` → `z 3 0.9 0.9` → `z 3 0.1 0.9` | 네 모서리 안쪽 10% 지점에서 차례로 시작. **왼쪽 아래는 화면 왼쪽 아래**여야 한다 (위아래가 뒤집히면 R-문제 표 참고) |
| R3 | `z 0` 직후 `z 1` (빠르게 연속) | **두 물결이 동시에** 보인다 (하나가 누락되지 않음) |
| R4 | `walk` | 발 원이 왼쪽에서 오른쪽으로 지그재그로 가며 존 0~3 위치에서 물결이 하나씩 시작한다. 발 원이 존 위치에 머물 때 물결도 같은 곳에서 시작 |
| R5 | `z 0`을 10번 연타 | 동시 물결은 최대 6개 (`ripples` 행 6개를 넘지 않음). 프레임이 심하게 안 떨어짐 |
| R6 | 아무것도 안 보냄 | 화면이 완전히 비고 `ripples`에 행이 없다 |

R2가 중요하다. 이 좌표가 실제 바닥에 투사될 때의 위치와 같으므로, 모서리 확인(TD_RECEIVER.md 6장)과 같은 기준이다.

### 성능 확인
- TD 하단 FPS가 60 근처인지 본다. `ripple_img`를 가운데 클릭하면 `CPU Cook ms`가 보인다.
- 오프라인 측정(이 PC): 물결 6개 동시에 프레임당 약 10~12ms, 보통(1~3개)은 약 2~6ms. TD 안에서는 웹캠 MediaPipe 등이 같이 돌아서 더 느릴 수 있다.
- 부담되면 `ripple_img.py`의 `W, H`를 `320, 180`으로 줄인다 (약 4배 빨라진다). 해상도는 크레파스 스타일이라 낮아도 괜찮다.

---

## 4. 모양 조절 (`Scripts/td/ripple_img.py` 맨 위 값)

| 값 | 기본 | 효과 |
| --- | --- | --- |
| `SPEED` | 0.22 | 퍼지는 속도. 클수록 빨리, 멀리 퍼짐 (캔버스 가로 길이/초) |
| `LIFE` | 2.0 | 링 하나의 수명(초). 클수록 오래 남음 |
| `RING_W` | 0.012 | 링 두께. 크면 두껍고 부드러움 |
| `N_RINGS` | 3 | 동심원 개수 |
| `RING_DELAY` | 0.25 | 뒤따르는 링의 지연(초) |
| `COLOR` | (0.45, 0.85, 1.0) | RGB 색 |
| `W, H` | 640, 360 | 이펙트 해상도 (낮추면 빠름) |

`LIFE`, `RING_DELAY`, `N_RINGS`를 바꾸면 `TOTAL_LIFE`가 바뀐다. **`watchdog`의 `RIPPLE_LIFE`를 그보다 크게** 맞춘다 (작으면 링이 끝나기 전에 갑자기 사라짐).
`ASPECT`는 `oscin_callbacks`의 `ASPECT`와 같아야 한다 (16:9가 아니면 둘 다 바꾼다).

---

## 5. 문제 해결

| 증상 | 확인 |
| --- | --- |
| 물결이 아예 안 보임 | `ripples`에 행이 생기는지 (안 생기면 `/step/zone`에 `u v`가 안 오는 것: 송신기가 `z 0`처럼 위치를 보내는지, 브릿지가 보정 파일을 읽었는지). 행은 생기는데 안 보이면 `ripple_img` 뷰어, `scene`의 Operand |
| 행이 생겼다 바로 사라짐 | `watchdog`의 `RIPPLE_LIFE`가 너무 작음 |
| 물결이 움직이지 않고 한 장면에 멈춤 | `watchdog`가 `ripple_img`를 매 프레임 `cook(force=True)`하는지, `Active`/`Frame Start` |
| 위아래가 뒤집힘 (`z 3 0.1 0.1`이 왼쪽 위에 뜸) | Script TOP의 행 순서 문제. 알려 주세요. `ripple_img.py`에서 `img = img[::-1]`로 뒤집으면 된다 |
| 물결이 타원 | `ASPECT`(콜백)와 `ripple_img.py`의 `ASPECT` 불일치, 또는 `W:H`가 16:9가 아님 |
| 모서리 위치가 어긋남 | R2에서 `z 3 0.1 0.1`의 위치를 확인. 발 원(3단계)과 같은 지점에 떠야 함 |
| 프레임이 떨어짐 | 위 "성능 확인". 해상도를 줄이거나 `MAX_RIPPLES`를 4로 |
| 실제 센서에서는 물결이 안 보임 | 브릿지 시작 메시지에 `!! 화면 밖`이 있는지. 보정(투사 환경에서 다시)이나 존 좌표 확인 |
| `copyNumpyArray` 오류 | TD 버전 문의. 오류 문구를 그대로 |

---

## 6. 체크리스트

`fake_sender.py`만으로 확인한 항목 (2026-12-06, TD에서 직접 확인):

- [x] R1: `z 0` 한 번에 물결이 퍼지고 약 2.5초에 사라진다
- [x] R2: 네 모서리가 화면 모서리 안쪽 10%에서 위아래·좌우 맞게 시작한다 (발 원과 같은 위치)
- [x] R3: 연속 이벤트에서 물결이 동시에 보인다
- [x] R4: `walk`에서 발 원과 물결 시작 위치가 맞는다
- [x] R5: 연타해도 6개를 넘지 않고 FPS가 유지된다 (FPS 60)
- [x] R6: 빈 상태에서 화면이 비고 `ripples`가 비어 있다

아직 안 한 항목:

- [x] 웹캠(MediaPipe)을 같이 돌릴 때도 FPS가 유지된다 (2026-12-07 병합본 C1/C2 60, 실센서 C3 59~60)
- [ ] 3면 출력(바닥/측면/정면)을 모두 켠 상태에서도 FPS가 유지되는가
- [ ] 실제 라이다 + 바닥 투사 보정으로 같은 결과 (존 위치에서 물결이 바닥에 뜨는가)
