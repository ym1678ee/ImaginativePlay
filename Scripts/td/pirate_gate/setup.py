# ============================================
#  해적 등장 게이트 설치 (TD Textport에서 한 줄로 실행)
#
#    exec(open(project.folder + '/Scripts/td/pirate_gate/setup.py', encoding='utf-8').read())
#
#  하는 일 (여러 번 실행해도 노드가 중복으로 생기지 않음):
#    0. 기존 swing_logic, count_event, lidar/zone_handler 내용을 Backup/gate_날짜시각/ 에 백업
#    1. /project1/pirate_gate (Constant CHOP: armed, t) 생성
#    2. /project1/pirate_gate_ctl (Text DAT) 생성, 내용 = pirate_gate_ctl.py
#    3. /project1/pirate_none (Constant TOP, 투명) 생성 -> pirate_switch 다음 입력(4번)에 연결
#    4. swing_logic, count_event, lidar/zone_handler 내용을 이 폴더의 파일로 교체
#    5. 스태프 키: pirate_keys (Keyboard In CHOP, P/O) + pirate_keys_exec (CHOP Execute)
#    6. 초기 상태: 횟수 0, 문 닫힘(바다만)
#  되돌리기: Backup/gate_*/ 의 txt 내용을 각 DAT에 다시 붙여 넣고 pirate_switch Index를 0으로.
# ============================================
import os as _os
import time as _time


def _gate_setup():
    P = op('/project1')
    D = project.folder + '/Scripts/td/pirate_gate/'
    warn = []

    def src(name):
        with open(D + name, encoding='utf-8') as f:
            return f.read()

    def place(o, ref, dx, dy):
        o.nodeX, o.nodeY = ref.nodeX + dx, ref.nodeY + dy

    def setp(o, **kw):
        for k, v in kw.items():
            try:
                setattr(o.par, k, v)
            except Exception as e:
                warn.append('%s.par.%s 설정 실패: %s' % (o.name, k, e))

    sw = op('/project1/pirate_switch')
    targets = ['/project1/swing_logic', '/project1/count_event', '/project1/lidar/zone_handler']
    missing = [p for p in targets + ['/project1/pirate_switch', '/project1/swing_out'] if op(p) is None]
    if missing:
        print('!! 중단: 노드가 없음', missing)
        return

    # 0. 백업
    bk = project.folder + '/Backup/gate_' + _time.strftime('%Y%m%d_%H%M%S')
    _os.makedirs(bk, exist_ok=True)
    for p in targets:
        with open(bk + '/' + op(p).name + '.txt', 'w', encoding='utf-8') as f:
            f.write(op(p).text)
    print('0. 백업:', bk)

    # 1. 상태 노드
    g = P.op('pirate_gate') or P.create(constantCHOP, 'pirate_gate')
    setp(g, const0name='armed', const0value=0, const1name='t', const1value=0)
    place(g, sw, 0, -200)
    print('1. pirate_gate 준비')

    # 2. 제어 모듈
    c = P.op('pirate_gate_ctl') or P.create(textDAT, 'pirate_gate_ctl')
    c.text = src('pirate_gate_ctl.py')
    place(c, sw, 200, -200)
    mod = c.module
    print('2. pirate_gate_ctl 준비 (ARM_ZONE=%d, ARM_TIMEOUT=%.0f초)' % (mod.ARM_ZONE, mod.ARM_TIMEOUT))

    # 3. 투명 이미지 -> pirate_switch 다음 입력
    n = P.op('pirate_none') or P.create(constantTOP, 'pirate_none')
    setp(n, colorr=0, colorg=0, colorb=0, alpha=0)
    place(n, sw, -200, -200)
    if n not in sw.inputs:
        try:
            sw.inputConnectors[len(sw.inputs)].connect(n)
        except Exception:
            n.outputConnectors[0].connect(sw)
    idx = sw.inputs.index(n) if n in sw.inputs else -1
    if idx == mod.HIDDEN_INDEX:
        print('3. pirate_none -> pirate_switch 입력 %d (바다만) OK' % idx)
    else:
        warn.append('pirate_none 입력 번호 %d != HIDDEN_INDEX %d. pirate_gate_ctl.py의 HIDDEN_INDEX를 %d로 고치고 다시 실행'
                    % (idx, mod.HIDDEN_INDEX, idx))

    # 4. 스크립트 교체
    op('/project1/swing_logic').text = src('swing_logic.py')
    op('/project1/count_event').text = src('count_event.py')
    op('/project1/lidar/zone_handler').text = src('zone_handler.py')
    print('4. swing_logic, count_event, lidar/zone_handler 교체')

    # 5. 스태프 키
    k = P.op('pirate_keys') or P.create(keyboardinCHOP, 'pirate_keys')
    setp(k, keys='p o')
    place(k, sw, 0, -400)
    x = P.op('pirate_keys_exec') or P.create(chopexecuteDAT, 'pirate_keys_exec')
    x.text = src('pirate_keys_exec.py')
    setp(x, chop='pirate_keys', channel='*', offtoon=True, ontooff=False,
         whileon=False, whileoff=False, valuechange=False)
    place(x, sw, 200, -400)
    try:
        k.cook(force=True)
        print('5. 스태프 키 준비. pirate_keys 채널:', [ch.name for ch in k.chans()], '(0번 = P 등장, 1번 = O 초기화)')
    except Exception as e:
        warn.append('pirate_keys 확인 실패: %s' % e)

    # 6. 초기 상태
    mod.full_reset('설치')
    print('6. 초기 상태: 횟수 0, 해적 숨김 (pirate_switch Index = %d)' % sw.par.index.eval())

    if warn:
        print('\n!! 확인 필요:')
        for w in warn:
            print('  -', w)
    else:
        print('\n설치 완료. 확인 후 Ctrl+S로 저장하세요.')


_gate_setup()
