# ============================================
#  스태프 수동 키 (scene_keys_exec, CHOP Execute, /project1)
#  CHOPs: pirate_keys (Keyboard In CHOP, Keys = "s p o") / Channels: * / Off to On: On
#    S = 바다로 (라이다가 안 될 때 첫 발판 대신)
#    P = 해적 등장 (거실이면 바다로 바꾸면서 등장)
#    O = 거실로 초기화 (바로 다음 체험을 받음)
#  TD 창이 선택(포커스)되어 있어야 키가 들어온다.
# ============================================

KEYS = ('s', 'p', 'o')     # pirate_keys의 Keys 순서와 같아야 한다


def onOffToOn(channel, sampleIndex, val, prev):
    if 0 <= channel.index < len(KEYS):
        op('/project1/scene_ctl').module.on_key(KEYS[channel.index])
    return
