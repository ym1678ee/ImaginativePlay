"""스캔 처리 파이프라인: 거리 필터 -> 배경 제거 -> ROI -> 클러스터링 -> 추적.

좌표계(센서 좌표, mm): 센서가 원점, +y가 각도 0도 방향, +x가 각도 90도 방향.
    x = d*sin(a),  y = d*cos(a)
투사 좌표로의 보정(4점)은 다음 단계에서 이 출력 뒤에 붙인다.
"""
import json
import math

import numpy as np


def polar_to_xy(angles_deg, dists):
    a = np.radians(angles_deg)
    return np.column_stack((dists * np.sin(a), dists * np.cos(a)))


class Background:
    """각도 구간(bin)별 배경 거리. 소품/벽처럼 항상 있는 것을 발로 오인하지 않게 한다."""

    def __init__(self, bin_deg=1.0, tol_mm=80.0, min_presence=0.1):
        self.bin_deg = bin_deg
        self.tol_mm = tol_mm
        self.min_presence = min_presence
        self.nbins = int(round(360.0 / bin_deg))
        self.dist = np.full(self.nbins, np.nan)

    def _bins(self, angles):
        return (angles / self.bin_deg).astype(int) % self.nbins

    def learn(self, scans):
        """scans: [(angles, dists), ...]. bin별 중앙값. 스캔의 min_presence 이상에서 값이 있으면 배경으로 인정
        (모서리나 반사가 약한 물체는 반사가 간헐적이라 절반 기준으로는 배경에서 빠진다)."""
        samples = [[] for _ in range(self.nbins)]
        for angles, dists in scans:
            ok = dists > 0
            for b, d in zip(self._bins(angles[ok]), dists[ok]):
                samples[b].append(d)
        need = max(1.0, len(scans) * self.min_presence)
        for b, s in enumerate(samples):
            self.dist[b] = float(np.median(s)) if len(s) >= need else np.nan

    def foreground_mask(self, angles, dists):
        """배경보다 tol 이상 센서 쪽에 있는 점만 True. 배경 정보가 없는 방향은 모두 True."""
        bg = self.dist[self._bins(angles)]
        return np.isnan(bg) | (dists < bg - self.tol_mm)

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"bin_deg": self.bin_deg,
                       "dist": [None if np.isnan(d) else round(d, 1) for d in self.dist]}, f)

    def load(self, path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if abs(data["bin_deg"] - self.bin_deg) > 1e-9:
            raise ValueError("배경 파일의 bin_deg가 설정과 다릅니다. 배경을 다시 학습하세요.")
        self.dist = np.array([np.nan if d is None else d for d in data["dist"]])

    def coverage(self):
        return float(np.mean(~np.isnan(self.dist)))


def cluster(xy, gap_mm):
    """각도순으로 정렬된 점들을 인접 거리 gap_mm 기준으로 묶는다. 0도/360도 경계도 이어 붙인다."""
    n = len(xy)
    if n == 0:
        return []
    steps = np.hypot(*(xy[1:] - xy[:-1]).T) if n > 1 else np.array([])
    cuts = np.where(steps > gap_mm)[0] + 1
    segs = np.split(xy, cuts)
    if len(segs) > 1 and math.dist(xy[-1], xy[0]) <= gap_mm:
        segs[0] = np.vstack((segs[-1], segs[0]))
        segs.pop()
    return segs


class Tracker:
    """발 ID 유지. 가장 가까운 이전 트랙에 이어 붙이고, 사라지면 hold_frames 동안 마지막 위치를 유지한다."""

    def __init__(self, match_mm, hold_frames, smooth):
        self.match_mm = match_mm
        self.hold_frames = hold_frames
        self.smooth = smooth  # 0이면 평활 없음, 0~1 클수록 이전 값을 더 유지
        self.tracks = {}  # id -> {"pos": np.array, "missed": int}

    def update(self, centers):
        centers = [np.asarray(c, dtype=float) for c in centers]
        unmatched = list(range(len(centers)))
        for tid, tr in sorted(self.tracks.items()):
            best, best_d = None, self.match_mm
            for i in unmatched:
                d = math.dist(tr["pos"], centers[i])
                if d <= best_d:
                    best, best_d = i, d
            if best is None:
                tr["missed"] += 1
            else:
                unmatched.remove(best)
                tr["pos"] = self.smooth * tr["pos"] + (1 - self.smooth) * centers[best]
                tr["missed"] = 0
        for i in unmatched:
            tid = 0
            while tid in self.tracks:
                tid += 1
            self.tracks[tid] = {"pos": np.array(centers[i], dtype=float), "missed": 0}
        self.tracks = {k: v for k, v in self.tracks.items() if v["missed"] <= self.hold_frames}
        return [(tid, tr["pos"][0], tr["pos"][1], tr["missed"] > 0)
                for tid, tr in sorted(self.tracks.items())]


class Pipeline:
    def __init__(self, cfg):
        self.cfg = cfg
        p = cfg["pipeline"]
        self.bg = Background(cfg["background"]["bin_deg"], cfg["background"]["tolerance_mm"],
                             cfg["background"].get("min_presence", 0.1))
        self.tracker = Tracker(p["match_mm"], p["hold_frames"], p["smoothing"])
        self.use_bg = False

    def filter_points(self, angles, dists, use_roi=True, use_bg=True):
        p = self.cfg["pipeline"]
        keep = (dists >= p["min_dist_mm"]) & (dists <= p["max_dist_mm"])
        angles, dists = angles[keep], dists[keep]
        if use_bg and self.use_bg and len(dists):
            m = self.bg.foreground_mask(angles, dists)
            angles, dists = angles[m], dists[m]
        xy = polar_to_xy(angles, dists)
        if use_roi and len(xy):
            r = self.cfg["roi"]
            m = ((xy[:, 0] >= r["x_min"]) & (xy[:, 0] <= r["x_max"]) &
                 (xy[:, 1] >= r["y_min"]) & (xy[:, 1] <= r["y_max"]))
            xy = xy[m]
        return xy

    def detect(self, angles, dists):
        """한 스캔에서 발 후보 중심 목록 [(x, y, 포인트 수)]을 반환."""
        p = self.cfg["pipeline"]
        xy = self.filter_points(angles, dists)
        feet = []
        for seg in cluster(xy, p["gap_mm"]):
            if len(seg) < p["min_points"]:
                continue
            extent = math.hypot(np.ptp(seg[:, 0]), np.ptp(seg[:, 1]))
            if not (p["foot_width_min_mm"] <= extent <= p["foot_width_max_mm"]):
                continue
            c = seg.mean(axis=0)
            feet.append((float(c[0]), float(c[1]), len(seg)))
        return feet

    def process(self, angles, dists):
        """발 목록 [(id, x, y, held)] 반환 (좌표 mm, 센서 좌표)."""
        feet = self.detect(angles, dists)
        return self.tracker.update([(x, y) for x, y, _ in feet])
