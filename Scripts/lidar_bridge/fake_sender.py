"""테스트용 OSC 송신기: 라이다 없이 TD 수신부를 검증한다.

main.py(브릿지)와 같은 주소/형식으로 보낸다. 브릿지와 동시에 켜지 말 것 (같은 포트로 섞여 들어감).

  python fake_sender.py                 # 대화형 (127.0.0.1:7000)
  python fake_sender.py --port 7001
  python fake_sender.py --demo          # 자동 시연: 발 하나가 지그재그로 걸으며 존을 밟음

보내는 메시지 (main.py와 동일)
  /foot/pos id u v      발 위치. 보정 적용 후 좌표: 0~1, 원점 왼쪽 아래, +v 위쪽 (10Hz)
  /step/zone n [u v]    n번 발판 밟음 (이벤트 1회). u v는 존 중심의 투사 좌표 (보정이 있을 때만 브릿지가 붙임)
  /trigger/pirate 1     해적 트리거 (이벤트 1회, 브릿지는 zones.pirate_zone 설정 시에만 보냄)
  /bridge/status 0|1    브릿지 상태 (0.5초마다). 1 정상, 0 센서 끊김
  /zone/in o0 o1 o2 o3  존마다 발이 올라가 있으면 1 (브릿지는 바뀔 때 + 0.5초마다). 여기서는 i 명령으로만 보냄

대화형 명령
  f ID U V     발 ID를 (U,V)에 놓음 (예: f 0 0.5 0.3)        d ID   발 ID 제거
  z N [U V]    /step/zone N 1회 (U V 생략 시 존 N의 기본 중심 좌표)   p      /trigger/pirate 1 1회
  s 0|1        /bridge/status 값 바꿈 (0으로 두면 끊김 상태 시뮬레이션)
  i N|-|off    /zone/in: 존 N에만 발이 있음 (예: i 3), i - 는 아무 존에도 없음, i off 는 보내기 중지. 0.5초마다 계속 전송
  walk         발 0이 지그재그로 걸으며 존 이벤트 발생 (stop으로 중단)
  stop         걷기 중단                                    clear  발 전부 제거
  q            종료
"""
import argparse
import threading
import time

from pythonosc.udp_client import SimpleUDPClient

# 시연용 경로: (u, v, 도착 시 보낼 존 id 또는 None). config.json zones.list의 존 중심을 보정(calibration.json)으로 바꾼 u, v
# 2026-12-13 현장 발판 실측 (센서 좌표 존 -> u, v), 센서 재설치 후 다시 잼
WALK_PATH = [
    (0.76, -0.03, None),
    (0.86, -0.13, 0),
    (0.40, 0.12, 1),
    (0.80, 0.40, 2),
    (0.32, 0.72, 3),
]
ZONE_UV = {zone: (u, v) for u, v, zone in WALK_PATH if zone is not None}  # 존 중심 (/step/zone의 u, v)
WALK_SPEED = 0.25  # 초당 이동 거리 (0~1 단위)
DWELL_S = 0.4      # 존 위에서 멈춰 있는 시간


class Sender:
    def __init__(self, host, port, foot_hz=10.0, status_s=0.5):
        self.client = SimpleUDPClient(host, port)
        self.feet = {}          # id -> (u, v)
        self.status = 1
        self.zone_in = None     # None이면 /zone/in을 보내지 않음 (i 명령으로 켬)
        self.foot_dt = 1.0 / foot_hz
        self.status_s = status_s
        self.lock = threading.Lock()
        self.stop_all = threading.Event()
        self.walking = threading.Event()

    def send(self, addr, *args):
        self.client.send_message(addr, list(args) if len(args) != 1 else args[0])

    def loop(self):
        last_status = 0.0
        while not self.stop_all.is_set():
            now = time.time()
            with self.lock:
                feet = dict(self.feet)
                status = self.status
                zone_in = self.zone_in
            for tid, (u, v) in sorted(feet.items()):
                self.send("/foot/pos", tid, float(u), float(v))
            if now - last_status >= self.status_s:
                self.send("/bridge/status", status)
                if zone_in is not None:
                    self.send("/zone/in", *zone_in)
                last_status = now
            time.sleep(self.foot_dt)

    def send_zone(self, zone, u=None, v=None):
        """/step/zone zone [u v]. 위치를 안 주면 ZONE_UV의 존 중심을 쓰고, 그것도 없으면 zone만 보낸다
        (보정 파일이 없는 브릿지와 같은 형식)."""
        if u is None and zone in ZONE_UV:
            u, v = ZONE_UV[zone]
        if u is None:
            self.send("/step/zone", int(zone))
            print(f"  /step/zone {zone}")
        else:
            self.send("/step/zone", int(zone), float(u), float(v))
            print(f"  /step/zone {zone} {u:.2f} {v:.2f}")

    def set_foot(self, tid, u, v):
        with self.lock:
            self.feet[tid] = (u, v)

    def del_foot(self, tid):
        with self.lock:
            self.feet.pop(tid, None)

    def walk(self):
        """발 0을 WALK_PATH를 따라 이동시키고 존에 도착하면 /step/zone을 보낸다."""
        self.walking.set()
        u, v, _ = WALK_PATH[0]
        self.set_foot(0, u, v)
        for tu, tv, zone in WALK_PATH[1:]:
            while self.walking.is_set() and not self.stop_all.is_set():
                with self.lock:
                    cu, cv = self.feet.get(0, (u, v))
                d = ((tu - cu) ** 2 + (tv - cv) ** 2) ** 0.5
                step = WALK_SPEED * self.foot_dt
                if d <= step:
                    self.set_foot(0, tu, tv)
                    break
                self.set_foot(0, cu + (tu - cu) / d * step, cv + (tv - cv) / d * step)
                time.sleep(self.foot_dt)
            if not self.walking.is_set() or self.stop_all.is_set():
                break
            if zone is not None:
                self.send_zone(zone)
            time.sleep(DWELL_S)
        self.del_foot(0)
        self.walking.clear()
        print("  걷기 끝")

    def start_walk(self):
        if self.walking.is_set():
            print("  이미 걷는 중 (stop으로 중단)")
            return
        threading.Thread(target=self.walk, daemon=True).start()


def repl(s):
    print(__doc__.split("대화형 명령")[1].strip("\n"))
    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if not line:
            continue
        cmd, *a = line.split()
        try:
            if cmd == "q":
                return
            elif cmd == "f" and len(a) == 3:
                s.set_foot(int(a[0]), float(a[1]), float(a[2]))
            elif cmd == "d" and len(a) == 1:
                s.del_foot(int(a[0]))
            elif cmd == "z" and len(a) in (1, 3):
                s.send_zone(int(a[0]), *(float(x) for x in a[1:]))
            elif cmd == "p":
                s.send("/trigger/pirate", 1)
                print("  /trigger/pirate 1")
            elif cmd == "s" and a and a[0] in ("0", "1"):
                with s.lock:
                    s.status = int(a[0])
                print(f"  /bridge/status {a[0]} (0.5초마다 계속 전송)")
            elif cmd == "i" and len(a) == 1:
                with s.lock:
                    if a[0] == "off":
                        s.zone_in = None
                    elif a[0] == "-":
                        s.zone_in = [0, 0, 0, 0]
                    else:
                        s.zone_in = [1 if k == int(a[0]) else 0 for k in range(4)]
                print("  /zone/in 보내기 중지" if s.zone_in is None else f"  /zone/in {s.zone_in} (0.5초마다 계속 전송)")
            elif cmd == "walk":
                s.start_walk()
            elif cmd == "stop":
                s.walking.clear()
            elif cmd == "clear":
                s.walking.clear()
                with s.lock:
                    s.feet.clear()
            else:
                print("  모르는 명령입니다. (f/d/z/p/s/i/walk/stop/clear/q)")
        except ValueError:
            print("  숫자 형식이 맞지 않습니다.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=7000)
    ap.add_argument("--demo", action="store_true", help="자동 시연을 반복 실행")
    args = ap.parse_args()

    s = Sender(args.host, args.port)
    threading.Thread(target=s.loop, daemon=True).start()
    print(f"OSC 송신 시작: {args.host}:{args.port}  (/bridge/status 0.5초마다 전송 중)")
    try:
        if args.demo:
            print("자동 시연 반복 중. Ctrl+C로 종료.")
            while True:
                s.walk()
                time.sleep(2.0)
        else:
            repl(s)
    except KeyboardInterrupt:
        pass
    finally:
        s.stop_all.set()
        s.walking.clear()


if __name__ == "__main__":
    main()
