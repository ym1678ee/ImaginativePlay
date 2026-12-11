"""브릿지와 같은 처리(배경 제거, ROI, 클러스터링, 추적)를 실시간으로 보여주는 뷰어.

사용법 (RoboStudio와 main.py는 끄고, COM 포트는 한 프로그램만 쓸 수 있음):
  python view.py
  python view.py --port COM4
  python view.py --snapshot out.png     # 몇 스캔 받은 뒤 그림 한 장 저장하고 종료
  pip install pyserial numpy matplotlib

화면 (센서가 원점, 위쪽이 +y = 각도 0도 방향, 단위 mm)
- 회색 점: 필터 전 스캔 포인트(거리 필터만 적용)
- 파란 점: 배경 제거와 ROI를 통과한 포인트 (= 발 후보 재료)
- 초록 사각형: ROI
- 빨간 원 + #번호: 추적 중인 발 (main.py가 OSC로 보내는 것과 같음)
- 주황 빈 원: 잠깐 안 보여서 마지막 위치를 유지 중인 발(홀드)
- 보라색 원 Z번호: 발판 존 (노랑 = 머무는 중, 초록 = 진입 이벤트 발생)
- 키: b = 배경 제거 켜기/끄기
- 마우스 왼쪽 클릭: 그 위치의 좌표를 콘솔에 출력 (config.json의 존 위치를 정할 때 사용)
"""
import argparse
import os
import time

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation
from matplotlib.patches import Rectangle

from driver import LidarDriver
from calibration import Calibration
from main import HERE, load_config, make_zone_tracker, prepare_zones
from pipeline import Pipeline, polar_to_xy
from plotfont import use_korean_font

use_korean_font()


class Viewer:
    def __init__(self, cfg, pipe, driver):
        self.cfg, self.pipe, self.driver = cfg, pipe, driver
        self.raw_xy = np.empty((0, 2))
        self.fg_xy = np.empty((0, 2))
        self.feet = []
        self.n_scans = 0
        self.rate = 0.0
        self._rate_t = time.time()
        self._rate_n = 0
        self.have_bg = pipe.use_bg

        lim = cfg["pipeline"]["max_dist_mm"] + 300
        self.fig, self.ax = plt.subplots(figsize=(8, 8))
        ax = self.ax
        ax.set_aspect("equal")
        ax.set_xlim(-lim, lim)
        ax.set_ylim(-lim, lim)
        ax.set_xlabel("x (mm)")
        ax.set_ylabel("y (mm)")
        ax.grid(alpha=0.2)
        for r in range(1000, int(lim), 1000):
            ax.add_patch(plt.Circle((0, 0), r, fill=False, ls="--", lw=0.6, color="gray"))
            ax.text(0, r, f"{r // 1000}m", color="gray", fontsize=8, ha="center")
        ax.plot(0, 0, "k^", ms=9)
        roi = cfg["roi"]
        ax.add_patch(Rectangle((roi["x_min"], roi["y_min"]),
                               roi["x_max"] - roi["x_min"], roi["y_max"] - roi["y_min"],
                               fill=False, ec="green", lw=1.2))
        self.zt = make_zone_tracker(cfg)
        self.last_event = "-"
        self.zone_patches = {}
        for z in cfg["zones"]["list"]:
            patch = plt.Circle((z["x"], z["y"]), z["r"], fc="none", ec="purple", lw=1.5)
            ax.add_patch(patch)
            ax.text(z["x"], z["y"], f"Z{z['id']}", color="purple", ha="center", va="center",
                    fontsize=10, fontweight="bold")
            self.zone_patches[z["id"]] = patch
        self.raw_sc = ax.scatter([], [], s=3, c="lightgray")
        self.fg_sc = ax.scatter([], [], s=8, c="tab:blue")
        self.live_sc = ax.scatter([], [], s=260, facecolors="none", edgecolors="red", lw=2)
        self.held_sc = ax.scatter([], [], s=260, facecolors="none", edgecolors="orange", lw=2)
        self.info = ax.text(0.01, 0.99, "", transform=ax.transAxes, va="top", fontsize=10,
                            bbox=dict(fc="white", alpha=0.8, ec="none"))
        self.labels = []
        self.fig.canvas.mpl_connect("key_press_event", self._on_key)
        self.fig.canvas.mpl_connect("button_press_event", self._on_click)

    def _on_click(self, event):
        if event.inaxes is self.ax and event.button == 1:
            print(f'클릭 좌표: {{"x": {event.xdata:.0f}, "y": {event.ydata:.0f}}}')

    def _on_key(self, event):
        if event.key == "b":
            if self.have_bg:
                self.pipe.use_bg = not self.pipe.use_bg
            else:
                print("배경 파일이 없어 켤 수 없습니다 (python main.py --learn-bg)")

    def poll(self):
        """대기 중인 스캔을 모두 처리한다 (추적기는 스캔마다 한 번씩 갱신)."""
        got = False
        while True:
            s = self.driver.get_scan(timeout=0.01)
            if s is None:
                break
            got = True
            self.n_scans += 1
            self._rate_n += 1
            self.raw_xy = self.pipe.filter_points(s.angles, s.dists, use_roi=False, use_bg=False)
            self.fg_xy = self.pipe.filter_points(s.angles, s.dists)
            self.feet = self.pipe.process(s.angles, s.dists)
            for zid in self.zt.update(self.feet, s.t):
                self.last_event = f"Z{zid} @ {time.strftime('%H:%M:%S')}"
                print(f"*** 존 진입: zone {zid}")
        now = time.time()
        if now - self._rate_t >= 1.0:
            self.rate = self._rate_n / (now - self._rate_t)
            self._rate_n, self._rate_t = 0, now
        return got

    def draw(self, _=None):
        self.poll()
        if self.n_scans == 0:
            self.info.set_text("데이터 대기 중 (시작 후 약 2초)" if self.driver.connected
                               else "센서 연결 중...")
            return
        self.raw_sc.set_offsets(self.raw_xy if len(self.raw_xy) else np.empty((0, 2)))
        self.fg_sc.set_offsets(self.fg_xy if len(self.fg_xy) else np.empty((0, 2)))
        live = [(x, y) for _, x, y, h in self.feet if not h]
        held = [(x, y) for _, x, y, h in self.feet if h]
        self.live_sc.set_offsets(np.array(live) if live else np.empty((0, 2)))
        self.held_sc.set_offsets(np.array(held) if held else np.empty((0, 2)))
        states = self.zt.states()
        for zid, patch in self.zone_patches.items():
            st = states.get(zid)
            patch.set_facecolor({"active": (0.2, 0.8, 0.2, 0.45),
                                 "pending": (1.0, 0.85, 0.0, 0.35)}.get(st, "none"))
        for t in self.labels:
            t.remove()
        self.labels.clear()
        for tid, x, y, h in self.feet:
            self.labels.append(self.ax.text(x + 120, y + 120, f"#{tid}\n({x:.0f},{y:.0f})",
                                            color="orange" if h else "red", fontsize=9))
        bg = "켜짐" if self.pipe.use_bg else ("꺼짐(b)" if self.have_bg else "파일 없음")
        self.info.set_text(
            f"{'연결됨' if self.driver.connected else '끊김'}  {self.rate:.1f}회/s\n"
            f"배경 제거: {bg}\n"
            f"통과 포인트 {len(self.fg_xy)}개 / 발 {len(self.feet)}개\n"
            f"현재 존: {'-' if self.zt.current is None else 'Z' + str(self.zt.current)}  "
            f"마지막 진입: {self.last_event}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--port")
    ap.add_argument("--snapshot", metavar="PNG", help="그림 한 장 저장하고 종료")
    args = ap.parse_args()

    cfg = load_config(args.config)
    if args.port:
        cfg["serial"]["port"] = args.port
    cal = None                             # u, v로 적은 존을 센서 좌표로 바꾸는 데만 쓴다 (화면은 센서 좌표)
    cal_path = os.path.join(HERE, cfg["calibration"]["file"])
    if cfg["calibration"]["enabled"] and os.path.exists(cal_path):
        cal = Calibration.load(cal_path)
    prepare_zones(cfg, cal)
    pipe = Pipeline(cfg)
    bg_path = os.path.join(HERE, cfg["background"]["file"])
    if os.path.exists(bg_path):
        pipe.bg.load(bg_path)
        pipe.use_bg = True
    else:
        print("배경 파일 없음: 배경 제거 없이 표시합니다 (python main.py --learn-bg).")

    s = cfg["serial"]
    driver = LidarDriver(s["port"], s["baud"], s["no_data_timeout_s"], s["reconnect_delay_s"])
    driver.start()
    viewer = Viewer(cfg, pipe, driver)
    try:
        if args.snapshot:
            t0 = time.time()
            while viewer.n_scans < 15 and time.time() - t0 < 15:
                viewer.poll()
                time.sleep(0.05)
            viewer.draw()
            viewer.fig.savefig(args.snapshot, dpi=90)
            print(f"저장: {args.snapshot} (스캔 {viewer.n_scans}회, 발 {len(viewer.feet)}개)")
            return
        anim = FuncAnimation(viewer.fig, viewer.draw, interval=100, cache_frame_data=False)
        plt.show()
        del anim
    finally:
        driver.stop()


if __name__ == "__main__":
    main()
