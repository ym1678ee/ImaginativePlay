# ============================================
#  count에 따라 해적 화면 전환 (count_event)
#  CHOP Execute / CHOPs: swing_out / Channels: count
#  2026-12-12: 장면 관리자(scene_ctl) 연동. 3회(쓰러짐)에 엄마 목소리 + 엔딩 단계로
# ============================================

HIT1_LEN = 1.0   # 휘청 클립 길이(초)
HIT2_LEN = 1.5   # 크게 휘청 클립 길이(초)
FPS      = 60    # TD 프로젝트 FPS


def scene():
    return op('/project1/scene_ctl').module


def play(name):
    """영상/소리를 처음부터 재생 (이미지면 그냥 넘어감). Audio Play CHOP은 trigger, Audio File In은 cuepulse."""
    o = op(name)
    if o is None:
        return
    for p in ('trigger', 'play', 'cuepulse'):
        par = getattr(o.par, p, None)
        if par is not None and par.isPulse:
            par.pulse()
            return

def back_to_idle_after(index, sec):
    """sec초 뒤, 그때도 같은 화면이면 대기로 돌아가기"""
    sw = op('pirate_switch')
    run("if args[0].par.index == args[1]: args[0].par.index = 0",
        sw, index, delayFrames=int(sec * FPS))

def onValueChange(channel, sampleIndex, val, prev):
    n = int(val)
    sw = op('pirate_switch')

    if n == 0:                          # 초기화
        if scene().is_pirate():         # 해적 단계면 대기 (그 밖에는 scene_ctl이 화면을 관리)
            sw.par.index = 0
            print('해적: 대기')

    elif n == 1:                        # 1회 → 휘청
        sw.par.index = 1
        back_to_idle_after(1, HIT1_LEN)
        print('해적: 휘청')

    elif n == 2:                        # 2회 → 크게 휘청
        sw.par.index = 2
        back_to_idle_after(2, HIT2_LEN)
        print('해적: 크게 휘청')

    elif n >= 3:                        # 3회 → 쓰러짐 + 엄마 목소리 → 엔딩
        sw.par.index = 3
        play('/project1/mom_voice')
        scene().to_ending('스윙 3회')
        print('해적: 쓰러짐 / 엄마 목소리')
    return
