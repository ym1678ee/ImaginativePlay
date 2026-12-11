"""TD Script TOP `ripple_img`에 붙여 넣는 물결 이펙트 (존 중심에서 퍼지는 동심원).

TD에서의 사용법은 프로젝트 루트의 TD_RIPPLE.md 참고.
Script TOP의 콜백 DAT 내용을 이 파일 전체로 교체하면 된다 (onSetupParameters 등 기본 함수가 없어도 동작함).

입력: Table DAT `ripples` (헤더 zone,u,y,t0 / 행마다 물결 1개)
  u  = 존 중심의 투사 좌표 u (0~1, 왼쪽이 0)
  y  = v x 9/16 (화면 가로를 1로 놓은 세로 좌표, 오른쪽 위 방향이 +)
  t0 = 시작 시각 (absTime.seconds)
출력: 640x360 RGBA (premultiplied alpha, 검정 투명 배경). 가로 1.0 = 캔버스 가로.

render_ripples()는 TD 없이도 돌아가는 순수 함수라 파이썬에서 단독 테스트할 수 있다.
"""
import numpy as np

W, H = 640, 360             # 이펙트 해상도. 렌더 해상도(1280x720)의 절반이며 크레파스 스타일이라 충분
ASPECT = H / W              # 0.5625 (16:9). TD_RECEIVER.md의 ASPECT와 같아야 한다
LIFE = 2.0                  # 링 하나의 수명(초). 이 시간 동안 퍼지며 서서히 사라짐
SPEED = 0.22                # 퍼지는 속도 (캔버스 가로 길이/초). 2초 동안 가로의 약 44%까지
RING_W = 0.012              # 링 두께 (캔버스 가로 길이 단위, 가우시안 폭)
N_RINGS = 3                 # 동심원 개수
RING_DELAY = 0.25           # 뒤따르는 링의 시작 지연(초)
TOTAL_LIFE = LIFE + (N_RINGS - 1) * RING_DELAY   # 물결 전체 수명 (2.5초). watchdog의 RIPPLE_LIFE는 이보다 크게
COLOR = np.array([0.45, 0.85, 1.0], dtype=np.float32)   # RGB

# 픽셀 좌표 (캐시). 행 0 = 화면 아래, 열 0 = 화면 왼쪽. 세로는 ASPECT를 곱해 가로와 같은 단위로 맞춘다
_X = ((np.arange(W, dtype=np.float32) + 0.5) / W)[None, :]
_Y = (((np.arange(H, dtype=np.float32) + 0.5) / H) * ASPECT)[:, None]


_EMPTY = None               # 물결이 없을 때 돌려줄 투명 이미지 (매 프레임 새로 만들지 않음)


def render_ripples(rows, now):
    """rows: [(u, y, t0), ...] -> (H, W, 4) float32 RGBA."""
    global _EMPTY
    live = [(u, y, now - t0) for u, y, t0 in rows if 0 <= now - t0 <= TOTAL_LIFE]
    if not live:                                         # 물결이 없으면 계산 생략 (노트북에서 약 8ms 절약)
        if _EMPTY is None or _EMPTY.shape != (H, W, 4):
            _EMPTY = np.zeros((H, W, 4), dtype=np.float32)
        return _EMPTY
    inten = np.zeros((H, W), dtype=np.float32)
    for u, y, age in live:
        d2 = (_X - u) ** 2 + (_Y - y) ** 2               # 제곱 거리 (sqrt는 링 근처 픽셀에만 계산)
        for k in range(N_RINGS):
            a = age - k * RING_DELAY
            fade = 1.0 - a / LIFE
            if a <= 0 or fade <= 0:
                continue
            r = SPEED * a
            lo, hi = max(r - 3 * RING_W, 0.0), r + 3 * RING_W   # 가우시안이 거의 0이 되는 범위만 계산
            m = (d2 > lo * lo) & (d2 < hi * hi)
            inten[m] += fade * np.exp(-(((np.sqrt(d2[m]) - r) / RING_W) ** 2))
    np.clip(inten, 0.0, 1.0, out=inten)
    img = np.empty((H, W, 4), dtype=np.float32)
    img[..., :3] = inten[..., None] * COLOR
    img[..., 3] = inten
    return img


def onCook(scriptOp):
    tbl = op('ripples')
    rows = []
    for r in range(1, tbl.numRows):                      # 0행은 헤더
        try:
            rows.append((float(tbl[r, 'u']), float(tbl[r, 'y']), float(tbl[r, 't0'])))
        except (TypeError, ValueError):                  # 이상한 행은 건너뜀
            pass
    scriptOp.copyNumpyArray(render_ripples(rows, absTime.seconds))
    return
