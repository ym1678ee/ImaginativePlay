# ============================================
#  out_start (Execute DAT, Start 켜짐): TD를 켜면 프로젝터 창을 자동으로 연다
#  실제 동작은 out_ctl.on_start() (AUTO_OPEN = False로 끌 수 있음)
# ============================================

def onStart():
    op('/project1/out_ctl').module.on_start()
    return
