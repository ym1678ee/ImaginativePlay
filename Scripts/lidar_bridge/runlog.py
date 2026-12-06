"""장시간 가동용 로그, 1분 요약, 하트비트.

- setup_logger(): logs/bridge.log (회전 파일). 콘솔 출력은 기존 print를 그대로 쓰고 로그는 파일에만 쓴다.
- RunStats: 1분마다 한 줄 요약 (스캔 수, 처리 시간, 큐 지연, 존 이벤트, 재연결, 메모리).
  6시간 가동에서 메모리가 서서히 늘거나 스캔이 줄어드는 문제를 로그만 보고 찾기 위한 것.
- Heartbeat: 1초마다 heartbeat.json을 갱신한다. 감시기(run_bridge.py)가 이 파일로 먹통 여부를 판단한다.
"""
import json
import logging
import os
import sys
import time
from logging.handlers import RotatingFileHandler


def setup_logger(log_dir, name="bridge", max_mb=5, backups=5):
    """로그 파일에만 쓰는 로거를 만든다. 같은 이름으로 여러 번 불러도 핸들러는 한 번만 붙는다."""
    os.makedirs(log_dir, exist_ok=True)
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        h = RotatingFileHandler(os.path.join(log_dir, f"{name}.log"), maxBytes=int(max_mb * 1024 * 1024),
                                backupCount=backups, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S"))
        logger.addHandler(h)
        logger.propagate = False
    return logger


def rss_mb():
    """현재 프로세스 메모리(MB). psutil이 없으면 Windows API로 구한다. 못 구하면 None."""
    try:
        import psutil
        return psutil.Process().memory_info().rss / 1048576
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

            k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
                return pmc.WorkingSetSize / 1048576
        except Exception:
            pass
    return None


class RunStats:
    """구간(기본 60초) 통계. 스캔마다 on_scan(), 존 이벤트마다 on_zone()을 부르고 summary()로 한 줄을 꺼낸다."""

    def __init__(self, interval_s=60.0, now=None):
        self.interval = interval_s
        self.t0 = now if now is not None else time.time()   # 프로세스 시작 시각
        self.total_scans = 0
        self.total_zones = 0
        self._reset(self.t0)

    def _reset(self, now):
        self.win_start = now
        self.scans = 0
        self.feet_sum = 0
        self.feet_max = 0
        self.proc_sum = 0.0
        self.proc_max = 0.0
        self.delay_max = 0.0
        self.zones = 0
        self.ok_ticks = 0
        self.ticks = 0

    def on_scan(self, n_feet, proc_ms, queue_delay_ms):
        self.scans += 1
        self.total_scans += 1
        self.feet_sum += n_feet
        self.feet_max = max(self.feet_max, n_feet)
        self.proc_sum += proc_ms
        self.proc_max = max(self.proc_max, proc_ms)
        self.delay_max = max(self.delay_max, queue_delay_ms)

    def on_zone(self):
        self.zones += 1
        self.total_zones += 1

    def on_tick(self, ok):
        """메인 루프를 돌 때마다 호출. ok인 비율을 구한다."""
        self.ticks += 1
        self.ok_ticks += 1 if ok else 0

    def summary(self, now, driver, force=False):
        """구간이 끝났으면 요약 문자열을 돌려주고 통계를 초기화한다. 아직이면 None."""
        if not force and now - self.win_start < self.interval:
            return None
        span = max(now - self.win_start, 1e-9)
        per_min = self.scans * 60.0 / span
        avg_feet = self.feet_sum / self.scans if self.scans else 0.0
        avg_proc = self.proc_sum / self.scans if self.scans else 0.0
        ok_pct = 100.0 * self.ok_ticks / self.ticks if self.ticks else 0.0
        mem = rss_mb()
        up = now - self.t0
        line = (f"요약 가동 {int(up // 3600)}시간 {int(up % 3600 // 60):02d}분 | "
                f"스캔 {per_min:.0f}/분 (정상 약 600) | 정상 {ok_pct:.0f}% | "
                f"발 평균 {avg_feet:.1f} 최대 {self.feet_max} | 처리 평균 {avg_proc:.1f}ms 최대 {self.proc_max:.1f}ms | "
                f"큐 지연 최대 {self.delay_max:.0f}ms | 존 이벤트 {self.zones} | "
                f"누적 스캔 {self.total_scans} 존 {self.total_zones} | "
                f"재연결 {max(driver.connect_count - 1, 0)} 버린 스캔 {driver.dropped} | "
                + (f"메모리 {mem:.0f}MB" if mem is not None else "메모리 ?"))
        self._reset(now)
        return line


class Heartbeat:
    """interval초마다 heartbeat.json을 원자적으로 갱신한다 (읽는 쪽이 반쯤 쓴 파일을 보지 않게)."""

    def __init__(self, path, interval_s=1.0):
        self.path = path
        self.interval = interval_s
        self._last = 0.0

    def beat(self, now, ok, last_scan_age, total_scans, force=False):
        if not force and now - self._last < self.interval:
            return
        self._last = now
        data = {"t": now, "pid": os.getpid(), "ok": bool(ok),
                "last_scan_age": None if last_scan_age is None else round(last_scan_age, 2),
                "scans": total_scans}
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, self.path)
        except OSError:      # 읽는 쪽이 잡고 있어서 실패해도 다음 주기에 다시 쓰면 된다
            pass


def read_heartbeat(path):
    """heartbeat.json을 읽어 dict로. 없거나 깨졌으면 None."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None
