"""임시 보정(물결 테스트용): 센서 영역의 직사각형을 투사 화면(targets)에 그대로 대응시켜 calibration.json을 만든다.

센서도 프로젝터도 없이 TD에서 발 원과 존 물결을 볼 수 있게 하는 용도다. 실제 바닥 투사와는 맞지 않는다.
실제 투사 위치가 맞아야 할 때는 calibrate.py로 마커 4개를 측정해 이 파일을 덮어쓴다 (SITE_SETUP.md 9장).

사용법 (Scripts/lidar_bridge 폴더에서)
  python make_test_calibration.py                 # ROI 가로폭, 앞쪽 y 1350부터 16:9 비율로 만든다
  python make_test_calibration.py --y-min 1500    # 사각형의 앞쪽 시작 y(mm) 변경
  python make_test_calibration.py --x-min -1000 --x-max 1000   # 가로 범위 변경
  python make_test_calibration.py --dry           # 저장하지 않고 결과만 본다

대응: 사각형의 왼쪽 아래 -> targets[0], 오른쪽 아래 -> targets[1], 오른쪽 위 -> targets[2], 왼쪽 위 -> targets[3].
센서 좌표에서 x는 오른쪽, y는 센서에서 멀어지는 방향이므로 TD 화면에서는 오른쪽이 +u, 먼 쪽이 +v(위)가 된다.
기존 calibration.json은 덮어쓰기 전에 calibration.bak_날짜시각.json으로 보관한다.
"""
import argparse
import os
import shutil
import time

from calibration import Calibration, aspect_warning, check_quad
from main import HERE, load_config


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--x-min", type=float)
    ap.add_argument("--x-max", type=float)
    ap.add_argument("--y-min", type=float, default=None, help="기본: ROI y_min + 150mm")
    ap.add_argument("--dry", action="store_true", help="저장하지 않고 결과만 출력")
    args = ap.parse_args()

    cfg = load_config(args.config)
    roi, ccfg = cfg["roi"], cfg["calibration"]
    x0 = roi["x_min"] if args.x_min is None else args.x_min
    x1 = roi["x_max"] if args.x_max is None else args.x_max
    y0 = roi["y_min"] + 150 if args.y_min is None else args.y_min
    aspect = ccfg.get("canvas_aspect") or 16 / 9
    t = ccfg["targets"]
    # 사각형 높이: targets의 u, v 범위 비율까지 고려해 u 1.0 : v 1.0 이 canvas_aspect가 되게 한다
    du = abs(t[1][0] - t[0][0])
    dv = abs(t[3][1] - t[0][1])
    height = (x1 - x0) / du * dv / aspect
    y1 = y0 + height

    src = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    problem = check_quad(src)
    if problem:
        raise SystemExit(f"사각형이 보정에 맞지 않습니다: {problem}")
    cal = Calibration.from_points(src, t)

    print(f"센서 사각형: x {x0:.0f}~{x1:.0f}, y {y0:.0f}~{y1:.0f}mm  (가로 {x1 - x0:.0f} x 세로 {height:.0f})")
    if y1 > roi["y_max"]:
        print(f"!! 사각형 위쪽({y1:.0f})이 ROI y_max({roi['y_max']})를 넘습니다. --y-min을 줄이거나 --x-min/--x-max로 가로폭을 줄이세요.")
    su, sv = cal.span_mm()
    print(f"u 1.0 = 센서상 약 {su:.0f}mm, v 1.0 = 약 {sv:.0f}mm")
    warn = aspect_warning(su, sv, ccfg.get("canvas_aspect"), ccfg.get("aspect_tolerance", 0.15))
    print(warn or "비율 확인: OK")
    for z in cfg["zones"]["list"]:
        u, v = cal.apply(z["x"], z["y"])
        inside = 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0
        print(f"  존 {z['id']} ({z['x']}, {z['y']}) -> 투사 ({u:.2f}, {v:.2f})" + ("" if inside else "  !! 화면 밖"))

    if args.dry:
        print("(--dry: 저장하지 않았습니다)")
        return
    path = os.path.join(HERE, ccfg["file"])
    if os.path.exists(path):
        bak = os.path.join(HERE, f"calibration.bak_{time.strftime('%Y%m%d_%H%M')}.json")
        shutil.copy2(path, bak)
        print(f"기존 보정 보관: {bak}")
    cal.save(path)
    print(f"저장: {path}  (임시 보정: 실제 바닥 투사와는 맞지 않습니다)")


if __name__ == "__main__":
    main()
