# ============================================
#  count에 따라 해적 화면 전환 (count_event)
#  CHOP Execute / CHOPs: swing_out / Channels: count
#  2026-12-12: count 0일 때 문이 닫혀 있으면 해적 숨김(바다만), 열려 있으면 대기
# ============================================

HIT1_LEN = 1.0   # 휘청 클립 길이(초)
HIT2_LEN = 1.5   # 크게 휘청 클립 길이(초)
FPS      = 60    # TD 프로젝트 FPS


def gate():
    return op('/project1/pirate_gate_ctl').module


def play(name):
    """영상이면 처음부터 재생 (이미지면 그냥 넘어감)"""
    o = op(name)
    if o is not None and hasattr(o.par, 'cuepulse'):
        o.par.cuepulse.pulse()

def back_to_idle_after(index, sec):
    """sec초 뒤, 그때도 같은 화면이면 대기로 돌아가기"""
    sw = op('pirate_switch')
    run("if args[0].par.index == args[1]: args[0].par.index = 0",
        sw, index, delayFrames=int(sec * FPS))

def onValueChange(channel, sampleIndex, val, prev):
    n = int(val)
    sw = op('pirate_switch')

    if n == 0:                          # 초기화
        if gate().is_armed():           # 문 열림 → 대기
            play('pirate_idle')
            sw.par.index = 0
            print('해적: 대기')
        else:                           # 문 닫힘 → 바다만
            sw.par.index = gate().HIDDEN_INDEX
            print('해적: 숨김 (바다만)')

    elif n == 1:                        # 1회 → 휘청
        play('pirate_hit1')
        sw.par.index = 1
        back_to_idle_after(1, HIT1_LEN)
        print('해적: 휘청')

    elif n == 2:                        # 2회 → 크게 휘청
        play('pirate_hit2')
        sw.par.index = 2
        back_to_idle_after(2, HIT2_LEN)
        print('해적: 크게 휘청')

    elif n >= 3:                        # 3회 → 쓰러짐 + 엄마 목소리
        play('pirate_fall')
        sw.par.index = 3
        play('mom_voice')
        print('해적: 쓰러짐 / 엄마 목소리')
    return
