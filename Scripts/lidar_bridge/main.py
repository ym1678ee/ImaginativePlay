"""라이다 브릿지: RPLIDAR C1 -> 발 좌표 -> OSC(TouchDesigner).

사용법 (Scripts/lidar_bridge 폴더에서, RoboStudio는 끄고):
  python main.py                  # 실행 (OSC 송신)
  python main.py --dry            # OSC 없이 콘솔에만 출력
  python main.py --learn-bg       # 빈 공간을 보고 배경(소품/벽) 학습 후 저장
  python main.py --port COM4      # 설정의 포트 덮어쓰기
  pip install pyserial numpy python-osc

OSC 송신:
  /foot/pos  id x y        스캔마다 현재 추적 중인 발 하나당 1개.
                           calibration.json이 있으면 투사 좌표(calibrate.py로 만든 4점 보정),
                           없으면 센서 좌표 mm. 존 판정(/step/zone)은 항상 센서 좌표 기준.
  /step/zone zone_id       존 진입 이벤트 (zones.py 규칙: 150ms 이상 머묾)
  /trigger/pirate 1        zones.pirate_zone으로 지정된 존 진입 시 (null이면 안 보냄)
  /bridge/status 0|1      센서 연결 + 최근 스캔 수신 여부 (TD가 자동 재생 전환에 사용)
  /zone/in o0 o1 ...      존마다 지금 발이 올라가 있으면 1 (존 id 순서). 바뀔 때와 status 주기마다 보냄
                          (TD: 해적 발판에 서 있을 때만 웹캠 스윙을 셈, 2026-12-14)
"""
import argparse
import json
import logging
import math
import os
import time

from calibration import Calibration, aspect_warning
from driver import LidarDriver
from pipeline import Pipeline
from runlog import Heartbeat, RunStats, setup_logger
from zones import ZoneTracker, resolve_zones

HERE = os.path.dirname(os.path.abspath(__file__))

LOG_DEFAULTS = {"dir": "logs", "max_mb": 5, "backups": 5, "summary_s": 60, "heartbeat_s": 1.0}


def log_settings(cfg):
    """config.json의 logging 설정에 기본값을 채운다. dir은 이 폴더 기준 절대 경로로 바꾼다."""
    s = {**LOG_DEFAULTS, **cfg.get("logging", {})}
    if not os.path.isabs(s["dir"]):
        s["dir"] = os.path.join(HERE, s["dir"])
    return s


def make_say(logger):
    """콘솔에 출력하면서 로그 파일에도 남기는 함수. logger가 없으면 콘솔만."""
    def say(msg, level=logging.INFO):
        print(msg)
        if logger is not None:
            logger.log(level, msg)
    return say


def load_config(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def prepare_zones(cfg, cal, say=None):
    """u, v로 적은 존을 센서 좌표로 바꿔 cfg["zones"]["list"]를 갱신하고, 존마다 위치를 출력/점검한다.
    보정이 없으면 u, v 존은 쓸 수 없어 뺀다 (경고)."""
    say = say or (lambda msg, level=None: print(msg))
    zl, skipped = resolve_zones(cfg["zones"]["list"], cal)
    cfg["zones"]["list"] = zl
    if skipped:
        say(f"!! 보정이 없어 투사 좌표(u, v)로 적은 존 {skipped}을 쓸 수 없습니다. 이 존은 이벤트가 나지 않습니다 "
            "(python calibrate.py로 보정)", logging.WARNING)
    roi, max_d = cfg["roi"], cfg["pipeline"]["max_dist_mm"]
    for z in zl:
        msg, bad = f"   존 {z['id']}: 센서 ({z['x']:.0f}, {z['y']:.0f})mm", []
        if cal is not None:
            u, v = cal.apply(z["x"], z["y"])
            msg += f" -> 투사 ({u:.2f}, {v:.2f})"
            if not (0.0 <= u <= 1.0 and 0.0 <= v <= 1.0):
                bad.append("화면 밖: 물결이 안 보임")
        if not (roi["x_min"] <= z["x"] <= roi["x_max"] and roi["y_min"] <= z["y"] <= roi["y_max"]):
            bad.append("ROI 밖: 발이 안 잡힘")
        if math.hypot(z["x"], z["y"]) > max_d:
            bad.append(f"센서에서 {max_d}mm 넘음: 발이 안 잡힘")
        say(msg + ("  !! " + ", ".join(bad) if bad else ""), logging.WARNING if bad else logging.INFO)
    return zl


def make_zone_tracker(cfg):
    z = cfg["zones"]
    return ZoneTracker(z["list"], z["dwell_ms"], z["exit_scale"], z["retrigger_s"])


def zone_message(zid, zone_list, cal, offset_mm=None):
    """/step/zone 인자: [zone_id] 또는 보정이 있으면 [zone_id, u, v] (존 중심의 투사 좌표).
    앞의 zone_id는 그대로라 기존 수신부는 영향이 없고, TD는 u, v로 존 중심에서 이펙트를 시작할 수 있다.
    offset_mm = {"u": mm, "v": mm}: 이펙트 시작점을 바닥 그림 가로(u)/세로(v) 방향으로 옮긴다 (zones.effect_offset_mm).
    존 판정 위치는 그대로이고 물결 같은 이펙트 위치만 바뀐다 (2026-12-13: 발목 대신 발끝 쪽에서 물결)."""
    args = [int(zid)]
    if cal is not None:
        for z in zone_list:
            if z["id"] == zid:
                u, v = cal.apply(z["x"], z["y"])
                if offset_mm:
                    su, sv = cal.span_mm()
                    u += float(offset_mm.get("u", 0)) / su
                    v += float(offset_mm.get("v", 0)) / sv
                args += [float(u), float(v)]
                break
    return args


def learn_background(driver, pipe, cfg):
    secs = cfg["background"]["learn_seconds"]
    print(f"배경 학습: {secs}초 동안 스캔 영역을 비워 두세요 (소품은 제자리에).")
    scans = []
    t_end = None
    while t_end is None or time.time() < t_end:
        s = driver.get_scan(timeout=1.0)
        if s is None:
            continue
        if t_end is None:  # 첫 스캔이 들어온 시점부터 측정
            t_end = time.time() + secs
        scans.append((s.angles, s.dists))
    pipe.bg.learn(scans)
    path = os.path.join(HERE, cfg["background"]["file"])
    pipe.bg.save(path)
    print(f"저장: {path}  (스캔 {len(scans)}회, 배경이 잡힌 각도 {pipe.bg.coverage() * 100:.0f}%)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--port")
    ap.add_argument("--dry", action="store_true", help="OSC 송신 없이 콘솔 출력만")
    ap.add_argument("--learn-bg", action="store_true", help="배경 학습 후 종료")
    args = ap.parse_args()

    cfg = load_config(args.config)
    if args.port:
        cfg["serial"]["port"] = args.port
    pipe = Pipeline(cfg)

    ls = log_settings(cfg)
    logger = None if args.learn_bg else setup_logger(ls["dir"], "bridge", ls["max_mb"], ls["backups"])
    say = make_say(logger)
    if logger:
        say(f"===== 브릿지 시작 (pid {os.getpid()}, {'dry' if args.dry else 'OSC 송신'}) =====")
        say(f"설정: 포트 {cfg['serial']['port']}, ROI {cfg['roi']}, 존 {len(cfg['zones']['list'])}개, 로그 {ls['dir']}")

    bg_path = os.path.join(HERE, cfg["background"]["file"])
    if not args.learn_bg:
        if os.path.exists(bg_path):
            pipe.bg.load(bg_path)
            pipe.use_bg = True
            say(f"배경 로드: {bg_path} (배경이 잡힌 각도 {pipe.bg.coverage() * 100:.0f}%)")
        else:
            say("배경 파일 없음: 배경 제거 없이 실행합니다 (--learn-bg로 만들 수 있음).", logging.WARNING)

    cal = None
    ccfg = cfg["calibration"]
    cal_path = os.path.join(HERE, ccfg["file"])
    if not args.learn_bg and ccfg["enabled"]:
        if os.path.exists(cal_path):
            cal = Calibration.load(cal_path)
            say(f"보정 적용: {cal_path}  (/foot/pos = 투사 좌표)")
            warn = aspect_warning(*cal.span_mm(), ccfg.get("canvas_aspect"), ccfg.get("aspect_tolerance", 0.15))
            if warn:
                say("!! " + warn, logging.WARNING)
        else:
            say("!! 보정 파일 없음: /foot/pos는 센서 좌표(mm)로 나갑니다 (python calibrate.py로 보정)", logging.WARNING)
    if not args.learn_bg:
        prepare_zones(cfg, cal, say)

    client = None
    if not args.dry and not args.learn_bg:
        from pythonosc.udp_client import SimpleUDPClient
        client = SimpleUDPClient(cfg["osc"]["host"], cfg["osc"]["port"])
        say(f"OSC 송신: {cfg['osc']['host']}:{cfg['osc']['port']}")

    s = cfg["serial"]
    driver = LidarDriver(s["port"], s["baud"], s["no_data_timeout_s"], s["reconnect_delay_s"], log=say)
    driver.start()
    try:
        if args.learn_bg:
            learn_background(driver, pipe, cfg)
            return
        run(driver, pipe, client, cfg, cal, logger, ls)
    except KeyboardInterrupt:
        say("\n종료합니다 (사용자 중지).")
    except Exception:
        if logger:
            logger.exception("브릿지 비정상 종료")
        raise
    finally:
        if client:
            client.send_message("/bridge/status", 0)
        driver.stop()
        if logger:
            logger.info("===== 브릿지 종료 =====")


def run(driver, pipe, client, cfg, cal, logger=None, ls=None):
    ls = ls or log_settings(cfg)
    say = make_say(logger)
    zt = make_zone_tracker(cfg)
    interval = cfg["osc"]["status_interval_s"]
    stats = RunStats(ls["summary_s"])
    heartbeat = Heartbeat(os.path.join(ls["dir"], "heartbeat.json"), ls["heartbeat_s"])
    last_status = 0.0
    last_scan_t = 0.0
    last_report = time.time()
    prev_ok = None
    was_ok = False           # 시작 후 한 번이라도 정상이었는가
    n_scans = 0
    feet = []
    zone_ids = sorted(z["id"] for z in cfg["zones"]["list"])
    prev_in = None
    while True:
        scan = driver.get_scan(timeout=0.3)
        now = time.time()
        if scan is not None:
            last_scan_t = now
            n_scans += 1
            t_proc = time.perf_counter()
            feet = pipe.process(scan.angles, scan.dists)
            if client:
                for tid, x, y, _held in feet:
                    ox, oy = cal.apply(x, y) if cal else (x, y)
                    client.send_message("/foot/pos", [tid, float(ox), float(oy)])
            for zid in zt.update(feet, scan.t):
                msg = zone_message(zid, cfg["zones"]["list"], cal, cfg["zones"].get("effect_offset_mm"))
                say(f"*** 존 진입: zone {zid}" + (f" -> 투사 ({msg[1]:.2f}, {msg[2]:.2f})" if len(msg) == 3 else ""))
                stats.on_zone()
                if client:
                    client.send_message("/step/zone", msg)
                    if zid == cfg["zones"]["pirate_zone"]:
                        client.send_message("/trigger/pirate", 1)
            occ = zt.occupied(feet)
            zin = [1 if zid in occ else 0 for zid in zone_ids]
            if client and zin != prev_in:
                client.send_message("/zone/in", zin)
            prev_in = zin
            stats.on_scan(len(feet), (time.perf_counter() - t_proc) * 1000.0, (now - scan.t) * 1000.0)
        ok = driver.connected and (now - last_scan_t) < 1.0
        if ok != prev_ok:        # 상태가 바뀔 때만 기록 (끊김/복구 시각을 로그로 남김)
            if ok and not was_ok:
                say("센서 스캔 수신 시작")     # 시작 직후 약 2초는 데이터가 없는 게 정상이라 경고가 아님
            elif ok:
                say("상태 복구: 센서 스캔 수신 재개", logging.WARNING)
            elif was_ok:
                why = "연결 끊김" if not driver.connected else "1초 이상 스캔 없음"
                say(f"상태 끊김: {why} (마지막 오류: {driver.last_error or '없음'})", logging.WARNING)
            was_ok = was_ok or ok
            prev_ok = ok
        stats.on_tick(ok)
        heartbeat.beat(now, ok, (now - last_scan_t) if last_scan_t else None, stats.total_scans)
        line = stats.summary(now, driver)
        if line and logger:
            logger.info(line)
        if client and now - last_status >= interval:
            client.send_message("/bridge/status", 1 if ok else 0)
            if prev_in is not None:
                client.send_message("/zone/in", prev_in)     # TD를 다시 켜도 상태를 곧 받게
            last_status = now
        if now - last_report >= 1.0:
            pos = " ".join(f"#{t}({x:.0f},{y:.0f}){'*' if h else ''}" for t, x, y, h in feet)
            print(f"[{'OK' if ok else '--'}] {n_scans}회/s  발 {len(feet)}개  {pos}")
            n_scans = 0
            last_report = now


if __name__ == "__main__":
    main()
