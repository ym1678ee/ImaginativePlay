# ============================================
#  디자인 팀 바다 작업(ocean1.7.toe) 이미지 경로 다시 연결  2026-12-12
#  ocean1.7.toe를 연 TD의 Textport에서 한 줄로 실행 (통합본에서는 실행하지 않는다):
#
#    exec(open(project.folder + '/Scripts/td/ocean/relink_ocean.py', encoding='utf-8').read())
#
#  /project1 안의 Movie File In TOP 중 파일 이름이 assets/ocean_parts/에 있는 것을 그 파일로 연결한다.
#  (원래 경로: 디자인 팀 PC의 E:/ImmersiveAITechnology/ocean/01-파도/조각/crop/...)
#  파일 이름만 보고 찾으므로 몇 번 노드가 어떤 조각을 쓰는지는 바꾸지 않는다.
#  ocean_parts에 없는 파일(base.jpg 등)은 건드리지 않고 목록만 출력한다.
# ============================================
import os as _os


def _relink_ocean():
    folder = project.folder + '/assets/ocean_parts/'
    if not _os.path.isdir(folder):
        print('!! 중단: 폴더 없음', folder)
        return
    have = {f.lower(): f for f in _os.listdir(folder)}
    done, missing = [], []
    for o in op('/project1').findChildren(type=moviefileinTOP, depth=1):
        cur = (o.par.file.eval() or o.par.file.val or '').replace('\\', '/').strip().strip('\ufeff')
        name = cur.split('/')[-1]
        f = have.get(name.lower())
        if f is None:
            missing.append('%s: %s' % (o.name, cur or '(비어 있음)'))
            continue
        o.par.file.mode = ParMode.CONSTANT
        o.par.file = folder + f
        done.append(o.name)
    print('연결 %d개: %s' % (len(done), ', '.join(sorted(done, key=lambda n: (len(n), n)))))
    if missing:
        print('!! ocean_parts에 없어서 그대로 둔 노드:')
        for m in missing:
            print('  -', m)
    errs = []
    for o in op('/project1').findChildren(type=moviefileinTOP, depth=1):
        try:
            o.cook(force=True)          # 경로를 바꾼 직전 상태의 경고가 남아 있지 않게 다시 읽힘
        except Exception:
            pass
        msg = (o.errors() or o.warnings() or '').strip()
        if msg:
            errs.append('%s: %s' % (o.name, msg.splitlines()[0]))
    if errs:
        print('경고/오류가 남은 노드:')
        for e in errs:
            print('  -', e)
    else:
        print('경고/오류가 남은 노드: 없음')
    print('확인 뒤 Ctrl+S로 저장하세요.')


_relink_ocean()
