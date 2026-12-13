# ============================================
#  배경/소리 파일 다시 연결 (2026-12-12)
#  assets/temp/에서 같은 이름의 파일을 확장자와 관계없이 찾아 연결한다. 영상이 있으면 영상을 우선.
#  실제 에셋을 넣은 뒤 Textport에서 한 줄:
#
#    exec(open(project.folder + '/Scripts/td/scene/relink_assets.py', encoding='utf-8').read())
#
#  찾는 이름 (확장자 자유):
#    living_front / living_side / living_floor / sea_front / sea_side / sea_floor   -> bg_<면>_<거실|바다>
#    mom_voice                                                                    -> mom_voice
#    pirate_idle / pirate_hit / pirate_fall (영상만)                              -> pirate_vid_<이름>
#      (pirate_video_setup.py로 노드를 만든 뒤부터. idle은 반복, hit/fall은 한 번 재생 후 마지막 장면 유지)
#      hit/fall 길이(초)는 PIRATE_LEN(지금 2초), 없으면 파일에서 읽어 pirate_vstate(hit_len, fall_len)에 넣는다
#  영상이면: Play Mode = Sequential, 끝나면 처음부터 반복. 재생/정지는 scene_ctl이 보이는 쪽만 재생하도록 관리.
#  setup.py도 이 파일을 불러 같은 방식으로 연결한다.
# ============================================
import os as _os

VIDEO_EXT = ('.mov', '.mp4', '.m4v', '.avi', '.mkv', '.webm', '.mxf')
IMAGE_EXT = ('.png', '.jpg', '.jpeg', '.tif', '.tiff', '.exr', '.bmp')
AUDIO_EXT = ('.wav', '.mp3', '.aif', '.aiff', '.flac', '.ogg', '.m4a')
PIRATE_CLIPS = (('idle', ['loop', 'repeat', 'cycle']), ('hit', ['hold']), ('fall', ['hold']))
PIRATE_VSTATE = '/project1/pirate_vstate'
PIRATE_LEN = {'hit': 2.0, 'fall': 2.0}     # 동작 길이(초). None이면 파일 길이를 쓴다 (12/14: 영상은 24초, 동작은 앞 2초)


def _mp4_len(path):
    """mp4/mov 파일의 길이(초). 읽지 못하면 None."""
    import struct
    try:
        with open(path, 'rb') as f:
            def boxes(end):
                while f.tell() + 8 <= end:
                    start = f.tell()
                    size, typ = struct.unpack('>I4s', f.read(8))
                    if size == 1:
                        size = struct.unpack('>Q', f.read(8))[0]
                    elif size == 0:
                        size = end - start
                    if size < 8:
                        return
                    yield typ, start, start + size
                    f.seek(start + size)
            f.seek(0, 2)
            total = f.tell()
            f.seek(0)
            for typ, s0, e0 in boxes(total):
                if typ == b'moov':
                    f.seek(s0 + 8)
                    for t2, s2, e2 in boxes(e0):
                        if t2 == b'mvhd':
                            f.seek(s2 + 8)
                            ver = f.read(1)[0]
                            f.read(3)
                            if ver == 1:
                                f.read(16)
                                ts, du = struct.unpack('>IQ', f.read(12))
                            else:
                                f.read(8)
                                ts, du = struct.unpack('>II', f.read(8))
                            return du / float(ts) if ts else None
    except Exception:
        return None
    return None


def _find_asset(folder, base, exts):
    """우선순위 순서대로 base + 확장자를 찾는다. 대소문자 다른 확장자도 찾음."""
    names = {n.lower(): n for n in _os.listdir(folder)} if _os.path.isdir(folder) else {}
    for e in exts:
        n = names.get((base + e).lower())
        if n is not None:
            return folder + n
    return None


def _set_menu(o, name, choices, warn):
    """메뉴 파라미터를 choices 중 처음으로 받아들여지는 값으로 설정."""
    p = getattr(o.par, name, None)
    if p is None:
        warn.append('%s에 %s 파라미터가 없음' % (o.name, name))
        return None
    for v in choices:
        try:
            p.val = v
            if str(p.eval()) == v:
                return v
        except Exception:
            pass
    warn.append('%s.par.%s를 %s 중 하나로 설정 실패 (현재 %s, 메뉴 %s)'
                % (o.name, name, choices, p.eval(), list(getattr(p, 'menuNames', []))))
    return None


def _relink_assets():
    A = project.folder + '/assets/temp/'
    warn, rows = [], []
    for face in ('front', 'side', 'floor'):
        for kind in ('living', 'sea'):
            o = op('/project1/bg_%s_%s' % (face, kind))
            base = '%s_%s' % (kind, face)
            if o is None:
                warn.append('노드 없음: bg_%s_%s (setup.py를 먼저 실행)' % (face, kind))
                continue
            p = _find_asset(A, base, VIDEO_EXT + IMAGE_EXT)
            if p is None:
                warn.append('파일 없음: assets/temp/%s.(mp4|mov|png|...)' % base)
                continue
            o.par.file = p
            if p.lower().endswith(VIDEO_EXT):
                pm = _set_menu(o, 'playmode', ['sequential'], warn)
                exn = 'textendright' if getattr(o.par, 'textendright', None) is not None else 'extendright'   # TD 2025: textendright (Trim 페이지)
                ex = _set_menu(o, exn, ['loop', 'repeat', 'cycle'], warn)
                try:
                    o.par.play = True
                except Exception as e:
                    warn.append('%s.par.play 설정 실패: %s' % (o.name, e))
                rows.append((o.name, _os.path.basename(p), '영상', 'playmode=%s, 끝=%s' % (pm, ex)))
            else:
                rows.append((o.name, _os.path.basename(p), '이미지', ''))
    vs = op(PIRATE_VSTATE)
    for name, ends in PIRATE_CLIPS:            # 해적 영상 (pirate_video_setup.py 설치 뒤에만)
        o = op('/project1/pirate_vid_%s' % name)
        if o is None:
            continue
        base = 'pirate_' + name
        p = _find_asset(A, base, VIDEO_EXT)
        if p is None:
            warn.append('파일 없음: assets/temp/%s.(mp4|mov|...)' % base)
            continue
        o.par.file = p
        pm = _set_menu(o, 'playmode', ['sequential'], warn)
        exn = 'textendright' if getattr(o.par, 'textendright', None) is not None else 'extendright'
        ex = _set_menu(o, exn, ends, warn)
        try:
            o.par.cuepoint = 0
        except Exception:
            pass
        ln = _mp4_len(p)
        if name in ('hit', 'fall') and vs is not None:
            par = getattr(vs.par, 'const%dvalue' % (1 if name == 'hit' else 2))
            if PIRATE_LEN.get(name):
                par.val = PIRATE_LEN[name]
            elif ln:
                par.val = round(ln, 3)
            else:
                warn.append('%s 길이를 못 읽음 -> pirate_vstate %s_len 기본값 %.1f초 사용 (직접 고치기)' % (base, name, par.eval()))
        use = PIRATE_LEN.get(name) if name in ('hit', 'fall') else None
        rows.append((o.name, _os.path.basename(p), '영상', 'playmode=%s, 끝=%s, 길이=%s%s'
                     % (pm, ex, ('%.2f초' % ln) if ln else '?', (' -> %.1f초 사용' % use) if use else '')))
    mv = op('/project1/mom_voice')
    if mv is not None:
        p = _find_asset(A, 'mom_voice', AUDIO_EXT)
        if p is None:
            warn.append('파일 없음: assets/temp/mom_voice.(wav|mp3|...)')
        else:
            mv.par.file = p
            rows.append((mv.name, _os.path.basename(p), '소리', ''))
    for r in rows:
        print('  %-18s <- %-22s %-4s %s' % r)
    return warn


if not globals().get('_RELINK_SKIP_RUN'):          # setup.py는 함수만 불러다 쓴다
    _RELINK_WARN = _relink_assets()
    if _RELINK_WARN:
        print('!! 확인 필요:')
        for _w in _RELINK_WARN:
            print('  -', _w)
    else:
        print('파일 연결 완료.')
