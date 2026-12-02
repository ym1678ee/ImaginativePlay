"""RPLIDAR C1 5단계: 실시간 스캔 뷰어 (발 후보 표시).

사용법: python lidar_view.py [COM포트]
필요: pip install pyserial numpy matplotlib
RoboStudio와 lidar_check.py는 꺼 두세요. 창을 닫으면 종료됩니다.

화면 설명
- 회색 점: 스캔 포인트 (센서가 원점, 위쪽이 각도 0도 방향)
- 점선 원: 센서에서 1m, 2m, 3m, 4m
- 빨간 X: 발 크기(폭 40~350mm)로 보이는 덩어리, 라벨은 "포인트 수 / 거리(m)"
시작 후 약 2초 동안은 데이터가 오지 않습니다 (check 결과 확인됨).
"""
import math
import sys
import threading
import time

import matplotlib.pyplot as plt
import numpy as np
import serial
from matplotlib.animation import FuncAnimation

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM3"
BAUD = 460800
MIN_D, MAX_D = 100.0, 5000.0  # mm, 이 범위 밖의 점은 버림
GAP = 100.0  # mm, 이보다 멀리 떨어진 점은 다른 덩어리
FOOT_W = (40.0, 350.0)  # mm, 덩어리 폭이 이 범위면 발 후보
MIN_PTS = 3


def reader(ser, state):
    buf = bytearray()
    cur = []
    while state["run"]:
        buf += ser.read(max(ser.in_waiting, 5))
        while len(buf) >= 5:
            b0, b1 = buf[0], buf[1]
            s_bit = b0 & 1
            if s_bit == ((b0 >> 1) & 1) or (b1 & 1) != 1:
                del buf[0]
                continue
            b2, b3, b4 = buf[2], buf[3], buf[4]
            del buf[:5]
            angle = (((b2 << 8) | b1) >> 1) / 64.0
            dist = (b3 | (b4 << 8)) / 4.0
            if s_bit == 1 and cur:
                state["scan"] = cur
                cur = []
            if MIN_D <= dist <= MAX_D:
                cur.append((angle, dist))


def to_xy(pts):
    a = np.radians(np.array([p[0] for p in pts]))
    d = np.array([p[1] for p in pts])
    return np.column_stack((d * np.sin(a), d * np.cos(a)))


def find_blobs(xy):
    blobs = []
    start = 0
    for i in range(1, len(xy) + 1):
        if i == len(xy) or math.dist(xy[i], xy[i - 1]) > GAP:
            seg = xy[start:i]
            if len(seg) >= MIN_PTS:
                width = math.dist(seg[0], seg[-1])
                if FOOT_W[0] <= width <= FOOT_W[1]:
                    blobs.append(seg)
            start = i
    return blobs


def main():
    ser = serial.Serial(PORT, BAUD, timeout=0.2)
    ser.write(bytes([0xA5, 0x25]))
    time.sleep(0.1)
    ser.reset_input_buffer()
    ser.write(bytes([0xA5, 0x20]))
    desc = ser.read(7)
    if len(desc) < 7 or desc[0] != 0xA5 or desc[1] != 0x5A:
        raise RuntimeError(f"스캔 시작 응답 이상: {desc.hex(' ')}")

    state = {"run": True, "scan": []}
    threading.Thread(target=reader, args=(ser, state), daemon=True).start()

    fig, ax = plt.subplots(figsize=(7, 7))
    ax.set_aspect("equal")
    ax.set_xlim(-4500, 4500)
    ax.set_ylim(-4500, 4500)
    ax.set_xlabel("mm")
    for r in (1000, 2000, 3000, 4000):
        ax.add_patch(plt.Circle((0, 0), r, fill=False, ls="--", lw=0.6, color="gray"))
        ax.text(0, r, f"{r // 1000}m", color="gray", fontsize=8, ha="center")
    ax.plot(0, 0, "k^")
    points = ax.scatter([], [], s=4, c="gray")
    marks = ax.scatter([], [], s=80, c="red", marker="x")
    info = ax.text(-4400, 4200, "", fontsize=10, va="top")
    labels = []

    def update(_):
        scan = state["scan"]
        if len(scan) < 10:
            info.set_text("데이터 대기 중 (시작 후 약 2초)")
            return
        xy = to_xy(scan)
        points.set_offsets(xy)
        blobs = find_blobs(xy)
        for t in labels:
            t.remove()
        labels.clear()
        centers = []
        for b in blobs:
            c = b.mean(axis=0)
            centers.append(c)
            dist_m = math.hypot(c[0], c[1]) / 1000.0
            labels.append(ax.text(c[0] + 60, c[1] + 60, f"{len(b)}pt / {dist_m:.1f}m",
                                  color="red", fontsize=9))
        marks.set_offsets(np.array(centers) if centers else np.empty((0, 2)))
        info.set_text(f"포인트 {len(xy)}개 / 발 후보 {len(blobs)}개")

    anim = FuncAnimation(fig, update, interval=100, cache_frame_data=False)
    try:
        plt.show()
    finally:
        state["run"] = False
        time.sleep(0.3)
        ser.write(bytes([0xA5, 0x25]))
        ser.close()
        del anim


if __name__ == "__main__":
    main()