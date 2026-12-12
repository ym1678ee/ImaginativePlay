# ============================================
#  바다 작업 테스트 합치기 (통합본의 "복사본"에서만)  2026-12-12
#  통합본을 복사한 ocean_test.toe를 TD로 열고 Textport에서 한 줄로 실행:
#
#    exec(open(project.folder + '/Scripts/td/ocean/setup_test.py', encoding='utf-8').read())
#
#  하는 일 (다시 실행하면 ocean_test 컨테이너를 지우고 새로 만든다):
#    /project1/ocean_test (Container COMP) 안에
#      piece<n>(Movie File In) -> fit<n>(캔버스 크기) -> base<n>(디자인 배치) -> move<n>(밀어내기)  x 25
#      bg(배경: assets/ocean_parts/base.jpg가 있으면 그 이미지, 없으면 남색 단색)
#      comp(Composite, Over, 디자인 파일과 같은 입력 순서) -> out(Null)
#      sensor(Constant CHOP, 수동 테스트용, active 0) / motion(Execute DAT, ocean_motion.py)
#    배치는 Scripts/td/ocean/ocean_layout.json (디자인 팀 ocean1.7.toe에서 추출)
#    /project1/ocean_sel (Select TOP) -> bg_floor 입력 1 (바다 쪽): 바다 단계 바닥 배경을 이 작업으로 바꿔 본다
#    floor_out 입력 floor_comp -> bg_floor: 기존 물결 이미지를 끈다 (발판 물결은 조각이 밀려서 표현, RIPPLE_IMAGE로 선택)
#  그 밖의 장면/출력 노드는 건드리지 않는다. 파일 이름에 ocean_test가 없으면 실행하지 않는다 (통합본 보호).
# ============================================
import json as _json
import os as _os


def _ocean_test_setup():
    if 'ocean_test' not in project.name:
        print('!! 중단: 이 파일(%s)은 테스트 복사본이 아님. ocean_test.toe에서만 실행' % project.name)
        return
    D = project.folder + '/Scripts/td/ocean/'
    A = project.folder + '/assets/ocean_parts/'
    lay = _json.load(open(D + 'ocean_layout.json', encoding='utf-8'))
    W, H = lay['canvas']
    warn = []
    missing = [p['file'] for p in lay['pieces'] if not _os.path.exists(A + p['file'])]
    if missing:
        print('!! 중단: assets/ocean_parts/에 없음', sorted(set(missing)))
        return
    if op('/project1/lidar/feet') is None:
        warn.append('/project1/lidar/feet 없음: 라이다 발로는 안 움직임 (sensor 수동 테스트만 가능)')

    P = op('/project1')
    old = P.op('ocean_test')
    if old is not None:
        old.destroy()
    C = P.create(containerCOMP, 'ocean_test')
    C.nodeX, C.nodeY = -800, -1600
    try:
        C.par.w, C.par.h = W // 2, H // 2
    except Exception:
        pass

    def setp(o, **kw):
        for k, v in kw.items():
            try:
                setattr(o.par, k, v)
            except Exception as e:
                warn.append('%s.par.%s 설정 실패: %s' % (o.name, k, e))

    def node(cls, name, x, y):
        o = C.create(cls, name)
        o.nodeX, o.nodeY = x, y
        return o

    ns, last = [], []
    for row, p in enumerate(lay['pieces']):
        n, y = p['n'], -row * 150
        mv = node(moviefileinTOP, 'piece%d' % n, 0, y)
        setp(mv, file=A + p['file'])
        ft = node(fitTOP, 'fit%d' % n, 200, y)
        ft.inputConnectors[0].connect(mv)
        setp(ft, outputresolution='custom', resolutionw=W, resolutionh=H, outputaspect='resolution')
        bs = node(transformTOP, 'base%d' % n, 400, y)
        bs.inputConnectors[0].connect(ft)
        setp(bs, tx=p['tx'], ty=p['ty'], rotate=p['rotate'], sx=p['sx'], sy=p['sy'])
        mo = node(transformTOP, 'move%d' % n, 600, y)
        mo.inputConnectors[0].connect(bs)
        ns.append(n)
        last.append(mo)

    if _os.path.exists(A + lay['background']):
        bg = node(moviefileinTOP, 'bg_img', 600, 150)
        setp(bg, file=A + lay['background'])
        bgf = node(fitTOP, 'bg', 800, 150)
        bgf.inputConnectors[0].connect(bg)
        setp(bgf, outputresolution='custom', resolutionw=W, resolutionh=H, outputaspect='resolution')
        bgnote = '배경 base.jpg'
    else:
        bgf = node(constantTOP, 'bg', 800, 150)
        setp(bgf, colorr=0.08, colorg=0.24, colorb=0.45, outputresolution='custom', resolutionw=W, resolutionh=H)
        bgnote = '배경 이미지(base.jpg)가 없어 남색 단색'
    last.append(bgf)

    cp = node(compositeTOP, 'comp', 900, -1500)
    for i, s in enumerate(last):
        try:
            cp.inputConnectors[i].connect(s)
        except Exception:
            s.outputConnectors[0].connect(cp)
    setp(cp, operand='over')
    out = node(nullTOP, 'out', 1100, -1500)
    out.inputConnectors[0].connect(cp)
    try:
        C.par.top = 'out'
    except Exception:
        pass

    sn = node(constantCHOP, 'sensor', 900, -1800)
    setp(sn, const0name='x', const0value=0.5, const1name='y', const1value=0.5, const2name='active', const2value=0)
    ex = node(executeDAT, 'motion', 1100, -1800)
    ex.text = open(D + 'ocean_motion.py', encoding='utf-8').read()
    C.store('canvas', (W, H))
    C.store('pieces', ns)
    C.store('rot0', {p['n']: p['rotate'] for p in lay['pieces']})   # 기울기 계산용 원래 회전값
    setp(ex, framestart=True, active=True)

    # 바다 단계 바닥 배경으로 연결 (테스트 복사본에서만): bg_floor(Cross)의 바다 쪽 입력 bg_floor_sea -> ocean_sel
    #   다른 컨테이너의 노드는 직접 선으로 못 이으므로 Select TOP으로 가져온다.
    #   되돌리기: op('/project1/bg_floor').inputConnectors[1].connect(op('/project1/bg_floor_sea'))
    bf = op('/project1/bg_floor')
    if bf is None:
        warn.append('/project1/bg_floor 없음: 바닥 장면에 연결하지 못함 (ocean_test/out으로만 보기)')
    else:
        sel = P.op('ocean_sel') or P.create(selectTOP, 'ocean_sel')
        sel.nodeX, sel.nodeY = bf.nodeX - 200, bf.nodeY - 300
        setp(sel, top='/project1/ocean_test/out')
        try:
            bf.inputConnectors[1].connect(sel)
            print('바닥 연결: bg_floor 바다 쪽 입력 <- ocean_sel (= ocean_test/out). 바다 단계가 되면 바닥에 보임')
        except Exception as e:
            warn.append('bg_floor 입력 1 연결 실패: %s' % e)

    # 기존 물결 이미지(ripple_img) 끄기: floor_out 입력을 floor_comp(물결 + 배경) -> bg_floor(배경만)로.
    #   발판 물결은 motion 스크립트가 조각을 밀어서 표현한다 (WAVE). 물결 이미지를 다시 보려면 RIPPLE_IMAGE = True로 다시 설치하거나
    #   op('/project1/floor_out').inputConnectors[0].connect(op('/project1/floor_comp'))
    RIPPLE_IMAGE = False
    fo, fc = op('/project1/floor_out'), op('/project1/floor_comp')
    if fo is not None and bf is not None and fc is not None:
        try:
            fo.inputConnectors[0].connect(fc if RIPPLE_IMAGE else bf)
            print('물결 이미지:', '켬 (floor_out <- floor_comp)' if RIPPLE_IMAGE else '끔 (floor_out <- bg_floor, 발판 물결은 조각이 밀려서 표현)')
        except Exception as e:
            warn.append('floor_out 입력 연결 실패: %s' % e)

    print('ocean_test 준비: 조각 %d개, 캔버스 %dx%d, %s, comp 입력 %d개' % (len(ns), W, H, bgnote, len(cp.inputs)))
    if warn:
        print('!! 확인 필요:')
        for w in warn:
            print('  -', w)
    print("보기: /project1/ocean_test/out 노드를 연다. 바닥 창으로 보려면 op('/project1/win_floor').par.winop = '/project1/ocean_test/out'")


_ocean_test_setup()
