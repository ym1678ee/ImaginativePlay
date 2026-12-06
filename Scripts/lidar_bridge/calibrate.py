"""4점 보정 도구: 바닥 마커 4개의 센서 좌표를 측정해 투사 좌표 변환을 만든다.

준비
  1. TD에서 투사 화면의 targets 위치(config.json calibration.targets, 기본은 화면의
     10%/90% 네 모서리)에 점을 띄운다 (왼쪽 아래 -> 오른쪽 아래 -> 오른쪽 위 -> 왼쪽 위 순서 = 1,2,3,4번).
  2. 투사된 점 위치에 실제 바닥 마커(테이프)를 붙인다.
  3. 배경 학습이 끝난 상태에서 (python main.py --learn-bg) 이 도구를 실행한다.

사용법 (RoboStudio, main.py, view.py는 끄기)
  python calibrate.py
  python calibrate.py --port COM4

조작
  숫자 1~4   마커 N 측정 시작: 그 마커 위에 **한 발만** 올리고 약 1초 가만히 서 있기
             (다른 발은 스캔 영역 밖으로 빼거나 ROI 밖에 두기. 발이 정확히 1개 잡혀야 함.
              페트병 같은 원통형 물체를 마커 위에 세워 두고 사람은 비켜도 된다)
  마우스 오른쪽 클릭   마지막으로 고른 마커의 위치를 클릭한 곳으로 직접 지정 (센서 측정이 어려울 때)
  c          4점이 다 모였으면 계산하고 calibration.json에 저장
  l          저장된 calibration.json 불러와서 검증 모드로 보기
  r          측정값 초기화

검증: 계산하거나 불러오면 오른쪽 그림에 발의 투사 좌표가 실시간으로 표시된다.
      마커 위에 서면 그 마커에 해당하는 목표 점(보라색)에 빨간 점이 겹쳐야 한다.
"""
import argparse
import os
import time

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation
from matplotlib.patches import Rectangle

from calibration import Calibration, aspect_warning, check_quad
from driver import LidarDriver
from main import HERE, load_config
from pipeline import Pipeline

plt.rcParams["font.family"] = ["Malgun Gothic", "AppleGothic", "NanumGothic", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


class Session:
    """마커 측정 상태. GUI 없이도 테스트할 수 있게 분리."""

    def __init__(self, targets, capture_scans=10, max_spread_mm=80.0, timeout_s=8.0):
        self.targets = np.asarray(targets, dtype=float)
        self.capture_scans = capture_scans
        self.max_spread_mm = max_spread_mm
        self.timeout_s = timeout_s
        self.captured = {}  # 마커 index -> (x, y) 센서 mm
        self.active = None
        self.selected = 0
        self.buf = []
        self.deadline = 0.0
        self.msg = "숫자 1~4: 마커 측정 시작"

    def begin(self, idx, now):
        self.selected = idx
        self.active = idx
        self.buf = []
        self.deadline = now + self.timeout_s
        self.msg = f"마커 {idx + 1} 측정 중... 한 발만 올리고 가만히 서세요"

    def feed(self, feet, now):
        """스캔 한 번 처리. feet: [(id, x, y, held)]"""
        if self.active is None:
            return
        if now > self.deadline:
            self.msg = f"마커 {self.active + 1} 측정 시간 초과. 다시 시도하세요"
            self.active = None
            return
        live = [f for f in feet if not f[3]]
        if len(live) != 1:
            self.msg = f"마커 {self.active + 1}: 발이 {len(live)}개 감지됨 (정확히 1개여야 함)"
            self.buf.clear()
            return
        self.buf.append((live[0][1], live[0][2]))
        if len(self.buf) < self.capture_scans:
            return
        pts = np.array(self.buf)
        med = np.median(pts, axis=0)
        spread = float(np.max(np.hypot(*(pts - med).T)))
        idx, self.active = self.active, None
        if spread > self.max_spread_mm:
            self.msg = f"마커 {idx + 1}: 움직임이 큼 (흔들림 {spread:.0f}mm). 가만히 서서 다시"
            return
        self.captured[idx] = (float(med[0]), float(med[1]))
        self.msg = f"마커 {idx + 1} 저장: ({med[0]:.0f}, {med[1]:.0f}) mm  [{len(self.captured)}/{len(self.targets)}]"
        print(self.msg)

    def set_manual(self, x, y):
        self.captured[self.selected] = (float(x), float(y))
        self.msg = f"마커 {self.selected + 1} 직접 지정: ({x:.0f}, {y:.0f}) mm  [{len(self.captured)}/{len(self.targets)}]"
        print(self.msg)

    def reset(self):
        self.captured.clear()
        self.active = None
        self.buf = []
        self.msg = "초기화됨. 숫자 1~4: 마커 측정 시작"

    def compute(self):
        """(Calibration, 경고 메시지) 또는 (None, 이유)."""
        n = len(self.targets)
        if len(self.captured) < n:
            return None, f"마커가 {len(self.captured)}/{n}개만 측정됨"
        src = [self.captured[i] for i in range(n)]
        problem = check_quad(src)
        if problem:
            return None, problem
        return Calibration.from_points(src, self.targets), None


class App:
    def __init__(self, cfg, pipe, driver, session, cal_path, cal=None):
        self.cfg, self.pipe, self.driver, self.s = cfg, pipe, driver, session
        self.cal_path, self.cal = cal_path, cal
        self.fg_xy = np.empty((0, 2))
        self.feet = []

        lim = cfg["pipeline"]["max_dist_mm"] + 300
        self.fig, (self.ax, self.ax2) = plt.subplots(1, 2, figsize=(13, 7))
        ax = self.ax
        ax.set_aspect("equal")
        ax.set_xlim(-lim, lim)
        ax.set_ylim(-lim, lim)
        ax.set_title("센서 좌표 (mm)")
        ax.grid(alpha=0.2)
        for r in range(1000, int(lim), 1000):
            ax.add_patch(plt.Circle((0, 0), r, fill=False, ls="--", lw=0.6, color="gray"))
        ax.plot(0, 0, "k^", ms=9)
        roi = cfg["roi"]
        ax.add_patch(Rectangle((roi["x_min"], roi["y_min"]), roi["x_max"] - roi["x_min"],
                               roi["y_max"] - roi["y_min"], fill=False, ec="green", lw=1.2))
        self.fg_sc = ax.scatter([], [], s=8, c="tab:blue")
        self.foot_sc = ax.scatter([], [], s=260, facecolors="none", edgecolors="red", lw=2)
        self.mark_sc = ax.scatter([], [], s=200, c="purple", marker="*")
        self.mark_labels = []
        self.msg = ax.text(0.01, 0.99, "", transform=ax.transAxes, va="top", fontsize=10,
                           bbox=dict(fc="white", alpha=0.85, ec="none"))

        ax2 = self.ax2
        t = session.targets
        pad = 0.15 * (np.ptp(t, axis=0).max() or 1.0)
        ax2.set_xlim(t[:, 0].min() - pad, t[:, 0].max() + pad)
        ax2.set_ylim(t[:, 1].min() - pad, t[:, 1].max() + pad)
        ax2.set_aspect("equal")
        ax2.set_title("투사 좌표 (검증)")
        ax2.grid(alpha=0.3)
        ax2.scatter(t[:, 0], t[:, 1], s=200, c="purple", marker="*")
        for i, (u, v) in enumerate(t):
            ax2.text(u, v, f"  {i + 1}", color="purple", fontsize=12, fontweight="bold")
        self.proj_sc = ax2.scatter([], [], s=120, c="red")
        self.proj_msg = ax2.text(0.01, 0.99, "", transform=ax2.transAxes, va="top", fontsize=10,
                                 bbox=dict(fc="white", alpha=0.85, ec="none"))

        self.fig.canvas.mpl_connect("key_press_event", self.on_key)
        self.fig.canvas.mpl_connect("button_press_event", self.on_click)

    def on_key(self, e):
        if e.key in ("1", "2", "3", "4"):
            idx = int(e.key) - 1
            if idx < len(self.s.targets):
                self.s.begin(idx, time.time())
        elif e.key == "r":
            self.s.reset()
        elif e.key == "c":
            cal, problem = self.s.compute()
            if cal is None:
                self.s.msg = f"계산 불가: {problem}"
                print(self.s.msg)
                return
            cal.save(self.cal_path)
            self.cal = cal
            su, sv = cal.span_mm()
            self.s.msg = (f"저장 완료: {os.path.basename(self.cal_path)}  "
                          f"(출력 u 1.0 = 센서상 약 {su:.0f}mm, v 1.0 = 약 {sv:.0f}mm)")
            print(self.s.msg)
            self.check_aspect(su, sv)
        elif e.key == "l":
            if os.path.exists(self.cal_path):
                self.cal = Calibration.load(self.cal_path)
                self.s.msg = f"불러옴: {os.path.basename(self.cal_path)}"
                self.check_aspect(*self.cal.span_mm())
            else:
                self.s.msg = "calibration.json이 없습니다"

    def check_aspect(self, su, sv):
        """u:v 비율이 투사 화면 비율과 다르면 경고(창과 터미널 모두)."""
        c = self.cfg["calibration"]
        warn = aspect_warning(su, sv, c.get("canvas_aspect"), c.get("aspect_tolerance", 0.15))
        if warn:
            print(warn)
            self.s.msg += "\n" + warn
        elif c.get("canvas_aspect"):
            self.s.msg += f"\n비율 확인: u:v = {su / sv:.2f} (기대 {c['canvas_aspect']:.2f}) OK"

    def on_click(self, e):
        if e.inaxes is self.ax and e.button == 3:
            self.s.set_manual(e.xdata, e.ydata)

    def poll(self):
        while True:
            sc = self.driver.get_scan(timeout=0.01)
            if sc is None:
                break
            self.fg_xy = self.pipe.filter_points(sc.angles, sc.dists)
            self.feet = self.pipe.process(sc.angles, sc.dists)
            self.s.feed(self.feet, time.time())

    def draw(self, _=None):
        self.poll()
        empty = np.empty((0, 2))
        self.fg_sc.set_offsets(self.fg_xy if len(self.fg_xy) else empty)
        live = [(x, y) for _, x, y, h in self.feet if not h]
        self.foot_sc.set_offsets(np.array(live) if live else empty)
        pts = [self.s.captured[i] for i in sorted(self.s.captured)]
        self.mark_sc.set_offsets(np.array(pts) if pts else empty)
        for t in self.mark_labels:
            t.remove()
        self.mark_labels = [self.ax.text(x + 100, y + 100, f"M{i + 1}", color="purple", fontsize=11,
                                         fontweight="bold")
                            for i, (x, y) in sorted(self.s.captured.items())]
        conn = "연결됨" if self.driver.connected else "센서 연결 중..."
        self.msg.set_text(f"{conn}  발 {len(live)}개\n{self.s.msg}\n"
                          f"키: 1~4 측정 / 우클릭 직접 지정 / c 저장 / l 불러오기 / r 초기화")
        if self.cal is not None and live:
            self.proj_sc.set_offsets(np.array([self.cal.apply(x, y) for x, y in live]))
            self.proj_msg.set_text("보정 적용 중: 마커 위에 서서 보라색 별과 겹치는지 확인")
        else:
            self.proj_sc.set_offsets(empty)
            self.proj_msg.set_text("보정 없음 (4점 측정 후 c)" if self.cal is None else "발 없음")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--port")
    args = ap.parse_args()

    cfg = load_config(args.config)
    if args.port:
        cfg["serial"]["port"] = args.port
    pipe = Pipeline(cfg)
    bg_path = os.path.join(HERE, cfg["background"]["file"])
    if os.path.exists(bg_path):
        pipe.bg.load(bg_path)
        pipe.use_bg = True
    else:
        print("배경 파일 없음: 배경 학습을 먼저 하면 발이 정확히 1개 잡히기 쉽습니다 (python main.py --learn-bg).")

    c = cfg["calibration"]
    cal_path = os.path.join(HERE, c["file"])
    cal = Calibration.load(cal_path) if os.path.exists(cal_path) else None
    session = Session(c["targets"], c["capture_scans"], c["max_spread_mm"])

    s = cfg["serial"]
    driver = LidarDriver(s["port"], s["baud"], s["no_data_timeout_s"], s["reconnect_delay_s"])
    driver.start()
    app = App(cfg, pipe, driver, session, cal_path, cal)
    try:
        anim = FuncAnimation(app.fig, app.draw, interval=100, cache_frame_data=False)
        plt.show()
        del anim
    finally:
        driver.stop()


if __name__ == "__main__":
    main()
