# ============================================
#  처음 발판을 밟았을 때만 빛 파형 (2026-12-14)
#  Textport 한 줄:
#    exec(open(project.folder + '/Scripts/td/scene/ripple_gate_setup.py', encoding='utf-8').read())
#  하는 일:
#    1. ripple_gate (Constant CHOP, gate 0~1): scene_ctl.tick()이 거실 단계 + 처음 밟은 뒤 FIRST_RIPPLE_S(2.6초) 동안 1, 그 밖에 0
#    2. floor_ripple_gate (Cross TOP): 입력 0 ripple_none(투명) / 입력 1 floor_ripple(빛 파형), cross = gate
#       floor_comp 입력 0 <- floor_ripple_gate  (premultiplied 이미지라 Cross로 섞어야 완전히 사라짐)
#    3. floor_out <- floor_comp (빛 파형 + 바닥 배경). 바다/해적 단계에서는 gate 0이라 조각 일렁임만 보임
#    4. scene_ctl 교체 (gate 계산 포함)
#  되돌리기(빛 파형 항상 끔): op('/project1/floor_out').inputConnectors[0].connect(op('/project1/bg_floor'))
# ============================================


def _ripple_gate_setup():
    P = op('/project1')
    D = project.folder + '/Scripts/td/scene/'
    need = ['floor_ripple', 'floor_comp', 'floor_out', 'scene_ctl']
    miss = [n for n in need if P.op(n) is None]
    if miss:
        print('!! 중단: 노드가 없음', miss, '(setup.py 먼저)')
        return
    rp, fc, fo = P.op('floor_ripple'), P.op('floor_comp'), P.op('floor_out')

    g = P.op('ripple_gate') or P.create(constantCHOP, 'ripple_gate')
    g.nodeX, g.nodeY = rp.nodeX, rp.nodeY - 300
    g.par.const0name = 'gate'
    g.par.const0value = 1

    none = P.op('ripple_none') or P.create(constantTOP, 'ripple_none')
    none.nodeX, none.nodeY = rp.nodeX, rp.nodeY - 150
    none.par.colorr, none.par.colorg, none.par.colorb, none.par.alpha = 0, 0, 0, 0
    none.par.outputresolution, none.par.resolutionw, none.par.resolutionh = 'custom', 1280, 720

    x = P.op('floor_ripple_gate') or P.create(crossTOP, 'floor_ripple_gate')
    x.nodeX, x.nodeY = rp.nodeX + 100, rp.nodeY - 75
    x.inputConnectors[0].connect(none)
    x.inputConnectors[1].connect(rp)
    x.par.cross.expr = "op('/project1/ripple_gate')['gate']"
    x.par.cross.mode = ParMode.EXPRESSION
    x.par.outputresolution, x.par.resolutionw, x.par.resolutionh = 'custom', 1280, 720
    print('1-2. ripple_gate, ripple_none, floor_ripple_gate (빛 파형 켜고 끄기)')

    fc.inputConnectors[0].connect(x)
    fo.inputConnectors[0].connect(fc)
    print('3. floor_comp 입력 0 <- floor_ripple_gate, floor_out <- floor_comp')

    with open(D + 'scene_ctl.py', encoding='utf-8') as f:
        P.op('scene_ctl').text = f.read()
    m = P.op('scene_ctl').module
    print('4. scene_ctl 교체 (FIRST_RIPPLE_S %.1f초, 지금 단계 %d)' % (m.FIRST_RIPPLE_S, m.stage()))
    print('\n설치 완료. O 키(거실) -> 발판 밟기: 빛 파형 + 바다 전환 -> 바다에서 다시 밟기: 조각 일렁임만. 괜찮으면 Ctrl+S')


_ripple_gate_setup()
