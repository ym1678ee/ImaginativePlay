# ============================================
#  해적 칼싸움 - 팔 휘적임 인식 (swing_logic)
#  Execute DAT / Frame Start: On
#  2026-12-12: 장면 관리자(scene_ctl) 연동. '해적' 단계에서만 센다.
#              초기화와 타임아웃은 scene_ctl이 맡는다 (쓰러짐 -> 엔딩 5초 -> 거실)
#  2026-12-14: 해적 발판(존 3)에 사람이 서 있을 때만 센다 (라이다 /zone/in -> lidar/zone_in).
#              라이다가 끊겼거나(bridge_status ok 0) /zone/in이 안 오면 막지 않는다 (웹캠만으로 진행)
# ============================================

THRESH      = 5.0          # 휘적임 기준값 (speed가 이 값을 넘으면 1회)
COOLDOWN    = 0.6          # 한 번 센 뒤 다시 세기까지 시간(초)
SMOOTH      = 0.5          # 0~1, 클수록 speed 값이 부드러워짐
ASPECT      = 720 / 1280   # 웹캠 세로/가로 비율
MAX_COUNT   = 3            # 이 횟수에서 멈춤 (해적 쓰러짐)
MIN_SW      = 0.12         # 이 어깨 너비 이상(=카메라 가까이)일 때만 인식
ZONE_REQ    = 3            # 이 발판에 발이 있을 때만 인식 (None이면 끔)
ZONE_GRACE  = 0.7          # 발판에서 발이 이만큼(초) 안 보여도 계속 인식 (휘두를 때 발이 잠깐 가려지는 경우)
ZONE_STALE  = 2.0          # /zone/in을 이만큼(초) 못 받으면 확인을 건너뜀 (브릿지 꺼짐/옛 버전)


def on_zone(now):
    """해적 발판 위에 있으면 True. 확인할 수 없으면(라이다 꺼짐 등) True."""
    if ZONE_REQ is None:
        return True
    z = op('/project1/lidar/zone_in')
    if z is None:
        return True
    st = op('/project1/lidar/bridge_status')
    try:
        if st is not None and st['ok'].eval() < 0.5:
            return True
        if now - z['seen'].eval() > ZONE_STALE:
            return True
        if z['z%d' % ZONE_REQ].eval() > 0.5:
            me.store('zone_t', now)
            return True
    except Exception:
        return True
    return now - me.fetch('zone_t', -10) <= ZONE_GRACE


def scene():
    return op('/project1/scene_ctl').module


def onFrameStart(frame):
    s = op('pose_sel')
    out = op('swing_out')
    now = absTime.seconds

    # TD를 다시 켜서 시간이 처음부터 시작됐으면 기억값 초기화 (장면은 scene_ctl이 초기화)
    if now < me.fetch('last_time', 0):
        me.unstore('*')
        out.par.const1value = 0
    me.store('last_time', now)

    # 손목, 어깨 좌표 읽기
    try:
        lx, ly = s['left_wrist:x'].eval(),  s['left_wrist:y'].eval() * ASPECT
        rx, ry = s['right_wrist:x'].eval(), s['right_wrist:y'].eval() * ASPECT
        sw = abs(s['left_shoulder:x'].eval() - s['right_shoulder:x'].eval())
    except Exception:
        return

    # 어깨 너비 표시 (swing_out에 shoulder 채널이 있을 때만)
    sh_par = getattr(out.par, 'const2value', None)
    if sh_par is not None:
        sh_par.val = round(sw, 3)

    # 카메라에서 멀리 있거나(어깨가 좁음) 해적 발판에서 내려왔으면 세지 않음
    if sw < MIN_SW or not on_zone(now):
        me.store('over', False)
        me.unstore('prev')
        out.par.const0value = 0
        return

    # 웹캠 새 프레임이 아직 안 왔으면(값이 그대로면) 건너뛰기
    prev = me.fetch('prev', None)
    if prev is not None and (lx, ly, rx, ry) == prev[:4]:
        return
    me.store('prev', (lx, ly, rx, ry, now))
    if prev is None:
        return

    # 손목 속도 계산 (빠른 손 기준, 어깨 너비로 거리 보정)
    plx, ply, prx, pry, pt = prev
    dt = max(now - pt, 1e-3)
    dl = ((lx - plx) ** 2 + (ly - ply) ** 2) ** 0.5
    dr = ((rx - prx) ** 2 + (ry - pry) ** 2) ** 0.5
    speed = max(dl, dr) / dt / sw

    sm = me.fetch('speed', 0) * SMOOTH + speed * (1 - SMOOTH)
    me.store('speed', sm)
    out.par.const0value = round(sm, 2)

    # 기준값을 '넘는 순간'에만 1회 카운트 + 쿨다운
    was_over = me.fetch('over', False)
    over = sm > THRESH
    me.store('over', over)
    if over and not was_over:
        sc = scene()
        if not sc.is_pirate():             # 해적 단계가 아니면 세지 않음 (웹캠 오작동 방지)
            return
        cur = int(out.par.const1value)
        if cur < MAX_COUNT and now - me.fetch('last_swing', -10) >= COOLDOWN:
            me.store('last_swing', now)
            sc.touch()                     # 스윙이 있으면 무스윙 타이머 연장
            cur += 1
            out.par.const1value = cur
            print('휘적임!', cur)
            if cur >= MAX_COUNT:
                print('해적 쓰러짐! 엔딩 시작')
    return
