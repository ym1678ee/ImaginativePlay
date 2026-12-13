# ============================================
#  바다 조각 밀어내기 (ocean_test/motion, Execute DAT, Frame Start)  2026-12-12
#  디자인 팀 ocean1.7.toe의 execute1을 라이다 발 여러 개로 바꾼 버전. (12/14: ocean1.8 통합본 /project1/ocean에서도 사용)
#    - ocean1.8은 조각을 1280x1280 정사각형에 배치하고 가운데 640폭만 보이므로 storage kxy = (2, 1)
#    - 발 위치: /project1/lidar/feet 표의 u, v (0~1, 왼쪽 아래 0,0). 캔버스 전체 = 투사 화면 전체로 본다
#    - sensor(Constant CHOP)의 active가 1이면 x, y도 발 하나로 더한다 (마우스/수동 테스트용)
#    - 원본의 COUNT = 22 문제(23~25 조각이 안 움직임)는 조각 목록을 컨테이너 storage에서 읽어 해결
#    - 값이 거의 안 바뀌면 파라미터를 쓰지 않는다 (가만히 있을 때 다시 계산하지 않게)
#
#  STYLE
#    'water'    (기본) 잔잔하게: 발에서 멀어지는 방향(주로 좌우, 상하는 약하게)으로 천천히 밀리고, 출렁임 없이
#               스르륵 돌아오며, 밀린 방향으로 아주 조금 기운다. 발에 가까운 조각일수록 세게, 먼 조각은 약하게.
#               (2026-12-12 사용자 피드백: 출렁이는 버전은 정신없음 -> DAMP 1, STIFF 6, PUSH 60, TILT 2)
#    'original' 디자인 팀 원본과 같은 동작 (처음 다가온 방향으로 좌우로만 밀고 부드럽게 복귀)
#
#  발판 물결 (WAVE, 'water'에서만): 존을 밟으면(/project1/lidar/ripples 표에 행이 생김) 그 자리에서 원이 퍼지고,
#  원이 지나가는 조각이 바깥쪽으로 잔잔하게 밀렸다 돌아온다. 기존 물결 이미지(ripple_img) 대신 조각으로 표현.
#  (2026-12-12 사용자 피드백: 빛 링 물결 이미지가 파츠와 어색함)
#
#  대기 출렁임 (IDLE, 'water'에서만): 사람이 없어도 조각이 아주 살짝 흔들린다. 화면을 가로질러 천천히 지나가는
#  너울처럼 이웃 조각끼리 비슷하게, 조각마다 주기가 조금씩 달라 똑같이 움직이지 않게. 밀림 위에 더해진다.
#  (디자인 팀이 자체 출렁임을 넣으면 그것으로 바꾼다)
# ============================================
import math
import time

STYLE = 'water'
FEET = '/project1/lidar/feet'
RADIUS = 220        # 영향 반경 (캔버스 px)
PUSH = 60           # 최대 밀림 (캔버스 px). 원본 100

# --- 'water' 설정 ---
STIFF = 6.0         # 스프링 세기: 클수록 빨리 따라가고 빨리 돌아옴 (잔잔하게: 4~8)
DAMP = 1.0          # 감쇠 비율 (0~1): 작을수록 더 출렁임 (1이면 출렁임 없이 스르륵)
VERTICAL = 0.4      # 상하 밀림 비율 (0이면 좌우만, 1이면 상하좌우 똑같이)
TILT_DEG = 2.0      # 최대 밀렸을 때 기울기 (도)

# --- 발판 물결 ('water'에서만) ---
WAVE = True         # False면 발판 물결로는 조각이 안 움직임
RIPPLES = '/project1/lidar/ripples'   # 헤더 zone, u, y, t0 (y = v x RIPPLE_ASPECT, t0 = absTime.seconds)
RIPPLE_ASPECT = 9 / 16                # lidar/oscin1_callbacks의 ASPECT와 같게
WAVE_SPEED = 320    # 원이 퍼지는 속도 (캔버스 px/초)
WAVE_WIDTH = 120    # 원의 두께 (캔버스 px). 클수록 한꺼번에 여러 조각이 움직임 (12/14: 90 -> 120)
WAVE_PUSH = 90      # 원이 지나갈 때 밀리는 거리 (캔버스 px) (12/14 사용자: 일렁임 더 크게, 45 -> 90)
WAVE_LIFE = 2.5     # 원이 사라지기까지 (초). 갈수록 약해짐

# --- 대기 출렁임 ('water'에서만) ---
IDLE = True         # False면 사람이 없을 때 완전히 정지
IDLE_X = 6.0        # 좌우 흔들림 (캔버스 px)
IDLE_Y = 3.0        # 상하 흔들림 (캔버스 px)
IDLE_ROT = 0.8      # 회전 흔들림 (도)
IDLE_PERIOD = 6.0   # 한 번 흔들리는 데 걸리는 시간 (초). 조각마다 +-15% 다름
IDLE_SPREAD = 1.2   # 화면에 동시에 보이는 너울 수 (0이면 모든 조각이 같은 박자)

# --- 'original' 설정 ---
PUSH_TIME = 0.1     # 밀려나는 속도 (작을수록 빠름)
RETURN_TIME = 0.35  # 원위치 복귀 속도

HIDE_SKIP = True    # 바다가 안 보일 때(scene_mix 0) 움직임 계산을 멈춤 (조각 노드 다시 계산 안 함)

_states = {}
_last = [None]


def _points(comp):
    pts = []
    f = op(FEET)
    if f is not None:
        for r in range(1, f.numRows):
            try:
                pts.append((float(f[r, 'u']), float(f[r, 'v'])))
            except (TypeError, ValueError):
                pass
    s = comp.op('sensor')
    if s is not None and s['active'] is not None and s['active'][0] > 0.5:
        pts.append((float(s['x'][0]), float(s['y'][0])))
    return pts


def _nearest(x, y, pts, W, H):
    """가장 강하게 영향을 주는 발: (세기 0~1, dx, dy) 캔버스 px, 조각 중심 - 발."""
    best = (0.0, 0.0, 0.0)
    for u, v in pts:
        dx, dy = (x - u) * W, (y - v) * H
        d = math.hypot(dx, dy)
        if d < RADIUS:
            k = 1.0 - d / RADIUS
            k = k * k * (3 - 2 * k)
            if k > best[0]:
                best = (k, dx, dy)
    return best


def _waves(comp):
    """살아 있는 발판 물결: [(u, v, 경과 초)]"""
    out = []
    t = op(RIPPLES) if WAVE else None
    if t is None:
        return out
    now = absTime.seconds
    for r in range(1, t.numRows):
        try:
            age = now - float(t[r, 't0'])
            if 0 <= age <= WAVE_LIFE:
                out.append((float(t[r, 'u']), float(t[r, 'y']) / RIPPLE_ASPECT, age))
        except (TypeError, ValueError, ZeroDivisionError):
            pass
    return out


def _wave_push(x, y, waves, W, H):
    """물결 원이 조각 중심을 지나갈 때의 바깥 방향 밀림 (px)."""
    px = py = 0.0
    for u, v, age in waves:
        dx, dy = (x - u) * W, (y - v) * H
        d = math.hypot(dx, dy)
        if d < 1.0:
            continue
        ring = WAVE_SPEED * age
        k = math.exp(-((d - ring) / WAVE_WIDTH) ** 2) * (1.0 - age / WAVE_LIFE)
        if k > 0.01:
            px += dx / d * WAVE_PUSH * k
            py += dy / d * WAVE_PUSH * k * VERTICAL
    return px, py


def _idle(n, x, y, t):
    """대기 출렁임 (dx px, dy px, 회전 도). x, y는 조각 중심(0~1)."""
    if not IDLE:
        return 0.0, 0.0, 0.0
    period = IDLE_PERIOD * (0.85 + 0.3 * ((n * 0.618034) % 1.0))
    ph = 2 * math.pi * (t / period + IDLE_SPREAD * (0.6 * x + 0.4 * y))
    return IDLE_X * math.sin(ph), IDLE_Y * math.sin(ph * 0.7 + 1.1), IDLE_ROT * math.sin(ph + 2.0)


def _write(par, val, eps):
    if abs(par.eval() - val) > eps:
        par.val = val


def _water(n, st, k, dx, dy, dt, wx=0.0, wy=0.0):
    tx, ty = wx, wy
    if k > 0:
        d = math.hypot(dx, dy * VERTICAL)
        if d < 1.0:                              # 발이 조각 중심 바로 위: 조각 번호로 방향 정함
            dx, dy, d = (1.0 if n % 2 else -1.0), 0.0, 1.0
        tx += dx / d * PUSH * k
        ty += dy * VERTICAL / d * PUSH * k
    w = math.sqrt(STIFF) * 2.0                   # 고유 진동수
    c = 2.0 * DAMP * w
    steps = max(1, int(math.ceil(dt / (1 / 120))))   # 프레임이 느려도 튀지 않게 잘게 나눠 계산
    h = dt / steps
    for _ in range(steps):
        ax = w * w * (tx - st['x']) - c * st['vx']
        ay = w * w * (ty - st['y']) - c * st['vy']
        st['vx'] += ax * h
        st['vy'] += ay * h
        st['x'] += st['vx'] * h
        st['y'] += st['vy'] * h
    if tx == 0.0 and ty == 0.0 and abs(st['x']) + abs(st['y']) < 0.05 and abs(st['vx']) + abs(st['vy']) < 0.5:
        st['x'] = st['y'] = st['vx'] = st['vy'] = 0.0


def _original(n, st, k, dx, dt):
    target = 0.0
    if k > 0:
        if st['direction'] == 0:                 # 처음 다가온 방향으로 밀림 방향 고정
            st['direction'] = (1 if n % 2 else -1) if abs(dx) < 3 else (1 if dx > 0 else -1)
        target = st['direction'] * PUSH * k
    else:
        st['direction'] = 0
    cur = st['x']
    tau = PUSH_TIME if abs(target) > abs(cur) else RETURN_TIME
    cur += (target - cur) * (1 - math.exp(-dt / tau))
    if target == 0.0 and abs(cur) < 0.05:
        cur = 0.0
    st['x'], st['y'] = cur, 0.0


def onFrameStart(frame):
    comp = me.parent()
    mx = op('/project1/scene_mix')
    if HIDE_SKIP and mx is not None and mx['mix'] is not None and mx['mix'].eval() < 0.001:
        return                                  # 거실 단계(바다가 안 보임)에서는 계산하지 않음
    W, H = comp.fetch('canvas', (640, 1280))
    KX, KY = comp.fetch('kxy', (1.0, 1.0))  # 조각 좌표 -> 화면: 중심 0.5 + K x tx, 밀림 px -> move.tx = px / (W x K)
    rot0 = comp.fetch('rot0', {})
    now = time.perf_counter()
    dt = min(now - _last[0], 0.1) if _last[0] else 1 / 60
    _last[0] = now
    pts = _points(comp)
    waves = _waves(comp) if STYLE != 'original' else []

    for n in comp.fetch('pieces', []):
        base, move = comp.op('base%d' % n), comp.op('move%d' % n)
        if base is None or move is None:
            continue
        x = 0.5 + KX * base.par.tx.eval()     # 조각 중심 (캔버스 0~1, 위쪽이 +)
        y = 0.5 + KY * base.par.ty.eval()
        st = _states.setdefault(n, {'x': 0.0, 'y': 0.0, 'vx': 0.0, 'vy': 0.0, 'direction': 0})
        k, dx, dy = _nearest(x, y, pts, W, H)

        if STYLE == 'original':
            _original(n, st, k, dx, dt)
            tilt = 0.0
            ix = iy = ir = 0.0
        else:
            wx, wy = _wave_push(x, y, waves, W, H) if waves else (0.0, 0.0)
            _water(n, st, k, dx, dy, dt, wx, wy)
            tilt = -TILT_DEG * max(-1.0, min(1.0, st['x'] / PUSH))   # 오른쪽으로 밀리면 시계 방향으로 기욺
            ix, iy, ir = _idle(n, x, y, now)

        _write(move.par.tx, (st['x'] + ix) / (W * KX), 1e-5)
        _write(move.par.ty, (st['y'] + iy) / (H * KY), 1e-5)
        if str(n) in rot0 or n in rot0:              # 기울기는 base에서 (조각 자기 중심으로 돌게)
            r0 = rot0.get(n, rot0.get(str(n), 0.0))
            _write(base.par.rotate, r0 + tilt + ir, 0.01)
    return
