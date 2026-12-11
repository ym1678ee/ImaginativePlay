# ============================================
#  해적 칼싸움 - 팔 휘적임 인식 (swing_logic)
#  Execute DAT / Frame Start: On
#  2026-12-12: 장면 관리자(scene_ctl) 연동. '해적' 단계에서만 센다.
#              초기화와 타임아웃은 scene_ctl이 맡는다 (쓰러짐 -> 엔딩 5초 -> 거실)
# ============================================

THRESH      = 5.0          # 휘적임 기준값 (speed가 이 값을 넘으면 1회)
COOLDOWN    = 0.6          # 한 번 센 뒤 다시 세기까지 시간(초)
SMOOTH      = 0.5          # 0~1, 클수록 speed 값이 부드러워짐
ASPECT      = 720 / 1280   # 웹캠 세로/가로 비율
MAX_COUNT   = 3            # 이 횟수에서 멈춤 (해적 쓰러짐)
MIN_SW      = 0.25         # 이 어깨 너비 이상(=카메라 가까이)일 때만 인식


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

    # 카메라에서 멀리 있으면(어깨가 좁으면) 세지 않음
    if sw < MIN_SW:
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
