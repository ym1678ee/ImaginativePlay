"""존 판정: 발이 발판 존 안에 일정 시간 머물면 진입 이벤트를 낸다.

- 진입: 발이 존 반경 안에 dwell_ms 이상 연속으로 머물 때 (2~3프레임 끊김은 Tracker의 홀드가 메운다)
- 이탈: 발이 반경 * exit_scale 밖으로 나가야 이탈로 본다 (경계에서 떨리는 오판정 방지)
- 존이 겹치면 가장 가까운 중심의 존으로 판정
- 같은 존에 두 발이 있어도 이벤트는 한 번, 같은 존의 재발화는 retrigger_s 이후부터
- "현재 존" = 가장 최근에 진입 이벤트가 난 존

존 좌표 (config.json zones.list)
- {"id", "x", "y", "r"}: 센서 좌표(mm)로 직접 지정
- {"id", "u", "v", "r"}: 투사 화면 좌표(0~1, 왼쪽 아래가 0,0)로 지정. 보정(calibration.json)의 역변환으로 x, y를 구한다.
  바닥 그림 위 발판 자리를 그대로 적으면 되고, 보정을 다시 해도 존이 화면의 같은 자리를 따라간다. r은 둘 다 mm.
"""
import math


def resolve_zones(zone_list, cal):
    """u, v로 지정된 존에 센서 좌표 x, y를 채운 새 목록을 돌려준다.
    반환: (쓸 수 있는 존 목록, 보정이 없어 뺀 존 id 목록). x, y가 있는 존은 그대로 둔다."""
    out, skipped = [], []
    for z in zone_list:
        z = dict(z)
        if "u" in z and "v" in z:
            if cal is None:
                skipped.append(z["id"])
                continue
            z["x"], z["y"] = (round(float(c), 1) for c in cal.inverse(z["u"], z["v"]))
        out.append(z)
    return out, skipped


class ZoneTracker:
    def __init__(self, zones, dwell_ms=150, exit_scale=1.2, retrigger_s=1.0):
        self.zones = {z["id"]: z for z in zones}
        self.dwell_s = dwell_ms / 1000.0
        self.exit_scale = exit_scale
        self.retrigger_s = retrigger_s
        self.feet = {}  # foot id -> {"zone", "since", "fired"}
        self.last_fire = {}  # zone id -> 마지막 발화 시각
        self.current = None  # 가장 최근에 진입한 존

    def _dist(self, zid, x, y):
        z = self.zones[zid]
        return math.hypot(x - z["x"], y - z["y"])

    def _nearest_inside(self, x, y):
        best, best_d = None, None
        for zid, z in self.zones.items():
            d = self._dist(zid, x, y)
            if d <= z["r"] and (best is None or d < best_d):
                best, best_d = zid, d
        return best

    def update(self, feet, t):
        """feet: [(id, x, y, held)], t: 초. 이번 스캔에서 새로 발생한 진입 이벤트(zone id 목록)를 반환."""
        self.feet = {k: v for k, v in self.feet.items() if k in {f[0] for f in feet}}
        events = []
        for tid, x, y, _held in feet:
            st = self.feet.get(tid)
            if st is not None and self._dist(st["zone"], x, y) <= self.zones[st["zone"]]["r"] * self.exit_scale:
                pass  # 이탈 반경 안이면 그 존에 계속 머무는 것으로 본다
            else:
                zid = self._nearest_inside(x, y)
                st = None if zid is None else {"zone": zid, "since": t, "fired": False}
                if st is None:
                    self.feet.pop(tid, None)
                    continue
                self.feet[tid] = st
            if not st["fired"] and t - st["since"] >= self.dwell_s:
                st["fired"] = True
                zid = st["zone"]
                already = any(o is not st and o["zone"] == zid and o["fired"] for o in self.feet.values())
                cooled = t - self.last_fire.get(zid, -1e9) >= self.retrigger_s
                if not already and cooled:
                    self.last_fire[zid] = t
                    self.current = zid
                    events.append(zid)
        return events

    def occupied(self, feet):
        """지금 발이 올라가 있는 존 id 집합 (머문 시간과 무관, 이탈 반경 = r * exit_scale 기준).
        /zone/in 용: 해적 발판에 사람이 서 있는 동안만 웹캠 스윙을 센다 (2026-12-14)."""
        out = set()
        for _tid, x, y, _held in feet:
            for zid, z in self.zones.items():
                if self._dist(zid, x, y) <= z["r"] * self.exit_scale:
                    out.add(zid)
        return out

    def states(self):
        """zone id -> 'active'(발화됨, 발이 머무는 중) / 'pending'(머문 시간이 아직 부족)."""
        out = {}
        for st in self.feet.values():
            if st["fired"]:
                out[st["zone"]] = "active"
            else:
                out.setdefault(st["zone"], "pending")
        return out
