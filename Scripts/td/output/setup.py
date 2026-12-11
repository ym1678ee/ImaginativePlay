# ============================================
#  프로젝터 출력 창 설치 (정면/측면/바닥)  2026-12-12
#  장면 설치(Scripts/td/scene/setup.py)가 끝난 뒤, TD Textport에서 한 줄로 실행:
#
#    exec(open(project.folder + '/Scripts/td/output/setup.py', encoding='utf-8').read())
#
#  하는 일 (여러 번 실행해도 노드가 중복으로 생기지 않음):
#    1. monitors (Monitors DAT): 연결된 화면 목록
#    2. win_front / win_side / win_floor (Window COMP): front_out / side_out / floor_out을 각 프로젝터에 전체 화면으로
#       기준 = Specify Display(화면 번호 display로 지정), 꽉 채움, 테두리 없음, 항상 위, 커서 숨김, 화면 절전 막기,
#       Esc로 안 닫힘 (Shift+Esc는 닫힘)
#       화면 번호는 처음 만들 때만 1, 2, 3으로 넣고 다시 실행해도 바꾸지 않는다 (out_ctl.assign으로 지정)
#    3. out_ctl (Text DAT): 창 열기/닫기, 화면 지정, 바닥 보정 전환 함수
#    4. out_start (Execute DAT): TD를 켜면 창 자동 열기 (보정 모드로 저장됐어도 floor_out으로 되돌림)
#  창은 이 스크립트에서 열지 않는다. 화면 번호를 확인한 뒤 out_ctl.open_all()로 연다.
# ============================================


def _output_setup():
    P = op('/project1')
    D = project.folder + '/Scripts/td/output/'
    warn = []

    def src(name):
        with open(D + name, encoding='utf-8') as f:
            return f.read()

    def setp(o, **kw):
        for k, v in kw.items():
            try:
                setattr(o.par, k, v)
            except Exception as e:
                warn.append('%s.par.%s 설정 실패: %s' % (o.name, k, e))

    def setmenu(o, name, keys):
        """메뉴 파라미터를 이름/표시 이름에 keys 중 하나가 들어간 항목으로 (TD 버전마다 값 이름이 달라서)"""
        p = getattr(o.par, name, None)
        if p is None:
            warn.append('%s.par.%s 없음' % (o.name, name))
            return
        items = list(zip(p.menuNames, p.menuLabels))
        for key in keys:
            for n, l in items:
                if key in n.lower() or key in l.lower():
                    try:
                        p.val = n
                        return
                    except Exception as e:
                        warn.append('%s.par.%s = %s 실패: %s' % (o.name, name, n, e))
                        return
        warn.append('%s.par.%s: %s에 맞는 항목 없음. 메뉴: %s' % (o.name, name, keys, items))

    def get(name, cls, x, y):
        o = P.op(name)
        new = o is None
        if new:
            o = P.create(cls, name)
        o.nodeX, o.nodeY = x, y
        return o, new

    need = ['/project1/front_out', '/project1/side_out', '/project1/floor_out', '/project1/lidar/out']
    missing = [p for p in need if op(p) is None]
    if missing:
        print('!! 중단: 노드가 없음', missing, '-> 장면 설치(Scripts/td/scene/setup.py)를 먼저 실행')
        return

    fo = op('/project1/front_out')
    X0, Y0 = fo.nodeX + 300, fo.nodeY

    # 1. 화면 목록
    mon, _ = get('monitors', monitorsDAT, X0, Y0 + 200)
    print('1. monitors (Monitors DAT) 준비')

    # 2. 창 3개
    outs = {'front': '/project1/front_out', 'side': '/project1/side_out', 'floor': '/project1/floor_out'}
    for i, face in enumerate(('front', 'side', 'floor')):
        w, new = get('win_' + face, windowCOMP, X0, Y0 - i * 150)
        setp(w, winop=outs[face], title='ImaginativePlay ' + face, borders=False, alwaysontop=True,
             blocksleep=True, closeescape=False, winoffsetx=0, winoffsety=0)
        setmenu(w, 'justifyoffsetto', ['specify', 'single'])      # TD 2025: Specify Display
        setmenu(w, 'justifyh', ['center'])
        setmenu(w, 'justifyv', ['center'])
        setmenu(w, 'size', ['fill'])
        setmenu(w, 'cursorvisible', ['hid', 'off', 'never'])
        if new:
            setp(w, display=i + 1)
        print('2. win_%s <- %s, 화면 %d%s' % (face, outs[face], int(w.par.display.eval()),
                                          ' (새로 만듦)' if new else ' (화면 번호 유지)'))

    # 3. 관리 함수
    ctl, _ = get('out_ctl', textDAT, X0 + 200, Y0)
    ctl.text = src('out_ctl.py')
    print('3. out_ctl 준비')

    # 4. 시작 때 자동 열기
    st, _ = get('out_start', executeDAT, X0 + 200, Y0 - 150)
    st.text = src('out_start.py')
    setp(st, start=True, active=True)
    print('4. out_start 준비 (TD 시작 때 창 자동 열기, AUTO_OPEN = %s)' % ctl.module.AUTO_OPEN)

    print('\n화면 목록:')
    ctl.module.monitors()
    print('지금 지정:')
    ctl.module.status()

    if warn:
        print('\n!! 확인 필요:')
        for x in warn:
            print('  -', x)
    else:
        print('\n설치 완료. 화면 번호를 맞추고 열기:')
        print("  m = op('/project1/out_ctl').module")
        print('  m.assign(front=1, side=2, floor=3)   # 위 목록의 번호로')
        print('  m.open_all()')
        print('확인 뒤 Ctrl+S로 저장하세요.')


_output_setup()
