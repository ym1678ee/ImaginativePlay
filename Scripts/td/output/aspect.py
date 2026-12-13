# ============================================
#  면별 화면 비율 맞춤 (aspect)  2026-12-13
#  프로젝터가 쏘는 화면(16:9) 안에서 실제 스크린에 해당하는 부분에만 영상을 넣고 나머지는 검게 한다.
#  예) 정면: 프로젝터는 2.66 x 1.5m를 쏘지만 스크린 폭은 1.6m -> 가운데 1.6m에만 영상, 양옆 검정.
#
#  Textport에서:
#    exec(open(project.folder + '/Scripts/td/output/aspect.py', encoding='utf-8').read())
#    aspect('front')                                    정면 기본값 (스크린 1.6 x 1.5m, 투사 2.66 x 1.5m)
#    aspect('front', screen_w=1.6, proj_w=2.70)         현장에서 잰 값으로
#    aspect('front', offset_x=0.05)                     스크린이 투사 가운데보다 5cm 오른쪽에 있으면 + (왼쪽이면 -)
#    aspect('front', fill=False)                        영상을 자르지 않고 전체를 넣음 (남는 곳은 검정)
#    aspect_off('front')                                원래대로 (front_map 삭제)
#    aspect_status()                                    지금 값
#
#  만드는 것: <면>_map (GLSL TOP, 1280x720)을 <면>_out 바로 앞에 끼운다.
#    front_comp -> front_map -> front_out   (창, 격자, out_ctl은 계속 front_out을 본다)
#  값은 front_map 노드에 저장되므로 Ctrl+S 하면 유지된다.
#  길이 단위는 무엇이든 같기만 하면 된다 (m, cm).
#
#  바닥 (2026-12-13): aspect('floor')  바닥 프로젝터(16:10) 화면 가운데 정사각형 칸에만 바닥 영상(1:1), 양옆 검정.
#    bg_floor -> floor_map -> floor_comp 입력 1(배경). 물결(입력 0)은 칸 밖에도 그대로 그려진다.
#    배경만 바꾸고 floor_comp/floor_out 크기(1280x720)는 그대로라서 라이다 보정 좌표(u, v)는 바뀌지 않는다.
#    proj_w/proj_h는 프로젝터 화면 비율(1920x1200 -> 1.6 : 1). 1280x720 출력이 창에서 16:10으로 늘어나는 것을 보정해
#    실제 바닥에서 정사각형으로 보이게 한다.
# ============================================

ASPECT_OUTS = {'front': '/project1/front_out', 'side': '/project1/side_out', 'floor': '/project1/floor_comp'}
ASPECT_INPUT = {'front': 0, 'side': 0, 'floor': 1}      # map을 끼울 입력 번호 (floor_comp 입력 1 = 배경 bg_floor)
ASPECT_DEFAULTS = {
    'front': dict(screen_w=1.6, screen_h=1.5, proj_w=2.66, proj_h=1.5),      # 정면 스크린 1.6 x 1.5m (2026-12-13 현장 확인)
    'side': dict(screen_w=2.66, screen_h=1.5, proj_w=2.66, proj_h=1.5),
    'floor': dict(screen_w=1.0, screen_h=1.0, proj_w=1.6, proj_h=1.0),
}
ASPECT_RES = (1280, 720)

ASPECT_SHADER = '''
uniform vec4 uRect;   // 영상이 들어갈 칸: 왼쪽 아래 x, y, 폭, 높이 (출력 화면 비율 0..1)
uniform vec4 uOpt;    // x: 1 = 칸을 꽉 채움(넘치는 부분 자름), 0 = 전체를 넣음(남는 곳 검정)
                      // y: 실제 화면 비율 / 출력 비율 (출력이 창에서 늘어나는 만큼 보정, 16:9 프로젝터면 1)
out vec4 fragColor;
void main() {
    vec2 local = (vUV.st - uRect.xy) / uRect.zw;
    vec4 black = vec4(0.0, 0.0, 0.0, 1.0);
    if (any(lessThan(local, vec2(0.0))) || any(greaterThan(local, vec2(1.0)))) {
        fragColor = TDOutputSwizzle(black);
        return;
    }
    vec2 rectPx = uTDOutputInfo.res.zw * uRect.zw;
    float rectA = rectPx.x / rectPx.y * uOpt.y;
    float srcA = uTD2DInfos[0].res.z / uTD2DInfos[0].res.w;
    vec2 s = vec2(1.0);
    if (uOpt.x > 0.5) {
        if (srcA > rectA) s.x = rectA / srcA; else s.y = srcA / rectA;
    } else {
        if (srcA > rectA) s.y = srcA / rectA; else s.x = rectA / srcA;
    }
    vec2 suv = (local - 0.5) * s + 0.5;
    vec4 c = black;
    if (all(greaterThanEqual(suv, vec2(0.0))) && all(lessThanEqual(suv, vec2(1.0))))
        c = vec4(texture(sTD2DInputs[0], suv).rgb, 1.0);
    fragColor = TDOutputSwizzle(c);
}
'''


def _aspect_map(face):
    return op('/project1/%s_map' % face)


def aspect(face='front', screen_w=None, screen_h=None, proj_w=None, proj_h=None,
           offset_x=None, offset_y=None, fill=None):
    """값을 안 넣은 항목은 지난번 값(<면>_map에 저장)을, 처음이면 기본값을 쓴다."""
    if face not in ASPECT_OUTS:
        print('!! 면 이름은', ', '.join(ASPECT_OUTS), '중 하나')
        return
    d = dict(ASPECT_DEFAULTS[face], offset_x=0.0, offset_y=0.0, fill=True)
    old = _aspect_map(face)
    if old is not None:
        d.update(old.fetch('aspect', {}) or {})
    for k, v in (('screen_w', screen_w), ('screen_h', screen_h), ('proj_w', proj_w), ('proj_h', proj_h),
                 ('offset_x', offset_x), ('offset_y', offset_y)):
        if v is not None:
            d[k] = float(v)
    if fill is not None:
        d['fill'] = bool(fill)
    offset_x, offset_y, fill = d['offset_x'], d['offset_y'], d['fill']
    out = op(ASPECT_OUTS[face])
    if out is None:
        print('!! %s 없음 (장면 설치 먼저)' % ASPECT_OUTS[face])
        return
    P = op('/project1')
    g = _aspect_map(face)
    if g is None:
        k = ASPECT_INPUT[face]
        if len(out.inputs) <= k:
            print('!! %s 입력 %d이 없음' % (out.path, k))
            return
        src = out.inputs[k]
        dat = P.op('%s_map_glsl' % face) or P.create(textDAT, '%s_map_glsl' % face)
        g = P.create(glslTOP, '%s_map' % face)
        g.par.pixeldat = dat.path
        g.nodeX, g.nodeY = out.nodeX - 100, out.nodeY - 120
        dat.nodeX, dat.nodeY = g.nodeX - 200, g.nodeY
        g.inputConnectors[0].connect(src)
        out.inputConnectors[k].connect(g)
        print('  %s -> %s -> %s 연결' % (src.name, g.name, out.name))
    dat = P.op('%s_map_glsl' % face)
    dat.text = ASPECT_SHADER
    g.par.outputresolution = 'custom'
    g.par.resolutionw, g.par.resolutionh = ASPECT_RES
    try:
        if g.seq.vec.numBlocks < 2:
            g.seq.vec.numBlocks = 2
    except Exception:
        pass

    w = d['screen_w'] / d['proj_w']
    h = d['screen_h'] / d['proj_h']
    x0 = 0.5 - w / 2 + float(offset_x) / d['proj_w']
    y0 = 0.5 - h / 2 + float(offset_y) / d['proj_h']
    g.par.vec0name, g.par.vec1name = 'uRect', 'uOpt'
    g.par.vec0valuex, g.par.vec0valuey, g.par.vec0valuez, g.par.vec0valuew = x0, y0, w, h
    g.par.vec1valuex = 1 if fill else 0
    g.par.vec1valuey = (d['proj_w'] / d['proj_h']) / (float(ASPECT_RES[0]) / ASPECT_RES[1])
    g.store('aspect', dict(d, offset_x=float(offset_x), offset_y=float(offset_y), fill=bool(fill)))
    g.cook(force=True)
    if g.errors():
        print('!! 오류:', g.errors())
    if x0 < 0 or y0 < 0 or x0 + w > 1.0001 or y0 + h > 1.0001:
        print('  !! 스크린이 투사 화면 밖으로 나감: 값 확인 (영상 일부가 잘림)')
    print('%s: 스크린 %.2f x %.2f / 투사 %.2f x %.2f, 칸 x %.3f~%.3f, y %.3f~%.3f, %s' % (
        face, d['screen_w'], d['screen_h'], d['proj_w'], d['proj_h'],
        x0, x0 + w, y0, y0 + h, '꽉 채움(넘치는 부분 자름)' if fill else '전체 넣음'))
    src = g.inputs[0] if g.inputs else None
    if src is not None:
        sa = src.width / max(src.height, 1)
        ra = w * d['proj_w'] / max(h * d['proj_h'], 1e-6)
        print('  원본 %s %dx%d (비율 %.2f), 스크린 비율 %.2f -> 디자인 원본은 %dx%d 비율로 받으면 잘림 없음' % (
            src.name, src.width, src.height, sa, ra, round(720 * ra), 720))


def aspect_off(face='front'):
    g = _aspect_map(face)
    out = op(ASPECT_OUTS.get(face, ''))
    if g is None:
        print('%s_map 없음 (이미 원래대로)' % face)
        return
    src = g.inputs[0] if g.inputs else None
    if out is not None and src is not None:
        out.inputConnectors[ASPECT_INPUT.get(face, 0)].connect(src)
    dat = op('/project1/%s_map_glsl' % face)
    g.destroy()
    if dat is not None:
        dat.destroy()
    print('%s: 원래대로 (%s -> %s)' % (face, src.name if src else '?', out.name if out else '?'))


def aspect_status():
    for f in ASPECT_OUTS:
        g = _aspect_map(f)
        print('  %s: %s' % (f, '없음 (원본 그대로)' if g is None else g.fetch('aspect', '?')))


print('aspect("front") / aspect("floor") / aspect("front", screen_w=, proj_w=, offset_x=) / aspect_off("front") / aspect_status()')
