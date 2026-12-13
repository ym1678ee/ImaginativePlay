# ============================================
#  해적 영상 모드 설치 (2026-12-14)
#  해적 단계에서 정면 영상 전체를 해적 영상(idle / hit / fall)으로 바꾼다.
#  assets/temp/에 pirate_idle, pirate_hit, pirate_fall 영상(mp4/mov...)을 넣고 Textport에서 한 줄:
#
#    exec(open(project.folder + '/Scripts/td/scene/pirate_video_setup.py', encoding='utf-8').read())
#
#  하는 일 (여러 번 실행해도 노드가 중복으로 생기지 않음):
#    0. scene_ctl, count_event를 Backup/pirate_video_<시각>/ 에 백업 (정면 연결 상태도 기록)
#    1. pirate_vid_idle / pirate_vid_hit / pirate_vid_fall (Movie File In) -> pirate_vsel (Switch, 0/1/2)
#    2. pirate_vstate (Constant CHOP): pmix(0 = 바다/거실, 1 = 해적 영상), hit_len, fall_len
#    3. front_scene (Cross: 입력 0 front_comp, 입력 1 pirate_vsel, cross = pmix)
#       front_comp -> front_scene -> front_map(비율 맞춤) -> front_out  (front_map이 없으면 front_scene -> front_out)
#       격자(grid.py)가 켜져 있으면 격자를 끌 때 front_scene으로 돌아가게 기억만 바꾼다
#    4. 파일 연결 (relink_assets.py: 배경 + 해적 영상 + 엄마 목소리, hit/fall 길이 읽기)
#    5. scene_ctl, count_event 교체 -> 초기 상태(거실)
#  되돌리기: front_map(없으면 front_out) 입력 0을 front_comp로 다시 연결하고 pirate_vsel을 지우면 이미지 해적으로 돌아간다.
# ============================================
import os as _os
import time as _time


def _pirate_video_setup():
    P = op('/project1')
    D = project.folder + '/Scripts/td/scene/'
    A = project.folder + '/assets/temp/'
    warn = []

    def src(name):
        with open(D + name, encoding='utf-8') as f:
            return f.read()

    def get(name, cls, x, y):
        o = P.op(name)
        if o is None:
            o = P.create(cls, name)
            o.nodeX, o.nodeY = x, y
        return o

    need = ['/project1/front_comp', '/project1/front_out', '/project1/scene_ctl', '/project1/count_event']
    missing = [p for p in need if op(p) is None]
    if missing:
        print('!! 중단: 노드가 없음', missing, '-> setup.py 먼저')
        return

    rg = dict(globals())
    rg['_RELINK_SKIP_RUN'] = True
    exec(src('relink_assets.py'), rg)                       # 함수만 불러오기
    nofile = ['pirate_' + n for n in ('idle', 'hit', 'fall') if rg['_find_asset'](A, 'pirate_' + n, rg['VIDEO_EXT']) is None]
    if nofile:
        print('!! 중단: assets/temp/에 영상이 없음', nofile, '(확장자 mp4/mov 등 자유)')
        return

    fc, fo, fm = P.op('front_comp'), P.op('front_out'), P.op('front_map')

    # 0. 백업
    bk = project.folder + '/Backup/pirate_video_' + _time.strftime('%Y%m%d_%H%M%S')
    _os.makedirs(bk, exist_ok=True)
    for n in ('scene_ctl', 'count_event'):
        with open(bk + '/%s.txt' % n, 'w', encoding='utf-8') as f:
            f.write(P.op(n).text)
    with open(bk + '/wiring.txt', 'w', encoding='utf-8') as f:
        for o in (fo, fm):
            if o is not None:
                f.write('%s inputs: %s\n' % (o.name, [i.path for i in o.inputs]))
                if o.fetch('grid_src', None):
                    f.write('%s grid_src: %s\n' % (o.name, o.fetch('grid_src')))
    print('0. 백업:', bk)

    # 1. 영상 3개 -> 선택
    X0, Y0 = fc.nodeX, fc.nodeY - 350
    vids = []
    for i, n in enumerate(('idle', 'hit', 'fall')):
        vids.append(get('pirate_vid_' + n, moviefileinTOP, X0 - 400, Y0 - i * 130))
    vs = get('pirate_vsel', switchTOP, X0 - 200, Y0 - 130)
    for i, v in enumerate(vids):
        if len(vs.inputs) <= i or vs.inputs[i] != v:
            vs.inputConnectors[i].connect(v)
    vs.par.index = 0
    print('1. pirate_vid_idle / hit / fall -> pirate_vsel (0 idle, 1 hit, 2 fall)')

    # 2. 상태
    st = P.op('pirate_vstate')
    if st is None:
        st = get('pirate_vstate', constantCHOP, X0 - 200, Y0 - 300)
        st.par.const1value, st.par.const2value = 1.5, 5.0          # 길이 기본값 (파일에서 읽으면 덮어씀)
    st.par.const0name, st.par.const1name, st.par.const2name = 'pmix', 'hit_len', 'fall_len'
    st.par.const0value = 0
    print('2. pirate_vstate (pmix, hit_len, fall_len)')

    # 3. 정면 합성
    fs = get('front_scene', crossTOP, fc.nodeX + 100, fc.nodeY - 180)
    if len(fs.inputs) < 1 or fs.inputs[0] != fc:
        fs.inputConnectors[0].connect(fc)
    if len(fs.inputs) < 2 or fs.inputs[1] != vs:
        fs.inputConnectors[1].connect(vs)
    fs.par.cross.expr = "op('/project1/pirate_vstate')['pmix']"
    fs.par.cross.mode = ParMode.EXPRESSION
    fs.par.outputresolution, fs.par.resolutionw, fs.par.resolutionh = 'custom', 1280, 720   # Cross는 입력 1 크기를 따름 (정지한 해적 영상 128x128)
    tgt = fm if fm is not None else fo
    if tgt.fetch('grid_src', None):                 # 격자 켜짐: 끌 때 front_scene으로 돌아가게
        tgt.store('grid_src', fs.path)
        print('3. 격자가 켜져 있음 -> grid(False) 하면 %s 입력이 front_scene으로 돌아감' % tgt.name)
    else:
        cur = tgt.inputs[0] if tgt.inputs else None
        if cur not in (fc, fs):
            warn.append('%s 입력 0이 front_comp가 아니었음 (%s) -> front_scene으로 바꿈. 백업 wiring.txt 참고'
                        % (tgt.name, cur.path if cur else None))
        tgt.inputConnectors[0].connect(fs)
        print('3. front_comp -> front_scene -> %s%s' % (tgt.name, ' -> front_out' if fm is not None else ''))
    if fm is not None and (not fo.inputs or fo.inputs[0] != fm):
        warn.append('front_out 입력이 front_map이 아님 (%s)' % (fo.inputs[0].path if fo.inputs else None))

    # 4. 파일 연결
    print('4. 파일 연결 (assets/temp/):')
    warn.extend(rg['_relink_assets']())
    print('   hit 길이 %.2f초, fall 길이 %.2f초' % (st['hit_len'].eval(), st['fall_len'].eval()))
    res = set()
    for v in vids:
        try:
            v.cook(force=True)
            res.add((v.width, v.height))
        except Exception:
            pass
    if len(res) > 1:
        warn.append('해적 영상 해상도가 서로 다름 %s -> 같은 크기로 맞추는 게 안전' % sorted(res))

    # 5. 스크립트 교체 + 초기화
    P.op('scene_ctl').text = src('scene_ctl.py')
    P.op('count_event').text = src('count_event.py')
    P.op('scene_ctl').module.init('해적 영상 설치')
    print('5. scene_ctl, count_event 교체, 거실로 초기화 (해적 영상 모드: %s)' % P.op('scene_ctl').module.pvideo())

    if warn:
        print('\n!! 확인 필요:')
        for w in warn:
            print('  -', w)
    else:
        print('\n설치 완료. P 키로 해적 영상 확인 -> 스윙 1, 2회 hit, 3회 fall -> O 키로 거실. 괜찮으면 Ctrl+S')


_pirate_video_setup()
