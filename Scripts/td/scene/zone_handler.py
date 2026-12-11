# ============================================
#  발판 이벤트 (lidar/zone_handler)
#  CHOP Execute / CHOPs: zone_evt / Channels: n / Value Change: On
#  2026-12-12: 장면 관리자(scene_ctl)에 존 진입을 전달 (존 0~3 -> 바다, 존 3 -> 해적)
# ============================================

def onValueChange(channel, sampleIndex, val, prev):
    zone = int(op('zone_evt')['zone'].eval())     # Channel 객체는 .eval()로 값을 읽는다
    print('발판 밟음: zone', zone, ' (n =', int(val), ')')
    op('/project1/scene_ctl').module.on_zone(zone)
    return
