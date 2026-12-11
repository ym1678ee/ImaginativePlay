# ============================================
#  프로젝터 출력 창 관리 (out_ctl)  2026-12-12
#  Scripts/td/output/setup.py가 /project1/out_ctl(Text DAT)에 넣는다. 고치면 이 파일도 같이 고친다.
#
#  Textport에서 (한 줄씩):
#    m = op('/project1/out_ctl').module
#    m.monitors()                          연결된 화면 목록 (번호, 해상도, 위치, 주 모니터 여부)
#    m.assign(front=1, side=2, floor=3)    면마다 화면 번호 지정 (Ctrl+S로 저장하면 유지)
#    m.open_all()                          3개 창 열기 (없는 화면, 주 모니터(노트북 화면)는 건너뜀)
#    m.close_all()                         3개 창 닫기 (Shift+Esc로 창 하나씩 닫아도 됨)
#    m.calib(True)                         바닥 보정용: win_floor에 lidar/out(발 원) 출력
#    m.calib(False)                        원래대로 win_floor에 floor_out 출력
#    m.status()                            지금 상태 출력
# ============================================

FACES = ('front', 'side', 'floor')
NAMES = {'front': '정면', 'side': '측면', 'floor': '바닥'}
OUTS = {'front': '/project1/front_out', 'side': '/project1/side_out', 'floor': '/project1/floor_out'}
CALIB_OUT = '/project1/lidar/out'      # 바닥 보정 때 쓰는 출력 (검은 배경 + 발 원, 1280x720)
MON = '/project1/monitors'             # Monitors DAT

AUTO_OPEN = True                       # TD를 켜면 창을 자동으로 연다
OPEN_DELAY_FRAMES = 120                # 시작 뒤 이만큼(약 2초) 기다렸다가 연다 (화면 인식 대기)


def win(face):
    return op('/project1/win_' + face)


def _truthy(v):
    return str(v).strip().lower() in ('1', 'true', 'yes', 'on')


def _monitors():
    """[{index, width, height, left, top, primary, name}] (Monitors DAT 기준)"""
    m = op(MON)
    out = []
    if m is None or m.numRows < 2:
        return out
    head = [c.val.strip().lower() for c in m.row(0)]
    for r in range(1, m.numRows):
        d = {head[c]: m[r, c].val for c in range(m.numCols)}
        try:
            idx = int(d.get('index', r - 1))
        except ValueError:
            continue                    # bounds 행 등
        out.append({
            'index': idx,
            'width': d.get('width', '?'), 'height': d.get('height', '?'),
            'left': d.get('left', '?'), 'top': d.get('top', '?'),
            'primary': _truthy(d.get('primary', '0')),
            'name': d.get('description') or d.get('name') or d.get('monitor_name') or '',
        })
    return out


def _mon(idx):
    for d in _monitors():
        if d['index'] == idx:
            return d
    return None


def _desc(d):
    if d is None:
        return '없음'
    return '%sx%s @(%s,%s)%s %s' % (d['width'], d['height'], d['left'], d['top'],
                                    ' [주 모니터]' if d['primary'] else '', d['name'])


def _problem(face):
    """창을 열면 안 되는 이유 (없으면 None)"""
    w = win(face)
    if w is None:
        return 'win_%s 없음 (Scripts/td/output/setup.py 실행)' % face
    idx = int(w.par.display.eval())
    d = _mon(idx)
    if d is None:
        return '화면 %d번이 연결되어 있지 않음' % idx
    if d['primary']:
        return '화면 %d번은 주 모니터(노트북 화면)' % idx
    used = [f for f in FACES if f != face and win(f) is not None and int(win(f).par.display.eval()) == idx]
    if used:
        return '화면 %d번을 %s도 쓰고 있음' % (idx, NAMES[used[0]])
    return None


def monitors():
    ms = _monitors()
    if not ms:
        print('화면 목록 없음 (%s 확인)' % MON)
    for d in ms:
        print('  화면 %d: %s' % (d['index'], _desc(d)))
    return ms


def status():
    for f in FACES:
        w = win(f)
        if w is None:
            print('  %s: win_%s 없음' % (NAMES[f], f))
            continue
        idx = int(w.par.display.eval())
        p = _problem(f)
        print('  %s: %s -> 화면 %d (%s), 창 %s%s' % (
            NAMES[f], w.par.winop.eval(), idx, _desc(_mon(idx)),
            '열림' if getattr(w, 'isOpen', False) else '닫힘',
            '' if p is None else '  !! ' + p))


def assign(**kw):
    for f, idx in kw.items():
        if f not in FACES:
            print('!! 면 이름은 front, side, floor 중 하나:', f)
            continue
        if win(f) is None:
            print('!! win_%s 없음' % f)
            continue
        win(f).par.display = int(idx)
    status()


def open_all(src='', force=False):
    """force=True면 주 모니터/중복 검사를 건너뛴다 (노트북 화면 하나로 시험할 때)"""
    for f in FACES:
        p = _problem(f)
        if p is not None and not (force and win(f) is not None):
            print('  %s 창 건너뜀: %s' % (NAMES[f], p))
            continue
        win(f).par.winopen.pulse()
        print('  %s 창 열기 -> 화면 %d' % (NAMES[f], int(win(f).par.display.eval())))
    if src:
        print('출력 창 열기 (%s)' % src)


def close_all():
    for f in FACES:
        if win(f) is not None:
            win(f).par.winclose.pulse()
    print('출력 창 3개 닫기')


def calib(on=True):
    w = win('floor')
    if w is None:
        print('!! win_floor 없음')
        return
    w.par.winop = CALIB_OUT if on else OUTS['floor']
    if on:
        print('바닥 보정 모드: win_floor <- %s (발 원 보임). 끝나면 calib(False)' % CALIB_OUT)
    else:
        print('바닥 보정 끝: win_floor <- %s' % OUTS['floor'])


def on_start():
    """TD 시작 때 (out_start Execute DAT). 보정 모드로 저장됐어도 원래 출력으로 되돌린 뒤 창을 연다."""
    w = win('floor')
    if w is not None and w.par.winop.eval() != OUTS['floor']:
        calib(False)
    if AUTO_OPEN:
        run("op('/project1/out_ctl').module.open_all('TD 시작')", delayFrames=OPEN_DELAY_FRAMES)
