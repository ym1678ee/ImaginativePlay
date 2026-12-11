# ============================================
#  발판 이벤트 (lidar/zone_handler)
#  CHOP Execute / CHOPs: zone_evt / Channels: n / Value Change: On
#  2026-12-12: 존 ARM_ZONE(3)을 밟으면 해적 등장 게이트를 연다 (pirate_gate_ctl)
# ============================================

def onValueChange(channel, sampleIndex, val, prev):
    zone = int(op('zone_evt')['zone'].eval())     # Channel 객체는 .eval()로 값을 읽는다
    print('발판 밟음: zone', zone, ' (n =', int(val), ')')
    gate = op('/project1/pirate_gate_ctl').module
    if zone == gate.ARM_ZONE:
        gate.arm('zone %d' % zone)
    return
