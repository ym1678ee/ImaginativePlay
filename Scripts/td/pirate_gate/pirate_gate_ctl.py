# ============================================
#  해적 등장 게이트 (pirate_gate_ctl, Text DAT, /project1)
#  존 ARM_ZONE을 밟아야 해적이 등장(대기)하고, 그 뒤에만 웹캠 스윙을 센다.
#  웹캠 오작동으로 해적 장면이 넘어가는 것을 막기 위함 (2026-12-12)
#
#  상태는 /project1/pirate_gate (Constant CHOP)에 둔다:
#    armed (const0value): 1 = 문 열림(해적 보임, 스윙을 셈), 0 = 닫힘(바다만)
#    t     (const1value): 마지막 활동 시각 (문 연 시각 또는 마지막 스윙, absTime.seconds)
#  다른 DAT에서는 op('/project1/pirate_gate_ctl').module.arm() 처럼 부른다.
# ============================================

ARM_ZONE = 3          # 이 존(id)을 밟으면 해적 등장 (config.json zones.list의 id)
ARM_TIMEOUT = 60.0    # 문이 열린 뒤 이 시간(초) 동안 스윙이 없으면 초기화 (관객이 지나간 경우)
HIDDEN_INDEX = 4      # pirate_switch에서 투명 이미지(pirate_none)의 입력 번호 = 바다만 보임

GATE = '/project1/pirate_gate'
SWITCH = '/project1/pirate_switch'


def _g():
    return op(GATE)


def is_armed():
    return _g().par.const0value.eval() >= 0.5


def last_active():
    return _g().par.const1value.eval()


def touch():
    """활동 시각 갱신 (타임아웃 연장)."""
    _g().par.const1value = absTime.seconds


def arm(source=''):
    """문 열기: 해적 대기 화면을 띄운다. 이미 열려 있으면 시간만 갱신."""
    if is_armed():
        touch()
        return False
    _g().par.const0value = 1
    touch()
    op(SWITCH).par.index = 0
    print('해적 등장: 문 열림 (%s)' % source)
    return True


def disarm(source=''):
    """문 닫기: 바다만 보인다."""
    _g().par.const0value = 0
    op(SWITCH).par.index = HIDDEN_INDEX
    print('해적 숨김: 문 닫힘 (%s)' % source)


def full_reset(source=''):
    """스윙 횟수 0 + swing_logic 기억값 초기화 + 문 닫기 (다음 관객 대기 상태)."""
    disarm(source)                                   # 먼저 닫아야 count_event가 0을 받을 때 '숨김'으로 처리
    sl = op('/project1/swing_logic')
    op('/project1/swing_out').par.const1value = 0
    sl.store('over', False)
    sl.unstore('done_time')
    sl.unstore('prev')
