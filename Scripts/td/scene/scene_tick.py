# ============================================
#  장면 관리자 매 프레임 호출 (scene_tick, Execute DAT, /project1)
#  Frame Start: On
# ============================================

def onFrameStart(frame):
    op('/project1/scene_ctl').module.tick()
    return
