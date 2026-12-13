# ============================================
#  배경음 / 효과음 설치 (2026-12-14)
#  Textport 한 줄:
#    exec(open(project.folder + '/Scripts/td/scene/sound_setup.py', encoding='utf-8').read())
#  하는 일:
#    0. scene_ctl, count_event를 Backup/sound_<시각>/ 에 백업
#    1. sound_ctl (Text DAT) 만들기/교체 (Scripts/td/scene/sound_ctl.py)
#    2. scene_ctl(배경음 교차), count_event(효과음) 교체
#    3. 소리 파일 열기 + 상태 출력
#  파일: assets/temp/living_music, sea_music, sfx_hit, sfx_fall (.wav). 재생은 winsound + sound_player.py (pythonw)
# ============================================
import os as _os
import time as _time


def _sound_setup():
    P = op('/project1')
    D = project.folder + '/Scripts/td/scene/'

    def src(name):
        with open(D + name, encoding='utf-8') as f:
            return f.read()

    for n in ('scene_ctl', 'count_event'):
        if P.op(n) is None:
            print('!! 중단: %s 없음 (setup.py 먼저)' % n)
            return

    bk = project.folder + '/Backup/sound_' + _time.strftime('%Y%m%d_%H%M%S')
    _os.makedirs(bk, exist_ok=True)
    for n in ('scene_ctl', 'count_event', 'sound_ctl'):
        if P.op(n) is not None:
            with open(bk + '/%s.txt' % n, 'w', encoding='utf-8') as f:
                f.write(P.op(n).text)
    print('0. 백업:', bk)

    s = P.op('sound_ctl')
    if s is None:
        s = P.create(textDAT, 'sound_ctl')
        c = P.op('scene_ctl')
        s.nodeX, s.nodeY = c.nodeX, c.nodeY + 150
    try:
        s.module.close_all()                 # 예전 것이 열어 둔/재생 중인 소리 멈춤
    except Exception:
        pass
    s.text = src('sound_ctl.py')
    print('1. sound_ctl 준비')

    P.op('scene_ctl').text = src('scene_ctl.py')
    P.op('count_event').text = src('count_event.py')
    print('2. scene_ctl(배경음 교차), count_event(효과음) 교체')

    print('3. 소리 상태:')
    s.module.reopen()
    s.module.status()
    print('\n설치 완료. 지금 장면에 맞는 배경음이 나와야 함 (거실 = 주방소리). S 키 -> 바다 음악으로 교차.')
    print("효과음 시험: op('/project1/sound_ctl').module.sfx('hit')  /  볼륨은 wav 파일 크기. 괜찮으면 Ctrl+S")


_sound_setup()
