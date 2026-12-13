# ============================================
#  해적 발판 위에서만 웹캠 스윙 세기 (zone_in) 설치  2026-12-14
#  TD Textport에서 한 줄:
#
#    exec(open(project.folder + '/Scripts/td/scene/zone_in_setup.py', encoding='utf-8').read())
#
#  하는 일 (여러 번 실행해도 중복으로 생기지 않음):
#    0. 바꿀 것(라이다 OSC 콜백, swing_logic)을 Backup/zone_in_날짜시각/ 에 백업
#    1. /project1/lidar/zone_in (Constant CHOP): z0~z3 = 존마다 발이 있으면 1, seen = 마지막 수신 시각
#    2. 라이다 OSC 콜백(oscin의 Callbacks DAT) 맨 앞에 /zone/in 처리 추가
#    3. /project1/swing_logic 을 Scripts/td/scene/swing_logic.py 로 교체 (ZONE_REQ = 3: 존 3 위에서만 셈)
#  브릿지(main.py)도 /zone/in을 보내는 새 버전이어야 한다. 안 오면 swing_logic은 막지 않고 예전처럼 센다.
#  되돌리기: 백업 폴더의 파일로 콜백/스윙 DAT 내용을 바꾸고 zone_in을 지우면 된다.
# ============================================
import os as _os
import time as _time


def _zone_in_setup():
    L = op('/project1/lidar')
    if L is None:
        print('!! /project1/lidar 없음')
        return
    osc = None
    for o in L.children:
        if o.OPType == 'oscinDAT':
            osc = o
            break
    if osc is None:
        print('!! /project1/lidar 안에 OSC In DAT 없음')
        return
    cb = osc.par.callbacks.eval()
    if cb is None:
        print('!! %s 의 Callbacks DAT 없음' % osc.path)
        return
    sw = op('/project1/swing_logic')
    if sw is None:
        print('!! /project1/swing_logic 없음')
        return

    # 0. 백업
    bk = project.folder + '/Backup/zone_in_' + _time.strftime('%Y%m%d_%H%M%S')
    _os.makedirs(bk, exist_ok=True)
    for d in (cb, sw):
        with open(bk + '/' + d.name + '.py', 'w', encoding='utf-8') as f:
            f.write(d.text)
    print('0. 백업:', bk)

    # 1. zone_in
    z = L.op('zone_in')
    if z is None:
        z = L.create(constantCHOP, 'zone_in')
        z.nodeX, z.nodeY = osc.nodeX + 200, osc.nodeY - 300
    names = ['z0', 'z1', 'z2', 'z3', 'seen']
    try:
        if z.seq.const.numBlocks < len(names):
            z.seq.const.numBlocks = len(names)
    except Exception as e:
        print('  (const 개수 늘리기 실패: %s)' % e)
    for i, n in enumerate(names):
        setattr(z.par, 'const%dname' % i, n)
    print('1. %s (z0~z3, seen)' % z.path)

    # 2. 콜백에 /zone/in 처리
    mark = "address == '/zone/in'"
    if mark in cb.text:
        print('2. 콜백에 /zone/in 처리 이미 있음 (%s)' % cb.path)
    else:
        lines = cb.text.split('\n')
        idx = None
        for i, ln in enumerate(lines):
            if ln.lstrip().startswith('def onReceiveOSC('):
                idx = i
                break
        if idx is None:
            print('!! %s 에 onReceiveOSC 함수가 없음. 직접 추가 필요' % cb.path)
            return
        add = [
            "    if address == '/zone/in':                      # 존마다 발이 있으면 1 (2026-12-14, zone_in_setup.py)",
            "        zc = op('/project1/lidar/zone_in')",
            "        if zc is not None:",
            "            for i in range(min(len(args), 4)):",
            "                setattr(zc.par, 'const%dvalue' % i, int(args[i]))",
            "            zc.par.const4value = absTime.seconds",
            "        return",
        ]
        lines[idx + 1:idx + 1] = add
        cb.text = '\n'.join(lines)
        print('2. 콜백에 /zone/in 처리 추가 (%s)' % cb.path)

    # 3. swing_logic 교체
    sw.text = open(project.folder + '/Scripts/td/scene/swing_logic.py', encoding='utf-8').read()
    print('3. swing_logic 교체 (ZONE_REQ = 3)')
    print('\n설치 완료. 브릿지를 새 버전으로 다시 켜고 확인한 뒤 Ctrl+S로 저장하세요.')


_zone_in_setup()
