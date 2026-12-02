"""RPLIDAR C1 4단계 검증: 장치 정보, 상태, 스캔 수신, 회전 주기 측정.

사용법: python lidar_check.py [COM포트] [측정초]
예:     python lidar_check.py COM3 10

주의: RoboStudio를 끄고 실행하세요 (COM 포트는 한 프로그램만 사용 가능).
프로토콜은 공개된 RPLIDAR 시리얼 프로토콜을 기억에 근거해 작성했으므로,
오류가 나면 출력된 메시지를 그대로 알려 주세요.
"""
import sys
import time

import serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM3"
DURATION = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
BAUD = 460800

CMD_STOP = 0x25
CMD_SCAN = 0x20
CMD_INFO = 0x50
CMD_HEALTH = 0x52


def send(ser, cmd):
    ser.write(bytes([0xA5, cmd]))


def read_descriptor(ser):
    d = ser.read(7)
    if len(d) < 7 or d[0] != 0xA5 or d[1] != 0x5A:
        raise RuntimeError(f"응답 헤더가 올바르지 않음: {d.hex(' ')}")
    return d


def get_info(ser):
    ser.reset_input_buffer()
    send(ser, CMD_INFO)
    read_descriptor(ser)
    data = ser.read(20)
    if len(data) < 20:
        raise RuntimeError("장치 정보 응답이 짧음")
    model, fw_minor, fw_major, hw = data[0], data[1], data[2], data[3]
    serial_no = data[4:20].hex().upper()
    print(f"모델 코드: 0x{model:02X}  펌웨어: {fw_major}.{fw_minor:02d}  하드웨어: {hw}")
    print(f"시리얼: {serial_no}")


def get_health(ser):
    ser.reset_input_buffer()
    send(ser, CMD_HEALTH)
    read_descriptor(ser)
    data = ser.read(3)
    if len(data) < 3:
        raise RuntimeError("상태 응답이 짧음")
    status = {0: "정상", 1: "경고", 2: "오류"}.get(data[0], "알 수 없음")
    code = data[1] | (data[2] << 8)
    print(f"상태: {status} (에러 코드 {code})")


def scan(ser, duration):
    ser.reset_input_buffer()
    send(ser, CMD_SCAN)
    read_descriptor(ser)

    buf = bytearray()
    points = 0
    valid = 0
    revs = 0
    rev_times = []
    pts_in_rev = 0
    pts_per_rev = []
    min_d, max_d = 1e9, 0.0
    t0 = time.time()
    per_sec = [0] * (int(duration) + 2)

    while time.time() - t0 < duration:
        buf += ser.read(max(ser.in_waiting, 5))
        # 5바이트 패킷 동기화: 시작비트 S와 반전비트가 서로 달라야 하고, 둘째 바이트 bit0 = 1
        while len(buf) >= 5:
            b0, b1 = buf[0], buf[1]
            s_bit = b0 & 1
            s_inv = (b0 >> 1) & 1
            if s_bit == s_inv or (b1 & 1) != 1:
                del buf[0]
                continue
            b2, b3, b4 = buf[2], buf[3], buf[4]
            del buf[:5]

            angle = (((b2 << 8) | b1) >> 1) / 64.0
            dist = (b3 | (b4 << 8)) / 4.0  # mm
            points += 1
            per_sec[min(int(time.time() - t0), len(per_sec) - 1)] += 1
            if s_bit == 1:  # 새 회전 시작
                now = time.time()
                if rev_times:
                    pts_per_rev.append(pts_in_rev)
                rev_times.append(now)
                revs += 1
                pts_in_rev = 0
            pts_in_rev += 1
            if dist > 0:
                valid += 1
                min_d = min(min_d, dist)
                max_d = max(max_d, dist)

    send(ser, CMD_STOP)
    elapsed = time.time() - t0
    print("\n--- 스캔 결과 ---")
    print(f"측정 시간: {elapsed:.1f}초, 수신 포인트: {points}, 유효 포인트(거리>0): {valid}")
    if len(rev_times) >= 2:
        hz = (len(rev_times) - 1) / (rev_times[-1] - rev_times[0])
        print(f"회전 주기: {hz:.2f} Hz (기준 8~12Hz)")
    else:
        print("회전 주기: 측정 불가 (한 바퀴 이상 수신되지 않음)")
    if pts_per_rev:
        avg = sum(pts_per_rev) / len(pts_per_rev)
        print(f"회전당 포인트: 평균 {avg:.0f} (이론상 약 500, 유효 비율에 따라 감소)")
    if valid:
        print(f"거리 범위: {min_d:.0f} ~ {max_d:.0f} mm")
    print("초당 포인트:", f"{points / elapsed:.0f} (기준 약 5000)")
    print(f"회전 수 기준 주기: {revs / elapsed:.2f} Hz (시각 기준 값과 비교용)")
    print("초 단위 포인트 수:", " ".join(str(c) for c in per_sec[: int(duration)]))


def main():
    print(f"{PORT} @ {BAUD}bps 연결 시도")
    ser = serial.Serial(PORT, BAUD, timeout=1)
    try:
        send(ser, CMD_STOP)
        time.sleep(0.1)
        ser.reset_input_buffer()
        get_info(ser)
        get_health(ser)
        print(f"\n{DURATION:.0f}초 동안 스캔합니다. 센서 앞에서 걸어 보세요.")
        scan(ser, DURATION)
    finally:
        try:
            send(ser, CMD_STOP)
        finally: 
            
            
            
            
            
            ser.close()


if __name__ == "__main__":
    main()