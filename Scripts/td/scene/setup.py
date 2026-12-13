# ============================================
#  장면 흐름 설치 (거실 -> 바다 -> 해적 -> 엔딩 -> 거실)  2026-12-12
#  TD Textport에서 한 줄로 실행:
#
#    exec(open(project.folder + '/Scripts/td/scene/setup.py', encoding='utf-8').read())
#
#  하는 일 (여러 번 실행해도 노드가 중복으로 생기지 않음):
#    0. 바꿀 스크립트(swing_logic, count_event, lidar/zone_handler, 이전 pirate_gate_ctl)를 Backup/scene_날짜시각/ 에 백업
#    1. 상태: scene_state(stage, t, ready), scene_mix(mix), scene_ctl(Text DAT), scene_tick(Execute DAT)
#    2. 배경: 면마다 bg_<면>_living, bg_<면>_sea (Movie File In) -> bg_<면> (Cross TOP, cross = scene_mix)
#       파일은 4-1에서 relink_assets.py로 연결 (확장자 자유, 영상 우선, 영상이면 Sequential + 반복)
#    3. 정면: pirate_switch -> pirate_level(Level, 투명도 = scene_mix) -> front_comp(기존 over 복사) 위 / bg_front 아래 -> front_out
#       측면: bg_side -> side_out
#       바닥: lidar/ripple_img(물결만, 발 원 제외) 위 / bg_floor 아래 -> floor_comp -> floor_out
#    4. 엄마 목소리: mom_voice (Audio Play CHOP, 없으면 Audio File In + Audio Device Out)
#    5. 스크립트 교체: swing_logic, count_event, lidar/zone_handler
#    6. 스태프 키: pirate_keys Keys = "s p o" + scene_keys_exec. 이전 게이트 노드(pirate_gate, pirate_gate_ctl, pirate_keys_exec) 삭제
#    7. 초기 상태: 거실, 다음 체험 대기
#  기존 wall_out/over/sea_loop2는 건드리지 않는다 (더 이상 출력에 쓰지 않음).
#  over는 front_comp가 없을 때 복사 원본으로만 필요하다. front_comp가 생긴 뒤에는 wall_out/over/sea_loop2를 지워도 된다.
#  이미지/소리 파일: assets/temp/ (Scripts/td/scene/make_temp_assets.py로 생성, 실제 에셋은 같은 이름으로 덮어쓰기)
# ============================================
import os as _os
import time as _time


def _scene_setup():
    P = op('/project1')
    D = project.folder + '/Scripts/td/scene/'
    A = project.folder + '/assets/temp/'
    warn = []
    MIXEXPR = "op('/project1/scene_mix')['mix']"

    def src(name):
        with open(D + name, encoding='utf-8') as f:
            return f.read()

    def setp(o, **kw):
        for k, v in kw.items():
            try:
                setattr(o.par, k, v)
            except Exception as e:
                warn.append('%s.par.%s 설정 실패: %s' % (o.name, k, e))

    def setexpr(o, name, expr):
        try:
            p = getattr(o.par, name)
            p.expr = expr
            p.mode = ParMode.EXPRESSION
        except Exception as e:
            warn.append('%s.par.%s 식 설정 실패: %s' % (o.name, name, e))

    def get(name, cls, x, y):
        o = P.op(name)
        if o is None:
            o = P.create(cls, name)
        o.nodeX, o.nodeY = x, y
        return o

    def wire(dst, srcs):
        for i, s in enumerate(srcs):
            try:
                if len(dst.inputs) > i and dst.inputs[i] == s:
                    continue
                dst.inputConnectors[i].connect(s)
            except Exception as e:
                warn.append('%s 입력 %d <- %s 연결 실패: %s' % (dst.name, i, s.name if s else None, e))

    need = ['/project1/swing_logic', '/project1/count_event', '/project1/lidar/zone_handler',
            '/project1/pirate_switch', '/project1/swing_out', '/project1/lidar/ripple_img']
    if op('/project1/front_comp') is None:
        need.append('/project1/over')        # front_comp를 처음 만들 때만 over를 복사 원본으로 쓴다
    missing = [p for p in need if op(p) is None]
    if missing:
        print('!! 중단: 노드가 없음', missing)
        return
    # 파일 연결은 relink_assets.py가 맡는다 (확장자 자유, 영상 우선, 영상이면 재생 설정)
    rg = dict(globals())
    rg['_RELINK_SKIP_RUN'] = True
    bases = ['living_front', 'living_side', 'living_floor', 'sea_front', 'sea_side', 'sea_floor']
    exec(src('relink_assets.py'), rg)                                         # 함수만 불러오기
    allx = rg['VIDEO_EXT'] + rg['IMAGE_EXT']
    nofile = [b for b in bases if rg['_find_asset'](A, b, allx) is None]
    if rg['_find_asset'](A, 'mom_voice', rg['AUDIO_EXT']) is None:
        nofile.append('mom_voice')
    if nofile:
        print('!! 중단: assets/temp/에 파일이 없음', nofile, '-> python Scripts/td/scene/make_temp_assets.py 먼저 실행')
        return

    sw = op('/project1/pirate_switch')
    X0, Y0 = sw.nodeX, sw.nodeY - 700           # 새 노드는 pirate_switch 아래쪽에 모은다

    # 0. 백업
    bk = project.folder + '/Backup/scene_' + _time.strftime('%Y%m%d_%H%M%S')
    _os.makedirs(bk, exist_ok=True)
    for p in ['/project1/swing_logic', '/project1/count_event', '/project1/lidar/zone_handler', '/project1/pirate_gate_ctl']:
        if op(p) is not None:
            with open(bk + '/' + op(p).name + '.txt', 'w', encoding='utf-8') as f:
                f.write(op(p).text)
    print('0. 백업:', bk)

    # 1. 상태
    st = get('scene_state', constantCHOP, X0, Y0)
    setp(st, const0name='stage', const1name='t', const2name='ready')
    mx = get('scene_mix', constantCHOP, X0, Y0 - 150)
    setp(mx, const0name='mix', const0value=0)
    ctl = get('scene_ctl', textDAT, X0 + 200, Y0)
    ctl.text = src('scene_ctl.py')
    tk = get('scene_tick', executeDAT, X0 + 200, Y0 - 150)
    tk.text = src('scene_tick.py')
    setp(tk, framestart=True, active=True)
    print('1. 상태 노드 준비 (scene_state, scene_mix, scene_ctl, scene_tick)')

    # 2. 배경 (면마다 거실/바다 -> Cross)
    bgs = {}
    for i, face in enumerate(('front', 'side', 'floor')):
        x = X0 + 450 + i * 450
        lv = get('bg_%s_living' % face, moviefileinTOP, x, Y0)
        se = get('bg_%s_sea' % face, moviefileinTOP, x, Y0 - 150)
        cr = get('bg_%s' % face, crossTOP, x + 200, Y0 - 75)
        wire(cr, [lv, (P.op('ocean_floor') if face == 'floor' else None) or se])   # 바다 조각(ocean_install.py)을 넣었으면 유지
        setexpr(cr, 'cross', MIXEXPR)
        setp(cr, outputresolution='custom', resolutionw=1280, resolutionh=720)   # Cross는 입력 1(바다) 크기를 따름. 바다 영상이 정지 중이면 128x128이 됨 (12/14)
        bgs[face] = cr
    print('2. 배경 3면 준비 (거실 <-> 바다, scene_mix로 전환)')

    # 3. 면별 출력
    none = P.op('pirate_none')
    if none is None:
        none = P.create(constantTOP, 'pirate_none')
        setp(none, colorr=0, colorg=0, colorb=0, alpha=0)
        none.nodeX, none.nodeY = sw.nodeX - 200, sw.nodeY - 200
    if none not in sw.inputs:
        try:
            sw.inputConnectors[len(sw.inputs)].connect(none)
        except Exception:
            none.outputConnectors[0].connect(sw)
    idx = sw.inputs.index(none) if none in sw.inputs else -1
    if idx != ctl.module.HIDDEN_INDEX:
        warn.append('pirate_none이 pirate_switch 입력 %d번 (HIDDEN_INDEX %d와 다름)' % (idx, ctl.module.HIDDEN_INDEX))

    lvl = get('pirate_level', levelTOP, X0 + 450, Y0 - 400)
    wire(lvl, [sw])
    setexpr(lvl, 'opacity', MIXEXPR)
    fc = P.op('front_comp')
    if fc is None:
        fc = P.copy(op('/project1/over'), name='front_comp')     # 해적 크기/위치 설정을 기존 over에서 그대로 가져옴
    fc.nodeX, fc.nodeY = X0 + 650, Y0 - 400
    wire(fc, [lvl, bgs['front']])
    fo = get('front_out', nullTOP, X0 + 850, Y0 - 400)
    wire(fo, [P.op('front_map') or P.op('front_scene') or fc])     # 비율 맞춤(front_map), 해적 영상(front_scene)을 했으면 유지

    so = get('side_out', nullTOP, X0 + 850, Y0 - 550)
    wire(so, [P.op('side_map') or bgs['side']])

    rp = get('floor_ripple', selectTOP, X0 + 450, Y0 - 700)
    setp(rp, top='/project1/lidar/ripple_img')
    flc = get('floor_comp', overTOP, X0 + 650, Y0 - 700)
    wire(flc, [P.op('floor_ripple_gate') or rp, P.op('floor_map') or bgs['floor']])   # 빛 파형 gate(ripple_gate_setup.py)가 있으면 유지     # 바닥 비율 맞춤(aspect('floor'))을 했으면 유지
    setp(flc, prefit='fill', outputresolution='custom', resolutionw=1280, resolutionh=720)
    flo = get('floor_out', nullTOP, X0 + 850, Y0 - 700)
    wire(flo, [bgs['floor'] if (P.op('ocean') is not None and P.op('floor_ripple_gate') is None) else flc])   # 바다 조각만 있으면 빛 링 물결 끔, gate가 있으면 처음 밟을 때만
    print('3. 출력 준비: front_out(배경+해적), side_out(배경), floor_out(배경+물결, 발 원 없음)')

    # 4. 엄마 목소리
    mv = P.op('mom_voice')
    if mv is None:
        try:
            mv = P.create(audioplayCHOP, 'mom_voice')
        except Exception:
            mv = None
    if mv is not None and mv.OPType == 'audioplayCHOP':
        how = 'Audio Play CHOP'
    else:
        if mv is None:
            mv = P.create(audiofileinCHOP, 'mom_voice')
        setp(mv, playmode='sequential', repeat='off')
        dev = get('mom_voice_out', audiodeviceoutCHOP, X0 + 200, Y0 - 1000)
        wire(dev, [mv])
        how = 'Audio File In + Audio Device Out'
    mv.nodeX, mv.nodeY = X0, Y0 - 1000
    pulses = [p.name for p in mv.pars() if p.isPulse]
    print('4. 엄마 목소리 준비 (%s, 재생 펄스: %s)' % (how, pulses))
    if not any(p in pulses for p in ('trigger', 'play', 'cuepulse')):
        warn.append('mom_voice에 trigger/play/cuepulse 펄스가 없음 -> 소리가 안 날 수 있음. 노드 타입을 알려 주세요')

    # 4-1. 파일 연결 (배경 6개 + 엄마 목소리)
    print('4-1. 파일 연결 (assets/temp/, 영상 우선):')
    warn.extend(rg['_relink_assets']())

    # 5. 스크립트 교체
    op('/project1/swing_logic').text = src('swing_logic.py')
    op('/project1/count_event').text = src('count_event.py')
    op('/project1/lidar/zone_handler').text = src('zone_handler.py')
    print('5. swing_logic, count_event, lidar/zone_handler 교체')

    # 6. 스태프 키 + 이전 게이트 정리
    k = get('pirate_keys', keyboardinCHOP, X0, Y0 - 1200)
    setp(k, keys='s p o')
    x = get('scene_keys_exec', chopexecuteDAT, X0 + 200, Y0 - 1200)
    x.text = src('scene_keys_exec.py')
    setp(x, chop='pirate_keys', channel='*', offtoon=True, ontooff=False,
         whileon=False, whileoff=False, valuechange=False)
    for old in ('pirate_keys_exec', 'pirate_gate_ctl', 'pirate_gate'):
        if P.op(old) is not None:
            P.op(old).destroy()
            print('   이전 게이트 노드 삭제:', old)
    try:
        k.cook(force=True)
        print('6. 스태프 키 준비. pirate_keys 채널:', [ch.name for ch in k.chans()], '(순서대로 S 바다, P 해적, O 거실)')
    except Exception as e:
        warn.append('pirate_keys 확인 실패: %s' % e)

    # 7. 초기 상태
    ctl.module.init('설치')
    print('7. 초기 상태: 거실 (stage %d, mix %.1f)' % (ctl.module.stage(), ctl.module.mix()))

    if warn:
        print('\n!! 확인 필요:')
        for w in warn:
            print('  -', w)
    else:
        print('\n설치 완료. front_out / side_out / floor_out을 확인하고 Ctrl+S로 저장하세요.')


_scene_setup()
