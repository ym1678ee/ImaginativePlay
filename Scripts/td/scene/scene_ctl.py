# ============================================
#  장면 관리자 (scene_ctl, Text DAT, /project1)  2026-12-12
#  장면 단계를 바꾸는 곳은 여기 하나뿐이다. 다른 DAT은 op('/project1/scene_ctl').module.xxx()로 부른다.
#
#  0 거실 : 3면 거실. 존 0~3 중 하나를 밟으면 -> 1
#  1 바다 : 3면이 2초 동안 바다로 전환. 존 3을 밟으면 -> 2. 발이 20초 동안 없으면 -> 0
#  2 해적 : 정면에 해적 대기 등장, 웹캠 스윙을 셈(휘청/크게 휘청/쓰러짐). 60초 동안 스윙이 없으면 -> 0
#  3 엔딩 : 쓰러진 해적 + 엄마 목소리와 동시에 -> 0 (3면이 2초 동안 거실로 전환, ENDING_HOLD_S)
#  거실로 돌아온 뒤에는 영역에서 발이 3초 동안 사라져야 다음 체험을 받는다 (같은 관람객의 재시작 방지)
#
#  상태 노드
#    scene_state (Constant CHOP): stage(0~3), t(마지막 활동 시각, absTime.seconds), ready(1 = 다음 체험 받음)
#    scene_mix   (Constant CHOP): mix(0 = 거실, 1 = 바다). 배경 Cross TOP 3개와 해적 투명도가 이 값을 쓴다
#
#  해적 영상 모드 (2026-12-14, pirate_video_setup.py 설치 뒤. pirate_vsel이 있으면 켜짐)
#    정면 = front_scene (Cross: front_comp <-> pirate_vsel, cross = pirate_vstate pmix)
#    해적 등장: pmix 0 -> 1 (PIRATE_FADE_S), 거실 복귀: 1 -> 0 (RETURN_FADE_S, 배경 전환과 함께)
#    이미지 해적(pirate_switch)은 계속 숨김. 엔딩은 ENDING_HOLD_S만큼 유지 (ENDING_WAIT_FALL이면 fall 영상 길이와 중 긴 쪽)
#    pirate_vstate (Constant CHOP): pmix, hit_len, fall_len (길이는 relink_assets.py가 파일에서 읽어 넣음)
# ============================================

LIVING, SEA, PIRATE, ENDING = 0, 1, 2, 3
NAMES = {LIVING: '거실', SEA: '바다', PIRATE: '해적', ENDING: '엔딩'}

START_ZONES = (0, 1, 2, 3)   # 이 존을 밟으면 바다로 전환
PIRATE_ZONE = 3              # 이 존을 밟으면 해적 등장
FADE_S = 2.0                 # 거실 -> 바다 크로스페이드 시간(초) (12/14 사용자: 5초 -> 2초)
RETURN_FADE_S = 2.0          # -> 거실 크로스페이드 시간(초) (12/14 사용자: 5초 -> 2초)
SEA_IDLE_S = 20.0            # 바다 단계에서 발이 이 시간 동안 없으면 거실로
PIRATE_IDLE_S = 60.0         # 해적 단계에서 스윙이 이 시간 동안 없으면 거실로
ENDING_HOLD_S = 0.0          # 쓰러진 뒤 거실 전환을 시작하기까지(초). 0 = 쓰러짐 + 엄마 목소리와 동시에 전환 (12/14 사용자: 5초 -> 0)
ENDING_WAIT_FALL = False     # True면 fall 영상 길이(fall_len)만큼은 기다린 뒤 전환
REARM_EMPTY_S = 3.0          # 거실 복귀 뒤 발이 이 시간 동안 없어야 다음 체험을 받음
HIDDEN_INDEX = 4             # pirate_switch에서 투명(pirate_none) 입력 번호
PIRATE_FADE_S = 1.0          # 해적 영상 모드: 바다 -> 해적 영상 전환 시간(초)
FIRST_RIPPLE_S = 2.6         # 빛 파형(ripple_img)은 거실 대기(ready)와 처음 밟은 뒤 이 시간(초) 동안만 보임 (파형 수명 2.5초)
RIPPLE_GATE_FADE_S = 0.4     # 빛 파형 켜고 끄는 시간(초)

CTL = '/project1/scene_ctl'
STATE = '/project1/scene_state'
MIX = '/project1/scene_mix'
SWITCH = '/project1/pirate_switch'
SWING_OUT = '/project1/swing_out'
SWING_LOGIC = '/project1/swing_logic'
FEET = '/project1/lidar/feet'
VSEL = '/project1/pirate_vsel'
RIPPLE_GATE = '/project1/ripple_gate'   # Constant CHOP gate (0~1) -> floor_ripple_gate(Cross) (ripple_gate_setup.py)
VSTATE = '/project1/pirate_vstate'
PIRATE_VIDS = ('idle', 'hit', 'fall')     # pirate_vsel 입력 순서


# ---------- 읽기 ----------
def _s():
    return op(STATE)


def stage():
    return int(_s().par.const0value.eval())


def last_active():
    return _s().par.const1value.eval()


def ready():
    return _s().par.const2value.eval() >= 0.5


def mix():
    return op(MIX).par.const0value.eval()


def is_pirate():
    """웹캠 스윙을 세도 되는 단계인가."""
    return stage() == PIRATE


def pvideo():
    """해적 영상 모드인가 (pirate_video_setup.py 설치됨)."""
    return op(VSEL) is not None and op(VSTATE) is not None


def pmix():
    v = op(VSTATE)
    return v.par.const0value.eval() if v is not None else 0.0


def feet_count():
    f = op(FEET)
    return max(f.numRows - 1, 0) if f is not None else 0


# ---------- 내부 ----------
def _set_stage(v):
    _s().par.const0value = v


def _set_ready(b):
    _s().par.const2value = 1 if b else 0


def touch():
    """활동 시각 갱신 (바다/해적 단계의 무입력 타이머 연장)."""
    _s().par.const1value = absTime.seconds


def _fade_to(target, dur=None):
    op(CTL).store('fade', (mix(), float(target), absTime.seconds, float(FADE_S if dur is None else dur)))


def _pfade_to(target, dur):
    if pvideo():
        op(CTL).store('pfade', (pmix(), float(target), absTime.seconds, float(dur)))


def _pulse(o, name):
    p = getattr(o.par, name, None)
    if p is not None and p.isPulse:
        p.pulse()
        return True
    return False


def show_pirate_clip(idx):
    """해적 영상 idx(0 idle, 1 hit, 2 fall)를 처음부터 재생하고 정면에 보이게 한다."""
    if not pvideo():
        return
    o = op('/project1/pirate_vid_%s' % PIRATE_VIDS[idx])
    if o is not None:
        try:
            o.par.cuepoint = 0
        except Exception:
            pass
        _pulse(o, 'cuepulse')
        p = getattr(o.par, 'play', None)
        if p is not None:
            p.val = True
    op(VSEL).par.index = idx


def _hide_images():
    sw = op(SWITCH)
    if sw is not None and sw.par.index.eval() != HIDDEN_INDEX:
        sw.par.index = HIDDEN_INDEX


def _ending_hold():
    h = ENDING_HOLD_S
    if ENDING_WAIT_FALL and pvideo():
        try:
            h = max(h, op(VSTATE)['fall_len'].eval())
        except Exception:
            pass
    return h


def _reset_swing():
    sl = op(SWING_LOGIC)
    op(SWING_OUT).par.const1value = 0
    sl.store('over', False)
    sl.unstore('prev')


def _log(msg):
    print('[장면] %s' % msg)


VIDEO_EXT = ('.mov', '.mp4', '.m4v', '.avi', '.mkv', '.webm', '.mxf')   # relink_assets.py와 같게


def _update_playback():
    """배경이 영상이면 보이는 쪽만 재생 (거실이면 바다 영상 정지, 바다면 거실 영상 정지, 전환 중에는 둘 다)."""
    m = mix()
    for face in ('front', 'side', 'floor'):
        for kind, want in (('living', m < 0.999), ('sea', m > 0.001)):
            o = op('/project1/bg_%s_%s' % (face, kind))
            if o is None or not str(o.par.file.eval()).lower().endswith(VIDEO_EXT):
                continue
            p = getattr(o.par, 'play', None)
            if p is not None and bool(p.eval()) != want:
                p.val = want
    if pvideo():                        # 해적 영상: 안 보이면 모두 정지, 보이면 idle은 계속 재생 (hit/fall은 show_pirate_clip이 재생)
        on = pmix() > 0.001
        for i, n in enumerate(PIRATE_VIDS):
            o = op('/project1/pirate_vid_%s' % n)
            p = getattr(o.par, 'play', None) if o is not None else None
            if p is None:
                continue
            want = on and (i == 0 or op(VSEL).par.index.eval() == i)
            if not on or i == 0:
                if bool(p.eval()) != want:
                    p.val = want


# ---------- 단계 전환 ----------
def to_sea(src=''):
    if stage() != LIVING:
        return
    _set_stage(SEA)
    touch()
    _fade_to(1)
    op(CTL).store('sea_t', absTime.seconds)     # 처음 밟은 시각 (빛 파형은 이 뒤 FIRST_RIPPLE_S 동안만)
    _log('거실 -> 바다 (%s)' % src)


def to_pirate(src=''):
    s = stage()
    if s == PIRATE:
        touch()
        return
    if s == ENDING:
        return
    if s == LIVING:
        _fade_to(1)
    _set_stage(PIRATE)
    touch()
    _reset_swing()
    if pvideo():
        _hide_images()
        show_pirate_clip(0)
        _pfade_to(1, PIRATE_FADE_S)
    else:
        op(SWITCH).par.index = 0
    _log('해적 등장 (%s)' % src)


def to_ending(src=''):
    if stage() != PIRATE:
        return
    _set_stage(ENDING)
    touch()
    _log('엔딩: 쓰러짐 + 엄마 목소리 (%s)' % src)


def to_living(src='', force_ready=False):
    _set_stage(LIVING)
    touch()
    _fade_to(0, RETURN_FADE_S)
    _pfade_to(0, RETURN_FADE_S)         # 해적 영상도 배경 전환과 함께 사라짐
    _set_ready(force_ready)
    op(CTL).store('empty_since', None)
    _reset_swing()                      # count 0 -> count_event는 거실 단계라 해적 화면을 건드리지 않음 (투명도로 사라짐)
    _log('-> 거실 (%s)%s' % (src, '' if force_ready else ', 발이 %.0f초 동안 없으면 다음 체험 대기' % REARM_EMPTY_S))


def init(src='설치'):
    """즉시 거실(전환 없이), 다음 체험 받음."""
    op(CTL).unstore('fade')
    op(CTL).unstore('pfade')
    op(MIX).par.const0value = 0
    if pvideo():
        op(VSTATE).par.const0value = 0
        op(VSEL).par.index = 0
    _set_stage(LIVING)
    _set_ready(True)
    touch()
    _reset_swing()
    op(SWITCH).par.index = HIDDEN_INDEX
    _log('초기화: 거실, 다음 체험 대기 (%s)' % src)


# ---------- 입력 ----------
def on_zone(z):
    """lidar/zone_handler가 존 진입 이벤트마다 부른다."""
    s = stage()
    if s == ENDING:
        return
    if s == LIVING:
        if not ready() or z not in START_ZONES:
            return
        to_sea('zone %d' % z)
    if z == PIRATE_ZONE and stage() == SEA:
        to_pirate('zone %d' % z)
    elif stage() in (SEA, PIRATE):
        touch()


def on_key(k):
    """스태프 키: s = 바다, p = 해적, o = 거실로 초기화."""
    if k == 's':
        if stage() == LIVING:
            _set_ready(True)
            to_sea('키 S')
    elif k == 'p':
        if stage() == LIVING:
            _set_ready(True)
            to_sea('키 P')
        to_pirate('키 P')
    elif k == 'o':
        to_living('키 O', force_ready=True)


# ---------- 매 프레임 (scene_tick) ----------
def tick():
    now = absTime.seconds
    c = op(CTL)

    if last_active() > now + 1:         # TD를 다시 켜서 시간이 처음부터 시작됨
        init('TD 재시작')
        return

    f = c.fetch('fade', None)           # 크로스페이드 (부드러운 S자 곡선)
    if f is not None:
        a, b, t0 = f[:3]
        d = f[3] if len(f) > 3 else FADE_S
        k = min(max((now - t0) / max(d, 1e-3), 0.0), 1.0)
        k = k * k * (3 - 2 * k)
        op(MIX).par.const0value = a + (b - a) * k
        if k >= 1.0:
            c.unstore('fade')
            f = None
    pf = c.fetch('pfade', None)         # 해적 영상 전환
    if pf is not None:
        a, b, t0, d = pf
        k = min(max((now - t0) / max(d, 1e-3), 0.0), 1.0)
        k = k * k * (3 - 2 * k)
        if pvideo():
            op(VSTATE).par.const0value = a + (b - a) * k
        if k >= 1.0 or not pvideo():
            c.unstore('pfade')
    _update_playback()
    g = op(RIPPLE_GATE)                    # 빛 파형: 거실에서 다음 체험 대기(ready) 중 + 처음 밟은 뒤 FIRST_RIPPLE_S 동안만
    if g is not None:                      # (거실로 돌아온 직후 관람객이 걸어 나가며 밟을 때는 안 보이게, 12/14)
        want = 1.0 if ((stage() == LIVING and ready()) or now - c.fetch('sea_t', -100.0) < FIRST_RIPPLE_S) else 0.0
        cur = g.par.const0value.eval()
        if cur != want:
            step = (now - c.fetch('gate_t', now)) / max(RIPPLE_GATE_FADE_S, 1e-3)
            nv = min(cur + step, want) if want > cur else max(cur - step, want)
            g.par.const0value = round(nv, 3) if abs(nv - want) > 0.002 else want
    c.store('gate_t', now)
    snd = op('/project1/sound_ctl')        # 배경음 교차 (sound_ctl이 없거나 오류여도 장면은 계속)
    if snd is not None:
        try:
            snd.module.tick(mix())
        except Exception as e:
            if not c.fetch('snd_err', False):
                c.store('snd_err', True)
                print('[장면] sound_ctl 오류:', e)

    s = stage()
    if s == LIVING:
        if f is None and mix() <= 0.001 and op(SWITCH).par.index.eval() != HIDDEN_INDEX:
            op(SWITCH).par.index = HIDDEN_INDEX        # 거실 전환이 끝나면 해적 숨김
        if not ready():
            if f is None and feet_count() == 0:
                es = c.fetch('empty_since', None)
                if es is None:
                    c.store('empty_since', now)
                elif now - es >= REARM_EMPTY_S:
                    _set_ready(True)
                    _log('다음 체험 대기')
            else:
                c.store('empty_since', None)
    elif s == SEA:
        if feet_count() > 0:
            touch()
        elif now - last_active() >= SEA_IDLE_S:
            to_living('바다 단계 발 없음 %.0f초' % SEA_IDLE_S)
    elif s == PIRATE:
        if pvideo():
            _hide_images()
        if now - last_active() >= PIRATE_IDLE_S:
            to_living('해적 단계 스윙 없음 %.0f초' % PIRATE_IDLE_S)
    elif s == ENDING:
        if now - last_active() >= _ending_hold():
            to_living('엔딩 끝')
