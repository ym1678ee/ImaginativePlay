# TouchDesigner 수신부 가이드 (라이다 → TD, B안)

대상: TD를 만지는 사람 (병합 담당).
전제: **B안** — 해적 장면은 웹캠(`swing_out` → `count_event` → `pirate_switch`)이 계속 구동하고,
라이다는 **별도 장면**(발 위치 표시, 발판 이벤트)만 구동한다. 라이다는 `pirate_switch`/`count_event`를 건드리지 않는다.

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
| `/step/zone` | `zone_id(int)` | 이벤트 1회 | 해당 발판 밟음 |
| `/trigger/pirate` | `1` | 이벤트 1회 | **B안에서는 사용하지 않음** (`zones.pirate_zone`을 null로 두면 아예 안 나감) |
| `/bridge/status` | `0` 또는 `1` | 0.5초마다 | 브릿지 상태 |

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
 ├─ feet            Table DAT    (헤더 id,u,v,seen)
 ├─ feet_chop       DAT to CHOP  (feet → 채널)
 ├─ zone_evt        Constant CHOP (zone, n)
 ├─ bridge_status   Constant CHOP (ok, seen)
 ├─ watchdog        Execute DAT  (발 만료 + 상태 감시)
 ├─ scene...        Geometry/Render 등 발 표시
 └─ out             Null TOP     (최종 출력)
```

### 2-1. OSC 수신 (`oscin`)
1. **OSC In DAT** 생성. `Network Port` = `7000`, `Local Address`는 비워 둔다 (또는 `127.0.0.1`).
2. `Active`가 켜져 있는지 확인.
3. 콜백 DAT(`oscin_callbacks`)의 내용을 아래로 교체한다.

```python
# oscin_callbacks: 라이다 브릿지 OSC 수신
def onReceiveOSC(dat, rowIndex, message, bytes, timeStamp, address, args, peer):
    now = absTime.seconds
    if address == '/foot/pos' and len(args) >= 3:
        feet = op('feet')
        tid = str(int(args[0]))
        row = feet.row(tid)                       # 첫 열(id)로 찾기
        vals = [tid, float(args[1]), float(args[2]), now]
        if row is None:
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
- **`feet`**: Table DAT. 첫 행에 `id  u  v  seen`을 넣는다 (헤더 행).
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
        if now - float(feet[r, 'seen']) > FOOT_TIMEOUT:
            feet.deleteRow(r)
    s = op('bridge_status')
    if now - s.par.value1.eval() > STATUS_TIMEOUT:
        s.par.value0 = 0                              # 메시지 자체가 없음 = 브릿지 다운
    return
```

이렇게 하면 `bridge_status/ok`는 **센서 끊김(0 수신)**과 **브릿지 프로세스 죽음(수신 없음)**을 둘 다 0으로 보여 준다.

### 2-4. 발 위치 보기 (최소 구성)
1. **DAT to CHOP** `feet_chop`: Input=`feet`, `First Row is`=Names, `Output`=Channel per Column. 채널 `u`, `v`(, `id`, `seen`)가 발 개수만큼의 샘플로 나온다.
2. **Geometry COMP**에 Circle SOP(또는 Rectangle)를 넣고 **Instancing 켜기**:
   - `Instance CHOP`=`feet_chop`, `Translate X`=`u`, `Translate Y`=`v`
3. **Camera COMP**: Projection=Orthographic, `Ortho Width`=`1`, `Translate X`=`0.5`.
4. **Render TOP** 해상도는 투사 비율(16:9)에 맞춘다. **TD Non-Commercial은 해상도가 1280×1280으로 제한되므로 1280×720을 쓴다** (LIDAR.md 7장, 라이선스 수치는 공식 사이트로 재확인 필요). 해상도는 보정에 영향이 없다 — 좌표가 0~1 비율이기 때문이다.
5. **세로 비율 보정**: `u`는 화면 가로, `v`는 화면 세로에 대응한다. 투사가 16:9라면 세로 길이가 `9/16=0.5625`이므로
   - Instance `Translate Y`에 `v * 0.5625`를 쓰고(Math CHOP로 곱하거나 파라미터 표현식), Camera `Translate Y`=`0.5 * 0.5625`로 둔다.
6. 원 크기는 `Scale`로 조절한다 (발 지름 약 0.03 정도에서 시작).

> 이 보정은 4점 보정 때 "투사 화면의 `0.1/0.9` 네 모서리에 마커를 놓았다"는 전제와 맞아야 한다. 마커를 놓은 방식이 다르면 알려 달라 — `calibration.targets`를 바꾸면 된다.

---

## 3. 발판 이벤트 쓰기 (`/step/zone`)

`zone_evt/n`이 1씩 올라갈 때가 이벤트다. **CHOP Execute DAT**를 만들어 `zone_evt`를 감시한다
(`CHOPs`=`zone_evt`, `Channel`=`n`, `Value Change` 켜기).

```python
def onValueChange(channel, sampleIndex, val, prev):
    zone = int(op('zone_evt')['zone'])
    print('발판 밟음:', zone)
    # TODO: 여기서 해당 발판의 연출(소리, 파티클, 장면 전환 등)을 실행
    return
```

초기 테스트는 `print`만으로 충분하다. 연출은 팀이 정하는 대로 이 함수에서 분기한다.

---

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
- 최종 출력(`wall_out`)에 라이다 장면을 합성하는 방법(레이어로 위에 얹기 / Switch로 교대)은 연출 결정이다. **누가 장면 전환을 맡는지(상태 머신 소유자)를 한 명으로 정해야 한다.**
- 한 PC에서 한 출력(TD)으로 가는 구조이므로 TD 프로젝트는 하나만 열어 둔다. 웹캠 Spout 입력과 라이다 OSC는 서로 독립이다.

---

## 6. 체크리스트

- [ ] `fake_sender.py --demo` 실행 시 `feet` 테이블에 행이 생기고, 발이 사라지면 행이 지워진다
- [ ] 발 원이 화면에서 지그재그로 걸어간다 (위로 갈수록 v 증가)
- [ ] 존 0~3을 밟을 때마다 콘솔에 `발판 밟음: N`이 한 번씩 찍힌다
- [ ] 송신기에서 `s 0` → `bridge_status/ok`가 0, `s 1` → 1
- [ ] 송신기를 끄면 2초 뒤 `ok`가 0이 된다
- [ ] 웹캠 쪽 해적 장면(`count_event`)이 라이다 컨테이너 추가 후에도 그대로 동작한다
- [ ] 실제 라이다로 `main.py`를 켜서 같은 결과가 나온다 (현장에서 배경 학습·4점 보정을 다시 한 뒤)

## 7. 막히면 확인할 것

| 증상 | 확인 |
| --- | --- |
| `feet`에 아무것도 안 들어옴 | OSC In DAT 포트 7000, `Active`, 송신기 실행 여부, 다른 프로그램이 7000을 점유 중인지 |
| 값은 오는데 화면에 안 보임 | Camera 설정(Ortho Width 1, 이동값), 원 크기, Render TOP 해상도 |
| 발이 화면에서 거꾸로 움직임 | v 방향 확인: 이 시스템은 +v가 위쪽 |
| 위치가 어긋남 | 4점 보정 시 마커 위치와 `targets`가 투사 화면과 일치하는지, 투사 비율(16:9) 보정을 넣었는지 |
| 값이 0~1이 아니라 수백~수천 | `calibration.json`이 없어서 센서 mm가 나가는 상태 (브릿지 시작 시 경고가 뜸) |
