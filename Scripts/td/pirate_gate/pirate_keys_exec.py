# ============================================
#  스태프 수동 키 (pirate_keys_exec, CHOP Execute, /project1)
#  CHOPs: pirate_keys (Keyboard In CHOP, Keys = "p o") / Channels: * / Off to On: On
#    P = 해적 등장 (라이다가 안 될 때 존 3 대신)
#    O = 초기화 (해적 숨김, 횟수 0)
#  TD 창이 선택(포커스)되어 있어야 키가 들어온다.
# ============================================

def onOffToOn(channel, sampleIndex, val, prev):
    gate = op('/project1/pirate_gate_ctl').module
    if channel.index == 0:
        gate.arm('수동 키 P')
    elif channel.index == 1:
        gate.full_reset('수동 키 O')
    return
