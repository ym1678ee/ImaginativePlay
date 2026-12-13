# ============================================
#  소리 출력 시험 (2026-12-14)
#  mom_voice(Audio Play CHOP)가 안 들릴 때, 다른 방식(Audio File In + Audio Device Out)으로 시험한다.
#  Textport:
#    exec(open(project.folder + '/Scripts/td/scene/audio_test.py', encoding='utf-8').read())
#  다시 재생:  audio_test()          장치 바꿔 재생: audio_test(1)  (목록 번호)
#  시험 노드 지우기: audio_test_clear()
#  기존 mom_voice는 건드리지 않는다.
# ============================================

def audio_test(dev=None):
    P = op('/project1')
    f = op('/project1/mom_voice').par.file.eval() if op('/project1/mom_voice') else project.folder + '/assets/temp/mom_voice.wav'
    a = P.op('mom_test') or P.create(audiofileinCHOP, 'mom_test')
    d = P.op('mom_test_out') or P.create(audiodeviceoutCHOP, 'mom_test_out')
    a.nodeX, a.nodeY, d.nodeX, d.nodeY = -800, -1600, -600, -1600
    if not d.inputs:
        d.inputConnectors[0].connect(a)
    a.par.file = f
    for k, v in (('playmode', 'sequential'), ('repeat', 'off')):
        try:
            setattr(a.par, k, v)
        except Exception as e:
            print('  %s 설정 실패: %s' % (k, e))
    names = list(getattr(d.par.device, 'menuNames', []))
    labels = list(getattr(d.par.device, 'menuLabels', []))
    print('출력 장치 목록:')
    for i, (n, l) in enumerate(zip(names, labels)):
        print('  %d: %s' % (i, l))
    if dev is not None and 0 <= dev < len(names):
        d.par.device = names[dev]
    print('지금 장치:', d.par.device.eval(), '| 파일:', f)
    a.par.play = True
    for p in ('cuepulse', 'cue'):
        par = getattr(a.par, p, None)
        if par is not None and par.isPulse:
            par.pulse()
            break
    a.cook(force=True)
    print('mom_test: 채널 %d, 샘플레이트 %s, 오류 [%s] [%s]' % (a.numChans, a.rate, a.errors(), a.warnings()))
    print('mom_test_out: 오류 [%s] [%s]' % (d.errors(), d.warnings()))
    print('-> 지금 소리가 나는지 확인. 안 나면 audio_test(번호)로 장치를 바꿔 재생')


def audio_test_clear():
    for n in ('mom_test_out', 'mom_test'):
        if op('/project1/' + n):
            op('/project1/' + n).destroy()
    print('시험 노드 삭제')


audio_test()
