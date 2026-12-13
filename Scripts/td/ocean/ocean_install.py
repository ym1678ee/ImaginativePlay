# ============================================
#  디자인 팀 바다 조각(ocean1.8)을 통합본 바닥에 넣기  2026-12-14
#  Textport 한 줄:
#    exec(open(project.folder + '/Scripts/td/ocean/ocean_install.py', encoding='utf-8').read())
#
#  하는 일 (다시 실행하면 /project1/ocean을 지우고 새로 만든다):
#    0. 바닥 연결 상태를 Backup/ocean_<시각>/wiring.txt에 기록
#    1. /project1/ocean (Container COMP): ocean_net_18.json (ocean1.8.toe에서 추출)대로 노드 92개를 그대로 만든다
#       movie<n> -> fit<n>(또는 transform1) -> base<n>(배치) -> move<n>(움직임) -> comp1(Over) -> fit26 -> final
#       이미지는 assets/ocean_parts2/에서 같은 파일 이름으로 찾는다.
#       배경 base.jpg(moviefilein1)는 넣지 않는다 -> 투명 배경 (아래 바다 영상이 보이게)
#    2. 움직임: motion (Execute DAT, ocean_motion.py: 라이다 발 밀림 + 발판 물결 + 대기 출렁임), sensor(수동 시험용, 꺼짐)
#       디자인 팀 execute1(마우스 한 점, 좌우만)은 쓰지 않는다
#    3. 바닥 합성: ocean_sel(Select TOP, ocean/final) 위 / bg_floor_sea(바다 영상) 아래 -> ocean_floor(Over, 1280x720)
#       -> bg_floor 입력 1 (바다 쪽). 거실 쪽은 그대로
#    4. 빛 링 물결 끄기: floor_out <- bg_floor (floor_comp/물결 이미지를 거치지 않음)
#  되돌리기:
#    op('/project1/bg_floor').inputConnectors[1].connect(op('/project1/bg_floor_sea'))
#    op('/project1/floor_out').inputConnectors[0].connect(op('/project1/floor_comp'))
#    op('/project1/ocean').destroy(); op('/project1/ocean_floor').destroy(); op('/project1/ocean_sel').destroy()
# ============================================
import json as _json
import os as _os
import time as _time


def _ocean_install():
    P = op('/project1')
    D = project.folder + '/Scripts/td/ocean/'
    A = project.folder + '/assets/ocean_parts2/'
    net = _json.load(open(D + 'ocean_net_18.json', encoding='utf-8'))
    W, H = net['canvas']
    warn = []

    need = ['/project1/bg_floor', '/project1/bg_floor_sea', '/project1/floor_out']
    miss = [p for p in need if op(p) is None]
    if miss:
        print('!! 중단: 노드가 없음', miss, '(scene/setup.py 먼저)')
        return
    files = [_os.path.basename(n['par']['file'].replace('\\', '/')) for n in net['nodes']
             if 'file' in n['par'] and n['name'] != net['background_node']]
    nofile = sorted(f for f in set(files) if not _os.path.exists(A + f))
    if nofile:
        print('!! 중단: assets/ocean_parts2/에 없음', nofile)
        return

    # 0. 기록
    bk = project.folder + '/Backup/ocean_' + _time.strftime('%Y%m%d_%H%M%S')
    _os.makedirs(bk, exist_ok=True)
    with open(bk + '/wiring.txt', 'w', encoding='utf-8') as f:
        for p in ('bg_floor', 'floor_out', 'floor_comp', 'ocean_floor'):
            o = P.op(p)
            if o is not None:
                f.write('%s inputs: %s\n' % (p, [i.path for i in o.inputs]))
    print('0. 연결 기록:', bk)

    # 1. 네트워크
    old = P.op('ocean')
    if old is not None:
        old.destroy()
    C = P.create(containerCOMP, 'ocean')
    bf = op('/project1/bg_floor')
    C.nodeX, C.nodeY = bf.nodeX - 600, bf.nodeY - 450
    try:
        C.par.w, C.par.h = W // 2, H // 2
    except Exception:
        pass

    made, badpar = {}, []
    for n in net['nodes']:
        if n['name'] == net['background_node']:
            continue
        cls = {'TOP:transform': transformTOP, 'TOP:fit': fitTOP, 'TOP:null': nullTOP,
               'TOP:moviefilein': moviefileinTOP, 'TOP:comp': compositeTOP}.get(n['type'])
        if cls is None:
            warn.append('모르는 노드 종류 %s (%s)' % (n['type'], n['name']))
            continue
        o = C.create(cls, n['name'])
        o.nodeX, o.nodeY = n['xy']
        for k, v in n['par'].items():
            if k == 'file':
                v = A + _os.path.basename(v.replace('\\', '/'))
            p = getattr(o.par, k, None)
            if p is None:
                badpar.append('%s.%s' % (n['name'], k))
                continue
            try:
                if p.isToggle:
                    p.val = bool(int(float(v)))
                elif p.isMenu or p.isString or p.isOP:
                    p.val = v
                elif p.isInt:
                    p.val = int(float(v))
                else:
                    p.val = float(v)
            except Exception as e:
                badpar.append('%s.%s=%s (%s)' % (n['name'], k, v, e))
        made[n['name']] = o
    for n in net['nodes']:
        o = made.get(n['name'])
        if o is None:
            continue
        ins = [s for s in n['inputs'] if s != net['background_node']]
        for i, s in enumerate(ins):
            if s in made:
                o.inputConnectors[i].connect(made[s])
            else:
                warn.append('%s 입력 %d: %s 없음' % (n['name'], i, s))
    final = made.get(net['out'])
    try:
        C.par.top = net['out']
    except Exception:
        pass
    print('1. ocean: 노드 %d개 (배경 base.jpg 제외, 투명 배경). 캔버스 %dx%d' % (len(made), W, H))
    if badpar:
        print('   이 TD에 없는 파라미터라 건너뜀:', ', '.join(badpar))

    # 2. 움직임
    pieces = sorted(int(k[4:]) for k in made if k.startswith('move') and k[4:].isdigit())
    sn = C.create(constantCHOP, 'sensor')
    sn.nodeX, sn.nodeY = 1700, -700
    sn.par.const0name, sn.par.const0value = 'x', 0.5
    sn.par.const1name, sn.par.const1value = 'y', 0.5
    sn.par.const2name, sn.par.const2value = 'active', 0
    ex = C.create(executeDAT, 'motion')
    ex.nodeX, ex.nodeY = 1900, -700
    ex.text = open(D + 'ocean_motion.py', encoding='utf-8').read()
    C.store('canvas', (W, H))
    C.store('pieces', pieces)
    sq = made['comp1'].inputs[0] if made.get('comp1') is not None and made['comp1'].inputs else None
    try:
        sq.cook(force=True)
        kx = float(sq.width) / W * (float(H) / sq.height)     # fit26(세로 맞춤): 정사각형 1280 -> 가운데 640폭 = 2배
    except Exception:
        kx = 2.0
    C.store('kxy', (kx, 1.0))
    C.store('rot0', {n: made['base%d' % n].par.rotate.eval() for n in pieces if 'base%d' % n in made})
    ex.par.framestart = True
    ex.par.active = True
    print('2. 움직임: 조각 %d개 (라이다 발 밀림, 발판 물결, 대기 출렁임), 좌표 배율 %.2f' % (len(pieces), kx))

    # 3. 바닥 합성 (바다 영상 위에 조각)
    sel = P.op('ocean_sel') or P.create(selectTOP, 'ocean_sel')
    sel.nodeX, sel.nodeY = bf.nodeX - 400, bf.nodeY - 300
    sel.par.top = '/project1/ocean/' + net['out']
    of = P.op('ocean_floor') or P.create(overTOP, 'ocean_floor')
    of.nodeX, of.nodeY = bf.nodeX - 200, bf.nodeY - 300
    of.inputConnectors[0].connect(sel)
    of.inputConnectors[1].connect(op('/project1/bg_floor_sea'))
    for k, v in (('prefit', 'fill'), ('outputresolution', 'custom'), ('resolutionw', 1280), ('resolutionh', 720)):
        try:
            setattr(of.par, k, v)
        except Exception as e:
            warn.append('ocean_floor.par.%s 설정 실패: %s' % (k, e))
    bf.inputConnectors[1].connect(of)
    print('3. 바닥: ocean(조각) 위 / bg_floor_sea(바다 영상) 아래 -> ocean_floor -> bg_floor 바다 쪽')

    # 4. 빛 링 물결 끄기
    if P.op('floor_ripple_gate') is not None and P.op('floor_comp') is not None:
        op('/project1/floor_out').inputConnectors[0].connect(P.op('floor_comp'))
        print('4. 빛 파형: 처음 밟을 때만 (floor_ripple_gate, ripple_gate_setup.py)')
    else:
        op('/project1/floor_out').inputConnectors[0].connect(bf)
        print('4. 빛 링 물결 끔: floor_out <- bg_floor (처음 밟을 때만 켜려면 scene/ripple_gate_setup.py)')

    try:
        final.cook(force=True)
        print('   ocean/final %dx%d' % (final.width, final.height))
    except Exception as e:
        warn.append('final 확인 실패: %s' % e)
    if warn:
        print('\n!! 확인 필요:')
        for w in warn:
            print('  -', w)
    else:
        print('\n설치 완료. S 키(바다)로 바닥 확인 -> 걸어 보기 -> FPS 확인 -> Ctrl+S')


_ocean_install()
