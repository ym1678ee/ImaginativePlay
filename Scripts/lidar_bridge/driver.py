"""RPLIDAR C1 시리얼 드라이버: 스캔 수신 스레드 + 자동 재연결.

회전 1바퀴가 끝날 때마다 Scan(angles, dists, t)을 큐에 넣는다.
- angles: 도(0~360), dists: mm (거리 0 = 무효 포인트, 필터는 pipeline에서)
- 포트가 끊기거나 일정 시간 데이터가 없으면 연결을 닫고 다시 연다.
- 스캔 시작 후 약 2초는 데이터가 오지 않으므로 no_data_timeout은 그보다 길게 둔다.
"""
import queue
import threading
import time
from collections import namedtuple

import numpy as np
import serial

CMD_STOP = 0x25
CMD_SCAN = 0x20

Scan = namedtuple("Scan", "angles dists t")


class LidarDriver:
    def __init__(self, port, baud=460800, no_data_timeout=5.0, reconnect_delay=1.0, log=print):
        self.port = port
        self.baud = baud
        self.no_data_timeout = no_data_timeout
        self.reconnect_delay = reconnect_delay
        self.log = log
        self.scans = queue.Queue(maxsize=2)  # 가득 차면 오래된 스캔을 버림
        self.connected = False
        self.connect_count = 0   # 연결 성공 횟수 (2 이상이면 재연결이 있었다는 뜻)
        self.dropped = 0         # 소비가 늦어 버려진 스캔 수
        self.last_error = ""     # 마지막 연결 문제 (로그용)
        self._run = False
        self._thread = None

    def start(self):
        self._run = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._run = False
        if self._thread:
            self._thread.join(timeout=3)

    def get_scan(self, timeout=0.5):
        try:
            return self.scans.get(timeout=timeout)
        except queue.Empty:
            return None

    # ---- 내부 ----
    def _loop(self):
        while self._run:
            ser = None
            try:
                ser = self._open()
                self.connected = True
                self.connect_count += 1
                self.log(f"[driver] 연결됨: {self.port} (연결 {self.connect_count}회째)")
                self._read(ser)
            except (serial.SerialException, OSError, RuntimeError) as e:
                self.last_error = str(e)
                self.log(f"[driver] 연결 문제: {e}")
            finally:
                self.connected = False
                if ser is not None:
                    try:
                        ser.write(bytes([0xA5, CMD_STOP]))
                    except Exception:
                        pass
                    try:
                        ser.close()
                    except Exception:
                        pass
            if self._run:
                time.sleep(self.reconnect_delay)

    def _open(self):
        ser = serial.Serial(self.port, self.baud, timeout=0.2)
        ser.write(bytes([0xA5, CMD_STOP]))
        time.sleep(0.1)
        ser.reset_input_buffer()
        ser.write(bytes([0xA5, CMD_SCAN]))
        ser.timeout = 1.0
        desc = ser.read(7)
        ser.timeout = 0.2
        if len(desc) < 7 or desc[0] != 0xA5 or desc[1] != 0x5A:
            ser.close()
            raise RuntimeError(f"스캔 시작 응답 이상: {desc.hex(' ')}")
        return ser

    def _read(self, ser):
        buf = bytearray()
        ang, dst = [], []
        last_data = time.time()
        while self._run:
            chunk = ser.read(max(ser.in_waiting, 5))
            if chunk:
                buf += chunk
                last_data = time.time()
            elif time.time() - last_data > self.no_data_timeout:
                raise RuntimeError(f"{self.no_data_timeout:.0f}초 동안 데이터 없음")
            while len(buf) >= 5:
                b0, b1 = buf[0], buf[1]
                s_bit = b0 & 1
                if s_bit == ((b0 >> 1) & 1) or (b1 & 1) != 1:
                    del buf[0]
                    continue
                b2, b3, b4 = buf[2], buf[3], buf[4]
                del buf[:5]
                if s_bit == 1 and ang:  # 새 회전 시작 -> 이전 회전 완성
                    self._emit(ang, dst)
                    ang, dst = [], []
                ang.append((((b2 << 8) | b1) >> 1) / 64.0)
                dst.append((b3 | (b4 << 8)) / 4.0)

    def _emit(self, ang, dst):
        scan = Scan(np.array(ang), np.array(dst), time.time())
        if self.scans.full():
            self.dropped += 1
            try:
                self.scans.get_nowait()
            except queue.Empty:
                pass
        self.scans.put(scan)
