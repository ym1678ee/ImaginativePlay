# ============================================
#  count에 따라 해적 화면 전환 (count_event)
#  CHOP Execute / CHOPs: swing_out / Channels: count
#  2026-12-12: 장면 관리자(scene_ctl) 연동. 3회(쓰러짐)에 엄마 목소리 + 엔딩 단계로
#  2026-12-14: 해적 영상 모드 (pirate_video_setup.py 설치 뒤). 정면 전체를 해적 영상으로 바꾼다
#              pirate_vsel 입력 0 idle(반복) / 1 hit(1, 2회. 처음부터 재생 후 idle로) / 2 fall(3회. 마지막 장면 유지)
#              영상 모드가 아니면 예전처럼 pirate_switch 이미지(0 대기, 1 휘청, 2 크게 휘청, 3 쓰러짐)
#              엄마 목소리는 winsound로 재생 (MOM_WINSOUND, Windows 기본 출력 장치)
#              효과음: 1, 2회 sfx_hit / 3회 sfx_hit + sfx_fall (sound_ctl)
# ============================================

HIT1_LEN = 1.0   # 이미지 모드: 휘청 클립 길이(초)
HIT2_LEN = 1.5   # 이미지 모드: 크게 휘청 클립 길이(초)
VSEL = '/project1/pirate_vsel'
VSTATE = '/project1/pirate_vstate'


def scene():
    return op('/project1/scene_ctl').module


def fps():
    try:
        return max(float(project.cookRate), 1.0)
    except Exception:
        return 60.0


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


MOM_WINSOUND = True   # 엄마 목소리를 Windows가 직접 재생 (TD 오디오 장치를 거치지 않음, 12/14)
                      # 프로젝터 연결 뒤 TD 소리 노드가 신호는 만들지만 들리지 않는 일이 반복됨 -> Windows 기본 출력 장치로 재생


def play_mom():
    """엄마 목소리 재생. wav면 winsound(Windows 기본 출력 장치), 안 되면 mom_voice 노드."""
    o = op('/project1/mom_voice')
    if MOM_WINSOUND:
        f = o.par.file.eval() if o is not None else project.folder + '/assets/temp/mom_voice.wav'
        if str(f).lower().endswith('.wav'):
            try:
                import winsound
                winsound.PlaySound(f, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                print('엄마 목소리: Windows 재생', f.split('/')[-1])
                return
            except Exception as e:
                print('엄마 목소리: Windows 재생 실패 (%s) -> mom_voice 노드' % e)
    play('/project1/mom_voice')


def sfx(name):
    """효과음 (sound_ctl). 없거나 오류면 조용히 넘어감."""
    snd = op('/project1/sound_ctl')
    if snd is None:
        return
    try:
        snd.module.sfx(name)
    except Exception as e:
        print('효과음 오류:', e)


def video():
    return op(VSEL) is not None


def clip(idx):
    """해적 영상 idx(0 idle, 1 hit, 2 fall)로 바꾸고 처음부터 재생."""
    scene().show_pirate_clip(idx)


def back_to_idle_after(index, sec):
    """sec초 뒤, 그때도 같은 화면이면 대기로 돌아가기 (이미지 모드)"""
    sw = op('pirate_switch')
    run("if args[0].par.index == args[1]: args[0].par.index = 0",
        sw, index, delayFrames=int(sec * fps()))


def video_idle_after(sec):
    """sec초 뒤 hit 영상이 그대로면 idle로. 그 사이 다시 맞으면 이전 예약은 무시된다."""
    tok = me.fetch('hit_tok', 0) + 1
    me.store('hit_tok', tok)
    run("if args[0].fetch('hit_tok', 0) == args[1] and op(args[2]).par.index.eval() == 1 "
        "and op('/project1/scene_ctl').module.is_pirate(): "
        "op('/project1/scene_ctl').module.show_pirate_clip(0)",
        me, tok, VSEL, delayFrames=max(int(sec * fps()), 1))


def onValueChange(channel, sampleIndex, val, prev):
    n = int(val)
    sw = op('pirate_switch')
    v = video()

    if n == 0:                          # 초기화
        if scene().is_pirate():         # 해적 단계면 대기 (그 밖에는 scene_ctl이 화면을 관리)
            if v:
                clip(0)
            else:
                sw.par.index = 0
            print('해적: 대기')

    elif n in (1, 2):                   # 1, 2회 → 휘청
        sfx('hit')
        if v:
            clip(1)
            st = op(VSTATE)
            video_idle_after(st['hit_len'].eval() if st is not None else 1.5)
        else:
            sw.par.index = n
            back_to_idle_after(n, HIT1_LEN if n == 1 else HIT2_LEN)
        print('해적: 휘청' if n == 1 else '해적: 크게 휘청')

    elif n >= 3:                        # 3회 → 쓰러짐 + 엄마 목소리 → 엔딩
        sfx('hit')
        sfx('fall')
        if v:
            me.store('hit_tok', me.fetch('hit_tok', 0) + 1)   # 남은 idle 예약 취소
            clip(2)
        else:
            sw.par.index = 3
        play_mom()
        scene().to_ending('스윙 3회')
        print('해적: 쓰러짐 / 엄마 목소리')
    return
