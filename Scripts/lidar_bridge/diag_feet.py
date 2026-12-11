"""발이 안 잡힐 때 원인을 찾는 진단 도구.

N초 동안 스캔을 받아, 배경 제거 뒤 남은 물체(후보)를 ROI/거리 제한 없이 모은 다음
각 후보가 왜 발로 인정되지 않았는지(ROI 밖, 거리 상한 밖, 포인트 부족, 폭 범위 밖)를 집계한다.

    python diag_feet.py            # 20초, 그동안 평소처럼 걸어 다닌다
    python diag_feet.py 30         # 30초
    python diag_feet.py --no-bg    # 배경 제거 없이 (배경 학습이 의심될 때)

COM 포트를 쓰므로 view.py, main.py와 동시에 켜지 말 것.
"""
import argparse
import json
import math
import os
import sys
import time
from collections import Counter

import numpy as np

from driver import LidarDriver
from pipeline import Pipeline, cluster, polar_to_xy

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seconds", nargs="?", type=float, default=20.0)
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--port")
    ap.add_argument("--no-bg", action="store_true")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)
    s, p, r = cfg["serial"], cfg["pipeline"], cfg["roi"]
    pipe = Pipeline(cfg)
    bg_path = os.path.join(HERE, cfg["background"]["file"])
    if not args.no_bg and os.path.exists(bg_path):
        pipe.bg.load(bg_path)
        pipe.use_bg = True
    print(f"배경 제거: {'켜짐' if pipe.use_bg else '꺼짐'}")
    print(f"현재 ROI: x {r['x_min']}~{r['x_max']}, y {r['y_min']}~{r['y_max']} mm / "
          f"거리 {p['min_dist_mm']}~{p['max_dist_mm']} mm / 최소 {p['min_points']}포인트, "
          f"폭 {p['foot_width_min_mm']}~{p['foot_width_max_mm']} mm")

    drv = LidarDriver(args.port or s["port"], s["baud"], s["no_data_timeout_s"], s["reconnect_delay_s"])
    drv.start()
    print(f"{args.seconds:.0f}초 동안 기록합니다. 센서 앞을 평소처럼 걸어 다니세요. (시작 2초는 데이터 없음)")

    reasons = Counter()
    accepted_xy, rejected = [], []      # 발로 인정된 위치 / (x, y, 이유)
    scans = 0
    t_end = time.time() + args.seconds + 2
    try:
        while time.time() < t_end:
            sc = drv.get_scan(timeout=0.5)
            if sc is None:
                continue
            scans += 1
            a, d = sc.angles, sc.dists
            keep = d >= p["min_dist_mm"]
            a, d = a[keep], d[keep]
            if pipe.use_bg and len(d):
                m = pipe.bg.foreground_mask(a, d)
                a, d = a[m], d[m]
            xy = polar_to_xy(a, d)
            dist = np.hypot(xy[:, 0], xy[:, 1]) if len(xy) else np.zeros(0)
            for seg_idx in _segments(xy, p["gap_mm"]):
                seg = xy[seg_idx]
                cx, cy = seg.mean(axis=0)
                ext = math.hypot(np.ptp(seg[:, 0]), np.ptp(seg[:, 1]))
                why = []
                if dist[seg_idx].max() > p["max_dist_mm"]:
                    why.append("거리 상한 밖")
                if not (r["x_min"] <= cx <= r["x_max"] and r["y_min"] <= cy <= r["y_max"]):
                    why.append("ROI 밖")
                if len(seg) < p["min_points"]:
                    why.append("포인트 부족")
                if not (p["foot_width_min_mm"] <= ext <= p["foot_width_max_mm"]):
                    why.append("폭 범위 밖")
                if why:
                    for w in why:
                        reasons[w] += 1
                    rejected.append((cx, cy, ",".join(why), len(seg), ext))
                else:
                    reasons["발로 인정"] += 1
                    accepted_xy.append((cx, cy))
    finally:
        drv.stop()

    print(f"\n스캔 {scans}회")
    if not reasons:
        print("배경 제거 뒤 남은 물체가 하나도 없습니다. -> 걸은 사람까지 배경으로 학습됐거나 센서 높이/방향 문제."
              " --no-bg로 다시 돌려 보세요.")
        return
    print("후보 판정 횟수:", dict(reasons))
    if accepted_xy:
        a = np.array(accepted_xy)
        print(f"발로 인정된 위치 범위: x {a[:,0].min():.0f}~{a[:,0].max():.0f}, y {a[:,1].min():.0f}~{a[:,1].max():.0f} mm")
    if rejected:
        rj = np.array([(x, y) for x, y, *_ in rejected])
        print(f"걸러진 후보 위치 범위: x {rj[:,0].min():.0f}~{rj[:,0].max():.0f}, y {rj[:,1].min():.0f}~{rj[:,1].max():.0f} mm")
        # 자주 나온 위치(30cm 격자) 상위
        grid = Counter((round(x / 300) * 300, round(y / 300) * 300, w) for x, y, w, *_ in rejected)
        print("걸러진 후보가 많이 나온 곳 (30cm 격자, 이유, 횟수):")
        for (gx, gy, w), n in grid.most_common(12):
            print(f"  x {gx:6.0f}  y {gy:6.0f}  ({math.hypot(gx, gy)/1000:.1f} m)  {w}  {n}회")
        pts = np.array([n for *_, n, _ in rejected]); ext = np.array([e for *_, e in rejected])
        print(f"걸러진 후보의 포인트 수 중앙값 {np.median(pts):.0f}, 폭 중앙값 {np.median(ext):.0f} mm")


def _segments(xy, gap_mm):
    """pipeline.cluster와 같은 규칙으로 나눈 뒤, 각 덩어리의 원래 인덱스를 돌려준다."""
    if len(xy) == 0:
        return []
    out, start = [], 0
    for i in range(1, len(xy) + 1):
        if i == len(xy) or np.hypot(*(xy[i] - xy[i - 1])) > gap_mm:
            out.append(np.arange(start, i))
            start = i
    # 0도/360도 경계: 처음과 마지막 덩어리가 가까우면 합친다
    if len(out) > 1 and np.hypot(*(xy[0] - xy[-1])) <= gap_mm:
        out[0] = np.concatenate((out[-1], out[0]))
        out.pop()
    return out


if __name__ == "__main__":
    sys.exit(main())
