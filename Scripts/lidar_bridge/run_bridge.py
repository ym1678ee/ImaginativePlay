"""브릿지 감시기: main.py를 자식 프로세스로 띄우고, 죽거나 멈추면 자동으로 다시 시작한다.

사용법 (Scripts/lidar_bridge 폴더에서. 현장에서는 start_bridge.bat을 더블클릭해도 된다)
  python run_bridge.py                 # main.py를 실행하고 감시
  python run_bridge.py --port COM4     # main.py에 그대로 전달되는 인자: --config, --port, --dry

다시 시작하는 경우
  1. 프로세스가 오류로 종료됨 (종료 코드 0이 아님)
  2. 하트비트(logs/heartbeat.json)가 stale_s초 이상 갱신되지 않음 = 프로그램이 멈춤
  3. 센서가 down_s초 이상 계속 끊긴 상태 (드라이버의 자동 재연결로 안 풀릴 때 포트를 새로 여는 용도)
정상 종료(종료 코드 0, Ctrl+C)는 다시 시작하지 않고 감시도 끝낸다.

연속으로 금방 죽으면 대기 시간을 2, 4, 8, ... 최대 30초까지 늘린다 (stable_s 이상 돌았으면 초기화).
다시 시작하는 동안 TD는 /bridge/status가 끊겨서(2초) 자동으로 ok=0이 된다 (TD_RECEIVER.md 2-3).

설정: config.json의 "logging", "supervisor" (없으면 기본값). 기록: logs/supervisor.log
"""
import argparse
import logging
import os
import subprocess
import sys
import time

from main import HERE, load_config, log_settings
from runlog import read_heartbeat, setup_logger

SUP_DEFAULTS = {
    "stale_s": 15,        # 하트비트가 이 시간 이상 안 갱신되면 멈춘 것으로 판단
    "down_s": 60,         # 센서가 이 시간 이상 계속 끊겨 있으면 재시작
    "grace_s": 30,        # 시작 직후 이 시간 동안은 판단하지 않음 (연결 대기)
    "backoff_min_s": 2,   # 재시작 대기 시간 (연속 실패 시 두 배씩, 최대 backoff_max_s)
    "backoff_max_s": 30,
    "stable_s": 120,      # 이 시간 이상 돌았으면 연속 실패 횟수를 초기화
    "poll_s": 1.0,        # 감시 주기
}


class Watch:
    """자식 프로세스 하나의 상태를 보고 재시작 사유를 돌려준다. 시간은 인자로 받아 단독 테스트가 가능하다."""

    def __init__(self, sup, pid, started):
        self.sup = sup
        self.pid = pid
        self.started = started
        self.down_since = None

    def check(self, now, hb):
        """재시작해야 하면 사유 문자열, 아니면 None. hb는 read_heartbeat()의 결과."""
        s = self.sup
        if now - self.started < s["grace_s"]:
            return None
        if hb is None or hb.get("pid") != self.pid:
            return f"시작 후 {s['grace_s']:.0f}초가 지나도록 하트비트가 없음"
        age = now - hb["t"]
        if age > s["stale_s"]:
            return f"하트비트가 {age:.0f}초째 갱신되지 않음 (프로그램이 멈춘 것으로 판단)"
        if hb.get("ok"):
            self.down_since = None
        elif self.down_since is None:
            self.down_since = now
        elif now - self.down_since >= s["down_s"]:
            return f"센서가 {s['down_s']:.0f}초 이상 끊긴 상태 (포트를 새로 열기 위해 재시작)"
        return None


def backoff_delay(sup, fails):
    """연속 짧은 실행 횟수(fails)에 따른 재시작 대기 시간(초)."""
    return min(sup["backoff_max_s"], sup["backoff_min_s"] * 2 ** max(fails - 1, 0))


def terminate(proc, wait=5.0):
    """자식을 끝낸다. Windows의 terminate()는 즉시 종료라 /bridge/status 0을 못 보내지만 TD가 2초 뒤 스스로 감지한다."""
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(wait)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def main():
    ap = argparse.ArgumentParser(description="브릿지 감시기 (나머지 인자는 main.py로 전달)")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    args, passthrough = ap.parse_known_args()

    cfg = load_config(args.config)
    sup = {**SUP_DEFAULTS, **cfg.get("supervisor", {})}
    ls = log_settings(cfg)
    logger = setup_logger(ls["dir"], "supervisor", ls["max_mb"], ls["backups"])

    def say(msg, level=logging.INFO):
        print(f"[감시기] {msg}", flush=True)
        logger.log(level, msg)

    cmd = [sys.executable, "-u", os.path.join(HERE, "main.py"), "--config", args.config] + passthrough
    hb_path = os.path.join(ls["dir"], "heartbeat.json")
    say(f"감시 시작: {' '.join(cmd)}")
    say(f"기준: 하트비트 {sup['stale_s']}초 정지, 센서 {sup['down_s']}초 끊김, 시작 유예 {sup['grace_s']}초")

    fails, restarts, proc = 0, 0, None
    try:
        while True:
            try:
                os.remove(hb_path)           # 이전 실행의 하트비트가 남아 있으면 헷갈리므로 지움
            except OSError:
                pass
            proc = subprocess.Popen(cmd, cwd=HERE)
            started = time.time()
            watch = Watch(sup, proc.pid, started)
            say(f"브릿지 시작 (pid {proc.pid}, 재시작 {restarts}회째)")
            reason, code = None, None
            while reason is None:
                time.sleep(sup["poll_s"])
                code = proc.poll()
                if code is not None:
                    reason = f"프로세스가 종료됨 (종료 코드 {code})"
                else:
                    reason = watch.check(time.time(), read_heartbeat(hb_path))
            if code == 0:
                say("브릿지가 정상 종료(종료 코드 0)해서 감시도 끝냅니다.")
                return
            say(f"재시작 사유: {reason}", logging.WARNING)
            terminate(proc)
            uptime = time.time() - started
            fails = 0 if uptime >= sup["stable_s"] else fails + 1
            delay = backoff_delay(sup, fails)
            say(f"{delay:.0f}초 뒤 다시 시작 (이번 가동 {uptime:.0f}초, 연속 짧은 실행 {fails}회)")
            time.sleep(delay)
            restarts += 1
    except KeyboardInterrupt:
        say("감시기 중지 (Ctrl+C). 브릿지를 종료합니다.")
        if proc is not None:
            terminate(proc)      # 같은 콘솔이면 자식도 Ctrl+C를 받아 스스로 종료하는 중일 수 있음


if __name__ == "__main__":
    main()
