#!/usr/bin/env python3
"""يولّد أيقونات التطبيق (PWA) من نفس هوية الموقع.

    python3 scripts/make_icons.py

بيطلع:
  assets/icons/icon-192.png
  assets/icons/icon-512.png
  assets/icons/icon-512-maskable.png   (مساحة آمنة للقص الدائري)
  assets/icons/apple-touch-icon.png    (180×180 لآيفون)

الدنيا بسيطة بالقصد: "MS" كبيرة تبان وهي صغيرة على الشاشة، و"KORA" بالأخضر تحتها.
"""
import pathlib

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "icons"
BG = (11, 18, 32)          # #0b1220
GREEN = (0, 224, 122)      # #00e07a
WHITE = (232, 238, 247)    # #e8eef7
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def glow(size, color=GREEN, strength=46):
    """هالة خضراء خفيفة في النص عشان الأيقونة تبان حيّة مش مربع مسطح."""
    layer = Image.new("RGB", (size, size), BG)
    px = layer.load()
    cx = cy = size / 2
    for y in range(size):
        for x in range(size):
            d = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 / (size * 0.72)
            k = max(0.0, 1.0 - d) ** 2
            if k <= 0:
                continue
            r, g, b = px[x, y]
            px[x, y] = (
                min(255, int(r + (color[0] - r) * k * strength / 100)),
                min(255, int(g + (color[1] - g) * k * strength / 100)),
                min(255, int(b + (color[2] - b) * k * strength / 100)),
            )
    return layer


def fit_font(text, target_w, start=400):
    size = start
    while size > 8:
        f = ImageFont.truetype(FONT, size)
        w = f.getbbox(text)[2] - f.getbbox(text)[0]
        if w <= target_w:
            return f, w
        size -= 2
    return ImageFont.truetype(FONT, 8), 8


def draw_icon(px, maskable=False):
    img = glow(px)
    d = ImageDraw.Draw(img)
    # المحتوى جوه المساحة الآمنة (62% للماسكيبل، 74% للعادي)
    usable = px * (0.60 if maskable else 0.72)

    f_ms, w_ms = fit_font("MS", usable, start=int(px * 0.55))
    f_kora, w_kora = fit_font("KORA", usable * 0.78, start=int(px * 0.22))

    h_ms = f_ms.getbbox("MS")[3] - f_ms.getbbox("MS")[1]
    h_kora = f_kora.getbbox("KORA")[3] - f_kora.getbbox("KORA")[1]
    gap = int(px * 0.035)
    total = h_ms + gap + h_kora
    top = (px - total) / 2

    d.text(((px - w_ms) / 2, top - f_ms.getbbox("MS")[1]), "MS", font=f_ms, fill=WHITE)
    d.text(((px - w_kora) / 2, top + h_ms + gap - f_kora.getbbox("KORA")[1]),
           "KORA", font=f_kora, fill=GREEN)

    # نقطة خضراء صغيرة تحت — نفس نقطة اللوجو
    r = max(2, int(px * 0.012))
    cy = int(top + total + px * 0.055)
    d.ellipse([px / 2 - r, cy - r, px / 2 + r, cy + r], fill=GREEN)
    return img


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for size, name, maskable in (
        (192, "icon-192.png", False),
        (512, "icon-512.png", False),
        (512, "icon-512-maskable.png", True),
        (180, "apple-touch-icon.png", False),
    ):
        img = draw_icon(size, maskable=maskable)
        img.save(OUT / name, "PNG", optimize=True)
        print("wrote", OUT / name)


if __name__ == "__main__":
    main()
