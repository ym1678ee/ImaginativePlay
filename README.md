# ImaginativePlay

어린 시절 상상놀이 한 장면을 체험하는 이머시브 미디어아트 작품입니다. 2026-12-14 예술공학부 이머시브 AI 전시에 사용했습니다.

관람객이 거실에 서 있으면 정면, 측면, 바닥 세 면이 모두 거실입니다. 바닥의 발판을 밟으면 세 면이 바다로 바뀌고, 바닥은 바다 조각이 발에 밀리며 일렁입니다. 마지막 발판(해적 발판)에 올라서면 정면에 해적이 나옵니다. 팔을 세 번 휘두르면 해적이 쓰러지고, 엄마 목소리 "얘야, 밥 먹자!"와 함께 거실로 돌아옵니다.

이 문서만 보고 같은 작품을 다시 세울 수 있도록 필요한 것, 설치 순서, 현장 세팅, 운영 방법을 정리했습니다. 자세한 절차는 아래 "문서" 표의 각 문서에 있습니다.

---

## 1. 체험 흐름

| 단계 | 시작 조건 | 정면 | 측면 | 바닥 | 소리 |
| --- | --- | --- | --- | --- | --- |
| 0 거실 | 처음, 엔딩 뒤 | 거실 | 거실 | 거실 | 거실 음악 (반복) |
| 1 바다 | 발판 0~3 중 아무거나 밟음 | 바다 | 바다 | 바다 + 바다 조각 (처음 밟을 때만 빛 파형) | 바다 음악 (반복) |
| 2 해적 | 발판 3(해적 발판) 밟음 | 해적 영상 (대기) | 바다 | 바다 조각 | 바다 음악 |
| 3 엔딩 | 해적 발판 위에서 팔 휘두르기 3회 | 해적 휘청(1, 2회) → 쓰러짐(3회) | 바다 | 바다 조각 | 타격음, 쓰러짐 소리, 엄마 목소리 |

- 장면 전환은 세 면이 함께 2초 동안 크로스페이드됩니다. 엄마 목소리와 거실 전환은 해적이 쓰러지는 순간 동시에 시작됩니다.
- 예외 처리:
  - 바다 단계에서 발이 20초 동안 없으면 거실로 돌아갑니다.
  - 해적 단계에서 스윙이 60초 동안 없으면 거실로 돌아갑니다.
  - 거실로 돌아온 뒤에는 영역에서 발이 3초 동안 사라져야 다음 체험을 받습니다.
- 스태프 키 (TD 창 선택 상태): **S** 바다, **P** 해적, **O** 거실로 초기화.

## 2. 시스템 구조

한 노트북에서 돌아갑니다. TouchDesigner(TD) 프로젝트 하나가 세 면을 모두 출력하고, 라이다 입력은 TD 밖의 Python 프로세스가 처리해 OSC로 보냅니다.

```
RPLIDAR C1 ──USB──> 라이다 브릿지 (Python, Scripts/lidar_bridge)
                     스캔 -> ROI -> 배경 제거 -> 발 클러스터 -> 4점 보정 -> 존(발판) 판정
                     └─ OSC 127.0.0.1:7000 ──┐
                                              v
웹캠 ──> MediaPipe(포즈) ──> swing_logic ──> TouchDesigner (Final.3.toe)
                                              scene_ctl  단계 관리 (거실/바다/해적/엔딩)
                                              front_out / side_out / floor_out ──> 프로젝터 3대
                                              sound_ctl (배경음, 효과음) ──> pythonw sound_player.py (winsound) ──┐
                                              count_event (엄마 목소리) ──> winsound ─────────────────────┴─> Windows 기본 출력 장치
```

- 라이다 브릿지가 죽어도 TD 영상은 계속 돌아갑니다. 감시기(`run_bridge.py`)가 브릿지를 자동으로 다시 시작합니다.
- 단계는 TD의 `scene_ctl` 한 곳에서만 바꿉니다.
- 라이다가 끊기면(`bridge_status ok = 0`) 자동 진행이 멈추므로, 스태프가 키로 진행합니다.

### OSC 메시지 (브릿지 → TD, UDP 7000)

| 주소 | 인자 | 의미 |
| --- | --- | --- |
| `/foot/pos` | `id u v` | 발 위치. 0~1 투사 좌표 (원점 왼쪽 아래, +v 위쪽). 보정 파일이 없으면 센서 mm |
| `/step/zone` | `zone_id u v` | 발판을 밟음 (150ms 이상 머묾). `u v`는 물결 시작점 |
| `/zone/in` | `o0 o1 o2 o3` | 발판마다 지금 발이 있으면 1. 해적 발판 위에서만 스윙을 세는 데 씀 |
| `/bridge/status` | `0` / `1` | 0.5초마다. 1 정상, 0 센서 끊김. 메시지가 안 오면 브릿지가 죽은 것 |

## 3. 저장소 구성

| 경로 | 내용 |
| --- | --- |
| `Scripts/lidar_bridge/` | 라이다 브릿지: `main.py`(실행), `run_bridge.py`/`start_bridge.bat`(감시기), `view.py`(눈으로 보기), `calibrate.py`(4점 보정), `fake_sender.py`(라이다 없이 OSC 테스트), `config.json`(모든 설정) |
| `Scripts/lidar_check.py`, `lidar_view.py` | 센서 단독 동작 확인 |
| `Scripts/td/scene/` | TD 장면 스크립트와 설치 스크립트 (`setup.py`, `scene_ctl.py`, `swing_logic.py`, `count_event.py`, `sound_ctl.py` 등) |
| `Scripts/td/output/` | 프로젝터 출력 창 설치(`setup.py`, `out_ctl.py`), 격자(`grid.py`), 스크린 비율 맞춤(`aspect.py`) |
| `Scripts/td/ocean/` | 바닥 바다 조각 (디자인 팀 네트워크 `ocean_net_18.json`, 설치 `ocean_install.py`, 움직임 `ocean_motion.py`) |
| `Scripts/td/ripple_img.py` | 빛 파형(물결) 그리기 (`lidar/ripple_img` Script TOP) |
| `LIDAR.md` | 기획 문서: 범위, 공간 조건, 리스크 |
| `SITE_SETUP.md` | 현장 세팅: 센서 설치, 배경 학습, ROI, 보정, 존, 운영, 문제 해결 |
| `TD_RECEIVER.md` | TD 수신부: OSC 노드, 장면 흐름, 출력 창, 병합, FPS |
| `TD_RIPPLE.md` | 빛 파형(물결) 만들기 |
| `History/` | 작업 기록 (날짜별 대화 정리) |

**GitHub에는 없고 공유 압축본(ImaginativePlay 폴더 전체)에만 있는 것** (바이너리, 용량 때문에 `.gitignore`):

- **`Final.3.toe` (최종 파일)**: 전시에 쓴 통합 TD 프로젝트. 웹캠 MediaPipe 네트워크 + 라이다 컨테이너 + 장면/출력/소리/바다 조각이 모두 들어 있습니다. `Final.toe`는 같은 시각(2026-12-14 13:11)에 저장된 같은 내용의 사본입니다 (TD는 저장할 때 번호 붙은 파일을 같이 남김). 둘이 다르면 `Final.3.toe`가 기준입니다.
- `assets/`: 영상, 이미지, 소리 (6장).
- `toxes/`: MediaPipe 플러그인 컴포넌트.
- `Backup/`: 설치 스크립트가 만든 자동 백업.
- `Scripts/lidar_bridge/`의 현장 측정 파일: `background.json`(배경 학습), `calibration.json`(바닥 보정). 전시장 기준이라 다른 장소에서는 다시 만듭니다 (7장).

**압축본을 받았다면** 폴더를 그대로 풀고 `Final.3.toe`를 열면 됩니다. 5-3은 건너뛰고 4장(환경)과 5-1(Python), 7장(현장 세팅)만 하면 됩니다. GitHub 저장소만 있다면 웹캠 네트워크와 에셋이 없으므로 5-3의 순서로 처음부터 만듭니다.

## 4. 필요한 것

### 하드웨어 (전시 때 구성)

| 항목 | 사용한 것 | 메모 |
| --- | --- | --- |
| PC | LG gram 15ZB90Q (Intel Iris Xe, NVIDIA 없음) | 노트북 화면 포함 최대 4화면. 영상은 CPU로 디코딩 |
| 라이다 | Slamtec RPLIDAR C1 + 예비 1대 | USB (CP210x). 발목 높이, 동선 측면 |
| 웹캠 | USB 웹캠 | 정면 쪽에서 해적 발판에 선 관람객을 보게 |
| 프로젝터 (정면) | LG 시네빔 Laser HU715QW (2500 ANSI) | 스크린 1.6 x 1.5m. Windows 1920x1080 60Hz (처음 연결하면 4K 30Hz로 잡힐 수 있음) |
| 프로젝터 (측면) | LG 시네빔 Laser HU915QE (3700 ANSI) | 2.66 x 1.5m 전체 사용. Windows 1920x1080 60Hz |
| 프로젝터 (바닥) | Panasonic PT-VMZ61 (6000 ANSI) | Windows 1920x1200 60Hz (다시 연결하면 1080으로 바뀔 수 있음) |
| 연결 | 충전 통과(PD) USB-C 허브(HDMI 포함, 65W 이상), USB-C → HDMI 젠더, HDMI 케이블 3개 | HDMI 1 + USB-C 2로 프로젝터 3대, 충전기는 허브에 |
| 소리 | 프로젝터 HDMI 오디오 또는 유선 스피커 | 블루투스는 깨어나는 지연으로 첫 음절이 잘림 |
| 발판 | 실물 발판 4개 (지름 40cm) | 중심 간격 60cm 이상, 센서에서 4m 이내, 지그재그 |

### 소프트웨어

| 항목 | 버전 / 설치 |
| --- | --- |
| Windows | 10/11 (`winsound`, `ctypes` 사용) |
| TouchDesigner | 2025 (2025.33550에서 확인), Non-Commercial. 출력은 1280x720 (Non-Commercial 해상도 한도 1280) |
| MediaPipe TouchDesigner 플러그인 | 웹캠 포즈 인식. `toxes/`에 있음 (Pose Model full, 1280x720) |
| Python | 3.10 이상 (현장 3.14). PATH에 `python`, `pythonw`. 배경음과 효과음은 TD가 소리마다 `pythonw sound_player.py`를 따로 띄워 `winsound`로 재생함. `pythonw`는 PATH에서 먼저 찾고, 없으면 `sound_ctl.py`의 `PYW_CANDIDATES` 경로를 봄 (엄마 목소리는 TD 안에서 `winsound`로 바로 재생해서 `pythonw`가 필요 없음) |
| Python 패키지 | `pip install pyserial numpy python-osc matplotlib psutil pillow` |
| (선택) Slamtec RoboStudio | 센서 단독 확인용 |

패키지 용도:
- 브릿지 필수: `pyserial`, `numpy`, `python-osc`.
- `matplotlib`: `view.py`, `calibrate.py`.
- `psutil`: 로그의 메모리 항목 (없어도 동작).
- `pillow`: 임시 에셋 생성.

### Windows 설정

- `Win + P` → 확장. 프로젝터는 60Hz, 배율 100%. 노트북 화면이 주 모니터.
- 장치 관리자에서 Parsec 같은 가상 디스플레이 어댑터를 끕니다 (화면 번호가 꼬임).
- 전원: 최고 성능, 화면 끄기와 절전 안 함, Windows 업데이트 일시 중지.
- 화면 설정을 바꾸거나 프로젝터를 새로 연결한 뒤에는 TD를 다시 켭니다.

## 5. 설치

### 5-1. Python과 라이다 브릿지

```
cd Scripts\lidar_bridge
pip install pyserial numpy python-osc matplotlib psutil pillow
python ..\lidar_check.py COM3 10     # 장치 관리자에서 COM 번호 확인. 회전 8~12Hz, 초당 약 5000포인트면 정상
python view.py                        # 점이 벽/소품 모양대로 나오는지
```

COM 포트가 다르면 `config.json`의 `serial.port`를 바꿉니다. RoboStudio, `view.py`, `main.py`는 같은 포트를 쓰므로 한 번에 하나만 켭니다.

### 5-2. 라이다 없이 TD 쪽 테스트

```
python fake_sender.py --demo    # 발 하나가 지그재그로 걸으며 존 0~3을 밟음
python fake_sender.py           # 대화형: f 0 0.5 0.3 (발) / z 2 (발판) / s 0 (끊김)
```

### 5-3. TD 프로젝트 만들기

압축본의 `Final.3.toe`가 있으면 이 절은 건너뜁니다. 처음부터 만들 때는 아래 순서를 따릅니다. 설치 스크립트는 모두 TD Textport(`Alt+T`)에서 한 줄로 실행합니다.

```python
exec(open(project.folder + '/Scripts/td/scene/setup.py', encoding='utf-8').read())
```

- `.toe`는 저장소 루트에 둡니다. `project.folder`가 저장소 루트여야 스크립트와 에셋 경로가 맞습니다.
- 설치 스크립트는 여러 번 실행해도 노드를 중복으로 만들지 않습니다.
- 바꾸는 스크립트는 `Backup/<이름>_<날짜시각>/`에 먼저 백업합니다.
- 스크립트 본문은 저장소의 `.py`를 그대로 넣으므로, 아래 순서대로 실행하면 최종 버전이 들어갑니다.
- Textport에는 여러 줄 `for`문을 붙여 넣을 수 없습니다. 여러 줄이 필요하면 `exec("...\n...")`로 한 줄로 만듭니다.

| 순서 | 할 일 | 방법 | 결과 |
| --- | --- | --- | --- |
| 1 | 웹캠 네트워크 | MediaPipe 플러그인 프로젝트에서 시작. 경로: `videodevin1 → syphonspoutout1 → MediaPipe → pose_tracking → pose_in → pose_sel` + `swing_out`(Constant CHOP, `count` 채널) + `swing_logic`(Execute DAT, Frame Start) + `count_event`(CHOP Execute, `swing_out`의 `count`) | 쓰지 않는 예제 컴포넌트는 `allowCooking = False`로 꺼서 FPS 확보 |
| 2 | 라이다 컨테이너 `/project1/lidar` | [TD_RECEIVER.md](TD_RECEIVER.md) 2장, 3장 (OSC In 7000, `feet`, `zone_evt`, `zone_handler`, `bridge_status`, `watchdog`) + [TD_RIPPLE.md](TD_RIPPLE.md) 2장 (`ripples`, `ripple_img`) | `fake_sender`로 발 원, 물결 확인 |
| 3 | 장면 흐름 | `Scripts/td/scene/setup.py` | `scene_state`, `scene_mix`, `scene_ctl`, `scene_tick`, 면별 배경 `bg_*`, `front_out`/`side_out`/`floor_out`, 스태프 키 |
| 4 | 출력 창 | `Scripts/td/output/setup.py` | `win_front`/`win_side`/`win_floor`, `out_ctl`, TD 시작 2초 뒤 창 자동 열림 |
| 5 | 에셋 연결 | `Scripts/td/scene/relink_assets.py` | `assets/temp/`의 파일을 배경과 해적에 연결 (6장) |
| 6 | 해적 영상 모드 | `Scripts/td/scene/pirate_video_setup.py` | 정면을 해적 영상(`pirate_vsel`: idle/hit/fall)으로 통째 교체 |
| 7 | 배경음/효과음 | `Scripts/td/scene/sound_setup.py` | `sound_ctl` (소리마다 `pythonw sound_player.py` 프로세스) |
| 8 | 해적 발판 확인 | `Scripts/td/scene/zone_in_setup.py` | `lidar/zone_in`, OSC 콜백에 `/zone/in` 추가, `swing_logic` 교체 |
| 9 | 바닥 바다 조각 | `Scripts/td/ocean/ocean_install.py` | `/project1/ocean` (노드 92개) → `ocean_floor` → 바닥. 이미지는 `assets/ocean_parts2/` |
| 10 | 빛 파형은 처음만 | `Scripts/td/scene/ripple_gate_setup.py` | `ripple_gate`, `floor_ripple_gate` (처음 밟은 뒤 2.6초만 빛 파형) |
| 11 | 저장 | `Ctrl+S` | |

> 전시 때는 이 스크립트들을 기능이 생길 때마다 하나씩 실행해 `Final.3.toe`를 만들었습니다. 빈 프로젝트에서 1~11을 한 번에 실행해 보는 시험은 하지 않았습니다. 막히면 해당 스크립트 맨 위 설명과 [TD_RECEIVER.md](TD_RECEIVER.md) 3-1을 봅니다.

### 5-4. 출력 창 배치와 비율

Textport에서 한 줄씩 실행합니다.

```python
m = op('/project1/out_ctl').module
m.monitors()                          # 화면 번호 확인 (0부터, 노트북이 0)
m.assign(front=1, side=2, floor=3)    # 위 번호로 면 지정
m.open_all()
```

정면 스크린(1.6 x 1.5m)에만 영상을 넣고 양옆을 검게 할 때는 아래를 실행합니다.

```python
exec(open(project.folder + '/Scripts/td/output/aspect.py', encoding='utf-8').read())
aspect('front', screen_w=1.6, screen_h=1.5, proj_w=2.66)
exec(open(project.folder + '/Scripts/td/output/grid.py', encoding='utf-8').read())
grid()        # 격자로 스크린 끝을 맞춘 뒤 grid(False) -> Ctrl+S
```

프로젝터 반전과 사다리꼴은 프로젝터 메뉴에서 먼저 맞춥니다. 자세한 내용은 [TD_RECEIVER.md](TD_RECEIVER.md) 3-2에 있습니다.

## 6. 에셋 (`assets/temp/`, git에 없음)

파일 이름은 고정이고 확장자는 자유입니다. 같은 이름의 영상과 이미지가 있으면 영상을 씁니다. 바꾼 뒤에는 `relink_assets.py`를 다시 실행합니다.

| 파일 | 용도 | 조건 |
| --- | --- | --- |
| `living_front`, `living_side`, `living_floor` | 거실 배경 (정면, 측면, 바닥) | 영상(mp4) 또는 이미지. 1280x720 이하 권장 |
| `sea_front`, `sea_side`, `sea_floor` | 바다 배경 | 위와 같음. 보이는 쪽만 재생됨 |
| `pirate_idle`, `pirate_hit`, `pirate_fall` | 정면 해적 영상 | idle은 반복, hit와 fall은 마지막 장면 유지. 재생 길이는 `relink_assets.py`의 `PIRATE_LEN` (2초) |
| `mom_voice.wav` | 엄마 목소리 | **wav**. 앞 무음 0.15초 정도, 짧게 (전시본 2.14초) |
| `living_music.wav`, `sea_music.wav` | 배경음 (반복) | **wav만**. 볼륨은 파일 자체 크기로 조절 (TD에서 조절 안 됨) |
| `sfx_hit.wav`, `sfx_fall.wav` | 효과음 (스윙 1~3회 / 3회 쓰러짐) | **wav만** |

에셋 외 폴더:
- `assets/ocean_parts2/`: 바다 조각 이미지 (디자인 팀).
- 임시 에셋이 필요하면 `python Scripts/td/scene/make_temp_assets.py`로 만듭니다 (PNG 6개 + 음성 합성 엄마 목소리).

영상 주의:
- 영상은 하나 넣을 때마다 FPS를 확인합니다.
- 전환 중에는 거실과 바다 영상이 동시에 재생됩니다.
- NVIDIA GPU가 없으면 모두 CPU로 디코딩됩니다. 영상 속 소리는 재생되지 않습니다.

## 7. 현장 세팅 요약

자세한 절차는 [SITE_SETUP.md](SITE_SETUP.md)에 있습니다. **센서, 소품, 프로젝터 중 하나라도 움직이면 2~6을 다시 합니다.**

1. **센서 설치**: 발판 높이와 같은 높이, 수평, 동선 측면, 뒤에 차단판.
2. **소품과 발판을 최종 위치에 고정**.
3. **배경 학습**: 사람이 모두 나간 상태에서 `python main.py --learn-bg` (5초) → `background.json`.
4. **ROI**: `view.py`에서 동선 모서리를 클릭해 `config.json`의 `roi`(mm)를 줄입니다.
5. **바닥 4점 보정**:
   1. TD에서 `m.calib(True)`로 바닥에 발 원 화면을 띄웁니다.
   2. `fake_sender`로 `f 1 0.1 0.1` ~ `f 4 0.1 0.9` 점 4개를 띄우고, 바닥에 마커를 붙입니다.
   3. `python calibrate.py`로 병을 마커에 세워 측정합니다 (`1`~`4`, `c` 저장). 결과는 `calibration.json`.
   4. 끝나면 `m.calib(False)`로 되돌립니다.
6. **존(발판) 좌표**: `config.json`의 `zones.list`. 센서 좌표(`x`, `y` mm, `view.py` 클릭) 또는 투사 좌표(`u`, `v`)로 적습니다.
   - 반경 250mm 이상, 해적 발판은 존 3.
   - 존 3이 정면 벽 쪽 마지막 발판이 되게 둡니다.
7. **웹캠**: 정면 쪽에서 존 3에 선 사람을 보게 둡니다. 가까운 사람만 세도록 `swing_logic.py`의 `MIN_SW`(어깨 너비, 전시 0.12)를 맞춥니다.
8. **전체 흐름 확인**: 발판 → 바다 → 해적 → 스윙 3회 → 엄마 목소리 + 거실. 3면 창을 띄운 상태에서 FPS도 봅니다.
9. **백업**: `config.json`, `background.json`, `calibration.json`, `.toe`, `assets/`를 날짜 폴더와 USB에 복사합니다.

## 8. 전시 운영

**켜는 순서**:
1. 프로젝터와 스피커를 켭니다.
2. 노트북을 연결합니다 (충전기는 PD 허브에).
3. Windows에서 4화면이 모두 켜졌는지 확인합니다.
4. **소리 출력 장치를 확인**합니다 (아래).
5. `Scripts\lidar_bridge\start_bridge.bat`를 실행합니다 (감시기 + 브릿지).
6. `Final.3.toe`를 엽니다. 약 2초 뒤 창이 자동으로 열립니다.
7. 3면이 거실로 시작하는지 확인합니다.

**소리 출력 장치**:
- 모든 소리는 Windows **기본 출력 장치**로 나갑니다.
- 프로젝터를 연결하면 기본 장치가 프로젝터 HDMI로 바뀝니다.
- 같은 모델 프로젝터가 두 대면 "LG PROJECTOR"와 "LG PROJECTOR -2"처럼 이름이 같아서, 부팅마다 실제 스피커 쪽 이름이 바뀔 수 있습니다.
- 유튜브 등으로 실제 소리가 나는 장치를 고른 뒤 TD를 켭니다. TD가 켜진 뒤 장치를 바꿨다면 아래를 실행하고, 그래도 안 나면 TD를 다시 켭니다.
  ```python
  op('/project1/sound_ctl').module.reopen()
  ```

**문제가 생기면**:

| 증상 | 조치 |
| --- | --- |
| 진행이 막힘 | 스태프 키 **O** (거실 초기화) |
| 라이다가 끊김 | 스태프 키 **S** / **P**로 수동 진행. 감시기가 브릿지를 다시 시작함 |
| 아무도 없는데 발이 잡힘 | 소품이 움직였는지 확인 → 배경 재학습 |
| 소리가 안 남 | 위 "소리 출력 장치". `op('/project1/sound_ctl').module.status()` |
| 프로젝터에 바탕화면만 보임 | 화면 설정을 바꾼 뒤 TD를 안 껐음 → TD 다시 켜기 |
| 뒷사람 팔이 스윙으로 잡힘 | 해적 발판 위에 사람이 있을 때만 셈 (`ZONE_REQ`). `MIN_SW`를 올리면 더 가까운 사람만 셈 |

더 많은 증상은 [SITE_SETUP.md](SITE_SETUP.md) 12장, [TD_RECEIVER.md](TD_RECEIVER.md) 7장에 있습니다.

## 9. 자주 바꾸는 값

| 값 | 위치 | 전시 값 | 의미 |
| --- | --- | --- | --- |
| `serial.port` | `Scripts/lidar_bridge/config.json` | `COM3` | 라이다 포트 |
| `osc.port` | 〃 | `7000` | TD로 보내는 포트 |
| `roi` | 〃 | 현장 값 | 발을 찾는 영역 (mm) |
| `zones.list`, `dwell_ms` | 〃 | 반경 250, 150ms | 발판 위치와 밟음 판정 시간 |
| `zones.effect_offset_mm` | 〃 | `v: 100` | 물결 시작점을 발끝 쪽으로 |
| `pipeline.*` | 〃 | | 발 인식 세부 값 (SITE_SETUP.md 7장 증상별 표) |
| `FADE_S`, `RETURN_FADE_S` | `Scripts/td/scene/scene_ctl.py` | 2, 2 | 거실 ↔ 바다 전환 시간 |
| `SEA_IDLE_S`, `PIRATE_IDLE_S`, `REARM_EMPTY_S` | 〃 | 20, 60, 3 | 자동 복귀, 다음 체험 대기 |
| `FIRST_RIPPLE_S` | 〃 | 2.6 | 처음 밟을 때 빛 파형 시간 |
| `THRESH`, `COOLDOWN`, `MIN_SW`, `ZONE_REQ` | `Scripts/td/scene/swing_logic.py` | 5.0, 0.6, 0.12, 3 | 스윙 기준, 간격, 거리, 해적 발판 |
| `PIRATE_LEN` | `Scripts/td/scene/relink_assets.py` | 2초 | 해적 hit/fall 재생 길이 |
| `WAVE_PUSH`, `WAVE_WIDTH` | `Scripts/td/ocean/ocean_motion.py` | 90, 120 | 발판 밟을 때 바다 조각 일렁임 |

TD 안의 스크립트를 고치면 저장소 `.py`도 같이 고칩니다. 반대로 `.py`를 고쳤으면 해당 설치 스크립트를 다시 실행하거나 Text DAT에 붙여 넣은 뒤 `Ctrl+S`를 누릅니다.

## 10. 알려진 한계

- **해적 hit 영상**: 두 번째 스윙 때 hit 영상이 다시 재생되지 않는 경우가 있었습니다 (미해결).
- **웹캠 뒷사람**: 체험자가 해적 발판 위에 있는 동안 뒤에 선 사람의 팔이 잡힐 수 있습니다. 가장 가까운 사람만 쓰는 방식은 검토 후 보류했습니다.
- **FPS**: NVIDIA GPU가 없어 영상 디코딩이 CPU 부담입니다. 떨어지면 영상 해상도, MediaPipe 모델(lite), `ripple_img` 해상도 순으로 줄입니다.
- **장시간 가동**: 6시간 연속 가동 시험은 하지 않았습니다. 하루 전시는 문제없이 끝났습니다.
- **TD 소리 노드**: Audio Play CHOP, Audio Device Out, MCI는 프로젝터를 다시 연결한 뒤 소리가 나지 않는 일이 반복되었습니다. 그래서 모든 소리를 `winsound`(Windows 기본 출력 장치)로 재생합니다.

## 문서

| 문서 | 읽을 때 |
| --- | --- |
| [LIDAR.md](LIDAR.md) | 왜 이렇게 만들었는지 (범위, 공간 조건, 리스크) |
| [SITE_SETUP.md](SITE_SETUP.md) | 현장에서 센서를 세팅할 때 |
| [TD_RECEIVER.md](TD_RECEIVER.md) | TD 쪽을 만들거나 고칠 때 |
| [TD_RIPPLE.md](TD_RIPPLE.md) | 빛 파형(물결)을 만들거나 모양을 바꿀 때 |
| `History/` | 날짜별 작업 기록과 결정 이유 |
