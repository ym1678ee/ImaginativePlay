"""임시 배경 이미지 6장과 임시 엄마 목소리를 만든다 (실제 에셋이 나오면 같은 파일명으로 덮어쓰면 됨).

    python make_temp_assets.py            # 프로젝트 루트의 assets/temp/ 에 생성
    python make_temp_assets.py --voice    # 엄마 목소리만 다시 생성 (이미지는 그대로)

만드는 파일 (1280x720, 16:9):
    living_front.png  living_side.png  living_floor.png   거실 (정면/측면/바닥)
    sea_front.png     sea_side.png     sea_floor.png      바다 (정면/측면/바닥)
    mom_voice.wav     엄마 목소리 (Windows 한국어 음성 합성, 없으면 차임 소리)
                      앞에 무음 LEAD_SILENCE_S초를 붙인다: 소리 장치가 절전에서 깨어나는 동안 첫 음절이 잘리는 것을 막음
                      (실제 에셋도 앞에 1초 정도 무음을 두는 것을 권장)
"""
import math
import os
import random
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1280, 720
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
OUT = os.path.join(ROOT, "assets", "temp")
FONT = "C:/Windows/Fonts/malgunbd.ttf"
VOICE_TEXT = "얘야, 밥 먹자! 이제 들어와."
LEAD_SILENCE_S = 1.0   # 앞 무음(초)


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def gradient(top, bottom, h=H, w=W):
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    img = np.array(top, np.float32) * (1 - t) + np.array(bottom, np.float32) * t
    return np.repeat(img, w, axis=1)


def crayon(img, seed):
    """크레파스 느낌의 거친 질감 (가로 결 노이즈 + 약간의 흐림)."""
    rng = np.random.default_rng(seed)
    a = np.asarray(img, np.float32)
    grain = rng.normal(0, 10, (H, W, 1)).astype(np.float32)
    streak = rng.normal(0, 6, (H, 1, 1)).astype(np.float32)
    a = np.clip(a + grain + streak, 0, 255).astype(np.uint8)
    return Image.fromarray(a).filter(ImageFilter.GaussianBlur(0.6))


def label(d, text, color=(40, 40, 40)):
    d.text((24, H - 52), "임시: " + text, font=font(28), fill=color)


def living_front():
    img = Image.fromarray(gradient((238, 222, 196), (222, 200, 168)).astype(np.uint8))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 560, W, H), fill=(170, 120, 80))                       # 바닥 띠
    d.rectangle((470, 90, 810, 330), fill=(170, 215, 245), outline=(120, 90, 60), width=10)  # 창문
    d.line((640, 90, 640, 330), fill=(120, 90, 60), width=8)
    d.line((470, 210, 810, 210), fill=(120, 90, 60), width=8)
    d.rounded_rectangle((380, 380, 900, 560), 30, fill=(200, 90, 80))        # 소파
    d.rounded_rectangle((350, 330, 930, 420), 30, fill=(215, 105, 95))
    d.rectangle((1020, 200, 1035, 560), fill=(90, 70, 50))                   # 스탠드
    d.polygon([(960, 200), (1095, 200), (1060, 120), (995, 120)], fill=(250, 220, 120))
    d.rectangle((120, 150, 300, 300), fill=(250, 245, 230), outline=(150, 110, 70), width=8)  # 액자
    d.ellipse((170, 190, 250, 260), fill=(120, 190, 120))
    label(d, "거실 (정면)")
    return crayon(img, 1)


def living_side():
    img = Image.fromarray(gradient((236, 218, 190), (220, 196, 162)).astype(np.uint8))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 560, W, H), fill=(170, 120, 80))
    d.rectangle((140, 120, 520, 560), fill=(150, 105, 70))                   # 책장
    rnd = random.Random(2)
    for row in range(4):
        y = 140 + row * 105
        d.rectangle((150, y + 88, 510, y + 98), fill=(120, 85, 55))
        x = 160
        while x < 490:
            bw = rnd.randint(18, 40)
            d.rectangle((x, y + rnd.randint(10, 30), x + bw, y + 88),
                        fill=rnd.choice([(220, 80, 70), (80, 140, 210), (240, 200, 80), (110, 180, 110)]))
            x += bw + 4
    d.rectangle((760, 420, 1000, 560), fill=(240, 180, 80), outline=(160, 110, 50), width=6)  # 장난감 상자
    d.ellipse((800, 360, 880, 440), fill=(220, 80, 80))
    d.ellipse((1080, 300, 1180, 400), fill=(90, 160, 90))                    # 화분
    d.rectangle((1105, 400, 1155, 560), fill=(170, 100, 60))
    label(d, "거실 (측면)")
    return crayon(img, 2)


def living_floor():
    img = Image.new("RGB", (W, H), (180, 130, 85))
    d = ImageDraw.Draw(img)
    for i, y in enumerate(range(0, H, 60)):                                  # 마루 판자
        d.line((0, y, W, y), fill=(140, 95, 60), width=4)
        off = 0 if i % 2 else 160
        for x in range(off, W, 320):
            d.line((x, y, x, y + 60), fill=(140, 95, 60), width=3)
    d.ellipse((290, 150, 990, 570), fill=(200, 80, 90))                      # 러그
    d.ellipse((350, 190, 930, 530), fill=(230, 190, 120))
    d.ellipse((450, 260, 830, 460), fill=(200, 80, 90))
    label(d, "거실 (바닥)")
    return crayon(img, 3)


def waves(d, y0, y1, color, amp, period, seed, width=5):
    rnd = random.Random(seed)
    for y in range(y0, y1, 34):
        ph = rnd.random() * 6.28
        pts = [(x, y + amp * math.sin(x / period + ph)) for x in range(0, W + 20, 20)]
        d.line(pts, fill=color, width=width)


def sea_front():
    sky = gradient((140, 200, 245), (205, 235, 250), h=330)
    sea = gradient((40, 120, 190), (20, 70, 140), h=H - 330)
    img = Image.fromarray(np.vstack([sky, sea]).astype(np.uint8))
    d = ImageDraw.Draw(img)
    d.ellipse((1020, 60, 1140, 180), fill=(255, 220, 110))                   # 해
    for cx in (220, 520):                                                    # 구름
        for dx in (0, 50, 100):
            d.ellipse((cx + dx, 80, cx + dx + 90, 150), fill=(255, 255, 255))
    waves(d, 350, H, (150, 210, 240), 8, 45, 4)
    label(d, "바다 (정면)", (255, 255, 255))
    return crayon(img, 4)


def sea_side():
    sky = gradient((150, 205, 245), (210, 238, 250), h=360)
    sea = gradient((45, 125, 195), (25, 75, 145), h=H - 360)
    img = Image.fromarray(np.vstack([sky, sea]).astype(np.uint8))
    d = ImageDraw.Draw(img)
    d.polygon([(760, 360), (900, 250), (1040, 360)], fill=(110, 160, 90))    # 섬
    d.rectangle((890, 180, 902, 260), fill=(120, 80, 50))                    # 야자수
    for ang in (-40, -10, 20, 50):
        a = math.radians(ang)
        d.line((896, 180, 896 + 70 * math.cos(a), 180 - 30 + 50 * math.sin(a)), fill=(60, 140, 60), width=10)
    d.polygon([(200, 330), (330, 330), (300, 360), (230, 360)], fill=(140, 90, 60))  # 멀리 배
    d.line((265, 330, 265, 250), fill=(90, 60, 40), width=5)
    d.polygon([(268, 255), (268, 320), (320, 320)], fill=(245, 245, 240))
    waves(d, 380, H, (150, 210, 240), 7, 40, 5)
    label(d, "바다 (측면)", (255, 255, 255))
    return crayon(img, 5)


def sea_floor():
    img = Image.fromarray(gradient((40, 115, 185), (30, 95, 165)).astype(np.uint8))
    d = ImageDraw.Draw(img)
    waves(d, 0, H, (90, 170, 225), 10, 55, 6, width=6)
    rnd = random.Random(7)
    for _ in range(40):                                                      # 물빛 반짝임
        x, y, r = rnd.randint(0, W), rnd.randint(0, H), rnd.randint(4, 12)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(190, 230, 250))
    label(d, "바다 (바닥)", (255, 255, 255))
    return crayon(img, 6)


def pad_lead_silence(path, sec=LEAD_SILENCE_S):
    """WAV 앞에 무음 sec초를 붙인다 (형식은 원본 그대로)."""
    with wave.open(path) as r:
        params = r.getparams()
        data = r.readframes(r.getnframes())
    pad = b"\x00" * (int(params.framerate * sec) * params.nchannels * params.sampwidth)
    with wave.open(path, "wb") as w:
        w.setparams(params)
        w.writeframes(pad + data)


def mom_voice(path):
    """Windows 한국어 음성(Heami 등)으로 합성. 실패하면 차임 소리."""
    ps = (
        "Add-Type -AssemblyName System.Speech;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -eq 'ko-KR' } | Select-Object -First 1;"
        "if (-not $v) { exit 2 };"
        "$s.SelectVoice($v.VoiceInfo.Name); $s.Rate = 0;"
        f"$s.SetOutputToWaveFile('{path}'); $s.Speak('{VOICE_TEXT}'); $s.Dispose()"
    )
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)
    if r.returncode == 0 and os.path.exists(path) and os.path.getsize(path) > 1000:
        pad_lead_silence(path)
        return "음성 합성"
    sr = 44100
    t = np.arange(int(sr * 2.5)) / sr
    sig = np.zeros_like(t)
    for i, f in enumerate((660, 880, 1046)):
        tt = t - i * 0.35
        sig += np.where(tt >= 0, np.sin(2 * np.pi * f * tt) * np.exp(-3 * np.clip(tt, 0, None)), 0)
    pcm = (sig / np.abs(sig).max() * 0.6 * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    pad_lead_silence(path)
    return "차임 (한국어 음성 없음)"


def main():
    os.makedirs(OUT, exist_ok=True)
    if "--voice" not in sys.argv[1:]:
        make_images()
    make_voice()


def make_images():
    makers = {"living_front": living_front, "living_side": living_side, "living_floor": living_floor,
              "sea_front": sea_front, "sea_side": sea_side, "sea_floor": sea_floor}
    for name, fn in makers.items():
        p = os.path.join(OUT, name + ".png")
        fn().save(p)
        print("이미지:", p)


def make_voice():
    p = os.path.join(OUT, "mom_voice.wav")
    how = mom_voice(p)
    with wave.open(p) as w:
        sec = w.getnframes() / w.getframerate()
    print(f"소리: {p} ({how}, 앞 무음 {LEAD_SILENCE_S}초 포함 {sec:.1f}초)")


if __name__ == "__main__":
    sys.exit(main())
