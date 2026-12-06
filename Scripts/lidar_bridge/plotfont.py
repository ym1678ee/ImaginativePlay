"""matplotlib 한글 글꼴 설정. 이 PC에 실제로 있는 글꼴만 골라서 쓴다.

글꼴 목록에 없는 이름을 넣으면 그릴 때마다 "findfont: Font family ... not found"가 터미널에 쏟아진다.
"""
import matplotlib.pyplot as plt
from matplotlib import font_manager

CANDIDATES = ["Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR"]


def use_korean_font():
    available = {f.name for f in font_manager.fontManager.ttflist}
    chosen = [name for name in CANDIDATES if name in available]
    plt.rcParams["font.family"] = chosen + ["DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    return chosen
