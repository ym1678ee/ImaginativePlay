# ============================================
#  배경음 / 효과음 (sound_ctl, Text DAT, /project1)  2026-12-14
#  엄마 목소리와 같은 winsound 방식 (Windows 기본 출력 장치). TD 소리 노드, MCI는 쓰지 않는다.
#  winsound는 한 프로세스에 한 소리만 나므로 소리마다 sound_player.py를 pythonw로 따로 띄워 동시에 재생한다.
#
#  파일 (assets/temp/, wav만. mp3는 wav로 바꿔 넣는다)
#    living_music  거실 배경음 (반복)
#    sea_music     바다 배경음 (반복, 바다 + 해적 단계)
#    sfx_hit       타격음 (스윙 1, 2, 3회)
#    sfx_fall      쓰러지는 소리 (3회)
#  배경음은 scene_mix가 0.5를 넘는 순간 바뀐다 (winsound는 볼륨 조절이 없어 교차 페이드 없음).
#  볼륨은 wav 파일 자체 크기. 바꾸려면 파일을 다시 만든다.
#  scene_ctl.tick()이 매 프레임 tick(mix)를, count_event가 sfx('hit'), sfx('fall')를 부른다.
#
#  Textport:
#    m = op('/project1/sound_ctl').module
#    m.status()          상태      m.reopen()   배경음 다시 시작 (출력 장치/파일을 바꾼 뒤)
#    m.sfx('hit')        효과음    m.mute(True/False)
# ============================================
import ctypes
import os
import shutil
import subprocess

SOUND_ON = True
BGM_LIVING, BGM_SEA = 'living_music', 'sea_music'
SWITCH_AT = 0.5             # scene_mix가 이 값을 넘으면 바다 음악
CHECK_S = 1.0               # 배경음 프로세스가 죽었는지 확인하는 간격(초)
SELF = '/project1/sound_ctl'
PYW_CANDIDATES = (
    r'C:\Users\CAU\AppData\Local\Programs\Python\Python314\pythonw.exe',
)


def _st():
    """상태는 DAT storage에 둔다 (스크립트를 다시 불러도 이전 프로세스를 끌 수 있게).
    .toe에 저장되므로 프로세스 번호(int)만 넣고, TD를 다시 켜면(다른 TD pid) 예전 번호는 버린다."""
    o = op(SELF)
    s = o.fetch('snd', None) if o is not None else None
    if s is None or s.get('td') != os.getpid():
        s = {'td': os.getpid(), 'bgm': None, 'bgm_name': None, 'sfx': [], 'muted': False, 'checked': 0.0, 'err': None}
        if o is not None:
            o.store('snd', s)
    return s


def _alive(pid):
    if not pid:
        return False
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x00100000, False, int(pid))      # SYNCHRONIZE
    if not h:
        return False
    r = k.WaitForSingleObject(h, 0)
    k.CloseHandle(h)
    return r == 0x00000102


def _pyw():
    p = shutil.which('pythonw')
    if p:
        return p
    for c in PYW_CANDIDATES:
        if os.path.isfile(c):
            return c
    return None


def _player():
    return project.folder + '/Scripts/td/scene/sound_player.py'


def _wav(name):
    p = project.folder + '/assets/temp/' + name + '.wav'
    return p if os.path.isfile(p) else None


def _spawn(name, mode):
    s = _st()
    w = _wav(name)
    py = _pyw()
    if w is None or py is None:
        msg = 'wav 없음: assets/temp/%s.wav' % name if w is None else 'pythonw를 찾지 못함'
        if s['err'] != msg:
            s['err'] = msg
            print('[소리] ' + msg)
        return None
    try:
        return subprocess.Popen([py, '-I', _player(), w, mode, str(os.getpid())],
                                creationflags=0x08000000, close_fds=True).pid      # CREATE_NO_WINDOW
    except Exception as e:
        print('[소리] 재생 실패 %s: %s' % (name, e))
        return None


def _kill(pid):
    if _alive(pid):
        try:
            k = ctypes.windll.kernel32
            h = k.OpenProcess(0x0001, False, int(pid))    # PROCESS_TERMINATE
            if h:
                k.TerminateProcess(h, 0)
                k.CloseHandle(h)
        except Exception:
            pass


def _stop_bgm():
    s = _st()
    _kill(s['bgm'])
    s['bgm'], s['bgm_name'] = None, None


def _start_bgm(name):
    s = _st()
    _stop_bgm()
    s['bgm'] = _spawn(name, 'loop')
    s['bgm_name'] = name if s['bgm'] is not None else None
    s['checked'] = absTime.seconds


def tick(mix):
    """매 프레임: 장면에 맞는 배경음이 나오게 한다."""
    s = _st()
    if not SOUND_ON or s['muted']:
        return
    want = BGM_SEA if mix >= SWITCH_AT else BGM_LIVING
    if s['bgm_name'] != want:
        if s['err'] and s['bgm_name'] is None and absTime.seconds - s['checked'] < 5:
            return                                  # 실패했으면 5초마다만 다시 시도
        _start_bgm(want)
        return
    if absTime.seconds - s['checked'] >= CHECK_S:
        s['checked'] = absTime.seconds
        if not _alive(s['bgm']):
            _start_bgm(want)                        # 꺼졌으면 다시
    s['sfx'] = [p for p in s['sfx'] if _alive(p)]


def sfx(name):
    """효과음 한 번 ('hit', 'fall' 또는 'sfx_hit' ...)."""
    s = _st()
    if not SOUND_ON or s['muted']:
        return
    n = name if name.startswith('sfx_') else 'sfx_' + name
    p = _spawn(n, 'once')
    if p is not None:
        s['sfx'].append(p)


def stop_all():
    s = _st()
    _stop_bgm()
    for p in s['sfx']:
        _kill(p)
    s['sfx'] = []


def close_all():
    stop_all()
    print('[소리] 모두 멈춤')


def reopen():
    s = _st()
    stop_all()
    s['err'] = None
    print('[소리] 다시 시작 (다음 프레임에 장면에 맞는 배경음)')


def mute(on=True):
    s = _st()
    s['muted'] = bool(on)
    if on:
        stop_all()
    print('[소리] 전체', '끔' if on else '켬')


def status():
    s = _st()
    print('  pythonw:', _pyw())
    for n in (BGM_LIVING, BGM_SEA, 'sfx_hit', 'sfx_fall'):
        print('  %-13s %s' % (n, 'ok' if _wav(n) else '없음 (assets/temp/%s.wav)' % n))
    b = s['bgm']
    print('  배경음: %s (%s)' % (s['bgm_name'], 'pid %d 재생 중' % b if _alive(b) else '꺼짐'))
    print('  효과음 재생 중: %d, SOUND_ON %s, muted %s, 오류 %s' % (len([p for p in s['sfx'] if _alive(p)]), SOUND_ON, s['muted'], s['err']))
