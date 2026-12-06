"""좌표 보정: 센서 좌표(mm) -> 투사 좌표 (호모그래피, 4점 이상).

투사 좌표는 config.json의 calibration.targets와 같은 좌표계를 쓴다.
기본값은 0~1로 정규화한 좌표(원점 왼쪽 아래, +v 위쪽: TouchDesigner 텍스처 UV 관례)이고,
픽셀 좌표로 쓰고 싶으면 targets를 픽셀 값으로 바꾸면 된다.
"""
import json
import math
import time

import numpy as np


def _normalizer(p):
    """Hartley 정규화: 점들을 중심 0, 평균 거리 sqrt(2)로. mm와 0~1처럼 단위가 달라도 안정적으로 푼다."""
    c = p.mean(axis=0)
    mean_d = np.mean(np.hypot(*(p - c).T))
    s = math.sqrt(2) / max(mean_d, 1e-9)
    return np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1.0]])


def _apply(T, p):
    h = np.column_stack((p, np.ones(len(p)))) @ T.T
    return h[:, :2] / h[:, 2:3]


def compute_homography(src, dst):
    """src(센서 mm) -> dst(투사 좌표) 3x3 행렬. 점 4개 이상 (5개 이상이면 최소제곱)."""
    src = np.asarray(src, dtype=float)
    dst = np.asarray(dst, dtype=float)
    if len(src) < 4 or len(src) != len(dst):
        raise ValueError("대응점이 4쌍 이상 필요합니다")
    Ts, Td = _normalizer(src), _normalizer(dst)
    s, d = _apply(Ts, src), _apply(Td, dst)
    rows = []
    for (x, y), (u, v) in zip(s, d):
        rows.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        rows.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    _, _, vt = np.linalg.svd(np.array(rows))
    Hn = vt[-1].reshape(3, 3)
    H = np.linalg.inv(Td) @ Hn @ Ts
    return H / H[2, 2]


def _cross_signs(p):
    n = len(p)
    edges = [p[(i + 1) % n] - p[i] for i in range(n)]
    return [edges[i][0] * edges[(i + 1) % n][1] - edges[i][1] * edges[(i + 1) % n][0] for i in range(n)]


def _is_convex(p):
    c = _cross_signs(p)
    return all(v > 0 for v in c) or all(v < 0 for v in c)


def check_quad(src, min_area_mm2=5e4, min_edge_mm=300.0):
    """센서 좌표 점들이 targets 순서대로 볼록 사각형을 이루는지 검사. 문제가 있으면 원인 메시지, 없으면 None."""
    p = np.asarray(src, dtype=float)
    n = len(p)
    pts = "  ".join(f"M{i + 1}({x:.0f},{y:.0f})" for i, (x, y) in enumerate(p))
    dists = [math.dist(p[i], p[j]) for i in range(n) for j in range(i + 1, n)]
    if min(dists) < min_edge_mm:
        i, j = min(((i, j) for i in range(n) for j in range(i + 1, n)), key=lambda ij: math.dist(p[ij[0]], p[ij[1]]))
        return (f"M{i + 1}와 M{j + 1}가 {math.dist(p[i], p[j]):.0f}mm로 너무 가깝습니다 "
                f"({min_edge_mm:.0f}mm 이상 떨어뜨리세요). {pts}")
    sv = np.linalg.svd(p - p.mean(axis=0), compute_uv=False)
    if sv[1] / sv[0] < 0.1:
        return f"4점이 거의 한 직선 위에 있습니다. 마커를 사각형 모양으로 흩어 놓으세요. {pts}"
    if not _is_convex(p):
        from itertools import permutations
        for perm in permutations(range(1, n)):
            order = (0,) + perm
            if _is_convex(p[list(order)]):
                chain = "->".join(f"M{i + 1}" for i in order)
                return (f"마커 순서가 꼬였습니다. 측정 위치로는 {chain} 순서가 사각형을 한 바퀴 돕니다. "
                        f"마커 번호와 투사 목표 순서를 맞춰 다시 측정하세요. {pts}")
        return f"한 점이 다른 점들이 만든 삼각형 안쪽에 있어 사각형이 되지 않습니다. 마커를 넓게 펼치세요. {pts}"
    area = 0.5 * abs(sum(p[i][0] * p[(i + 1) % n][1] - p[(i + 1) % n][0] * p[i][1] for i in range(n)))
    if area < min_area_mm2:
        return f"마커가 만드는 면적이 너무 작습니다 ({area / 1e6:.2f}m2). {pts}"
    return None


def aspect_warning(su, sv, canvas_aspect, tolerance=0.15):
    """투사 좌표 u 1.0 : v 1.0이 센서상 길이 su : sv(mm)일 때, 실제 투사 화면의 가로:세로 비율(canvas_aspect)과
    tolerance(비율 오차) 넘게 다르면 경고 문구, 아니면 None. targets가 0~1 정규화 좌표일 때만 의미가 있다."""
    if not canvas_aspect or sv <= 0:
        return None
    ratio = su / sv
    err = abs(ratio - canvas_aspect) / canvas_aspect
    if err <= tolerance:
        return None
    return (f"[비율 경고] u 1.0 : v 1.0 = {su:.0f} : {sv:.0f}mm (비율 {ratio:.2f}), 투사 화면 가로:세로는 "
            f"{canvas_aspect:.2f}여야 합니다 ({err * 100:.0f}% 차이). 마커 번호가 센서 화면이 아니라 "
            f"투사 화면 기준(1=왼쪽 아래, 2=오른쪽 아래, 3=오른쪽 위, 4=왼쪽 위)인지, 마커를 투사된 점 위에 "
            f"붙였는지 확인하세요.")


class Calibration:
    def __init__(self, H, src, dst):
        self.H = np.asarray(H, dtype=float)
        self.src = np.asarray(src, dtype=float)
        self.dst = np.asarray(dst, dtype=float)
        self.Hinv = np.linalg.inv(self.H)

    @classmethod
    def from_points(cls, src, dst):
        return cls(compute_homography(src, dst), src, dst)

    def apply(self, x, y):
        w = self.H[2, 0] * x + self.H[2, 1] * y + self.H[2, 2]
        if abs(w) < 1e-12:
            return float("nan"), float("nan")
        return ((self.H[0, 0] * x + self.H[0, 1] * y + self.H[0, 2]) / w,
                (self.H[1, 0] * x + self.H[1, 1] * y + self.H[1, 2]) / w)

    def inverse(self, u, v):
        w = self.Hinv[2, 0] * u + self.Hinv[2, 1] * v + self.Hinv[2, 2]
        return ((self.Hinv[0, 0] * u + self.Hinv[0, 1] * v + self.Hinv[0, 2]) / w,
                (self.Hinv[1, 0] * u + self.Hinv[1, 1] * v + self.Hinv[1, 2]) / w)

    def span_mm(self):
        """출력 좌표 첫 축/둘째 축이 0에서 1(단위 길이)만큼 갈 때 센서상 거리(mm). 실제 투사 크기와 비교하는 용도."""
        c = self.dst.mean(axis=0)
        out = []
        for axis in (0, 1):
            a, b = c.copy(), c.copy()
            a[axis] -= 0.5
            b[axis] += 0.5
            out.append(math.dist(self.inverse(*a), self.inverse(*b)))
        return out

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"created": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "H": self.H.tolist(), "src": self.src.tolist(), "dst": self.dst.tolist()},
                      f, indent=2)

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return cls(d["H"], d["src"], d["dst"])
