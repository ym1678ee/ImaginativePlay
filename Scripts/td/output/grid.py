# ============================================
#  프로젝터 맞춤용 격자 (grid)  2026-12-13
#  Textport에서:
#    exec(open(project.folder + '/Scripts/td/output/grid.py', encoding='utf-8').read())
#    grid()                 열린 출력 창 전부에 격자 (정면/측면/바닥)
#    grid(faces='front')    정면만 ('front', 'side', 'floor' 를 쉼표로)
#    grid(w=1280, h=800)    16:10 프로젝터(바닥 PT-VMZ61)용 비율
#    grid(False)            격자 끄고 원래 출력으로 되돌림 (/project1/grid_test 삭제)
#    비율 맞춤(aspect.py)을 한 면(<면>_map 있음)은 스크린 칸 안에만 격자를 넣는다 (흰 테두리 = 스크린 끝에 맞출 선).
#    grid(raw=True)         비율 맞춤을 무시하고 프로젝터 화면 전체에 격자
#
#  격자: 정사각형 칸(세로 9칸), 가운데 빨간 십자, 초록 원(정원으로 보여야 비율이 맞음),
#        흰 테두리(네 변이 다 보여야 화면이 잘리지 않음).
#  격자를 켠 채로 Ctrl+S 하지 말 것 (끄고 저장).
# ============================================

GRID_PATH = '/project1/grid_test'
GRID_OUTS = {'front': '/project1/front_out', 'side': '/project1/side_out', 'floor': '/project1/floor_out'}

GRID_SHADER = '''
out vec4 fragColor;
float gridline(float x, float s, float w) {
    float d = abs(mod(x + 0.5 * s, s) - 0.5 * s);
    return 1.0 - step(w * 0.5, d);
}
void main() {
    vec2 res = uTDOutputInfo.res.zw;
    vec2 p = vUV.st * res;
    vec2 q = p - res * 0.5;
    float cell = res.y / 9.0;
    vec3 c = vec3(0.0);
    float minor = max(gridline(q.x, cell, 1.5), gridline(q.y, cell, 1.5));
    c = mix(c, vec3(0.5), minor);
    float circ = 1.0 - step(1.5, abs(length(q) - res.y * 0.45));
    c = mix(c, vec3(0.2, 1.0, 0.3), circ);
    float mid = max(1.0 - step(2.0, abs(q.x)), 1.0 - step(2.0, abs(q.y)));
    c = mix(c, vec3(1.0, 0.2, 0.2), mid);
    float edge = 1.0 - step(4.0, min(min(p.x, res.x - p.x), min(p.y, res.y - p.y)));
    c = mix(c, vec3(1.0), edge);
    fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''


def _grid_node(name, w, h):
    root = op('/project1')
    d = op(GRID_PATH + '_glsl') or root.create(textDAT, 'grid_test_glsl')
    d.text = GRID_SHADER
    d.nodeX, d.nodeY = -200, -1600
    g = root.op(name) or root.create(glslTOP, name)
    g.par.pixeldat = d.path
    g.par.outputresolution = 'custom'
    g.par.resolutionw = max(int(w), 8)
    g.par.resolutionh = max(int(h), 8)
    g.nodeX, g.nodeY = 0 if name == 'grid_test' else 200 * (1 + len(name) % 3), -1600
    g.cook(force=True)
    if g.errors():
        print('!! 격자 오류:', g.errors())
    return g


def grid(on=True, faces='front,side,floor', w=1280, h=720, raw=False):
    names = [f.strip() for f in faces.split(',') if f.strip() in GRID_OUTS]
    if not on:
        for f in GRID_OUTS:
            win_ = op('/project1/win_' + f)
            if win_ is not None:
                win_.par.winop = GRID_OUTS[f]
            m = op('/project1/%s_map' % f)
            if m is not None:
                srcp = m.fetch('grid_src', None)
                if srcp and op(srcp) is not None:
                    m.inputConnectors[0].connect(op(srcp))
                m.unstore('grid_src')
        for n in ['grid_test', 'grid_test_glsl'] + ['grid_test_' + f for f in GRID_OUTS]:
            o = op('/project1/' + n)
            if o is not None:
                o.destroy()
        print('격자 끔: 창마다 원래 출력으로 되돌림')
        return
    for f in names:
        win_ = op('/project1/win_' + f)
        if win_ is None:
            print('  win_%s 없음' % f)
            continue
        m = op('/project1/%s_map' % f)
        if m is not None and not raw:
            r = (m.par.vec0valuez.eval(), m.par.vec0valuew.eval())
            k = m.par.vec1valuey.eval() or 1.0       # 화면 비율 보정 (16:10 바닥 등). 격자 칸이 실제로 정사각형이 되게
            g = _grid_node('grid_test_' + f, round(r[0] * m.width * k), round(r[1] * m.height))
            if m.fetch('grid_src', None) is None and m.inputs:
                m.store('grid_src', m.inputs[0].path)
            m.inputConnectors[0].connect(g)
            win_.par.winop = GRID_OUTS[f]
            print('  %s 창 <- 스크린 칸 안 격자 %dx%d (%s 거침)' % (f, g.width, g.height, m.name))
        else:
            g = _grid_node('grid_test', w, h)
            win_.par.winop = g.path
            print('  %s 창 <- 화면 전체 격자 %dx%d' % (f, int(w), int(h)))
    print('격자 켬. 끄려면 grid(False)')


print('grid() / grid(faces="front") / grid(raw=True) / grid(w=1280, h=800) / grid(False)')
