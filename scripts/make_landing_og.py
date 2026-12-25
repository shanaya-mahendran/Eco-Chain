"""Build apps/landing/public/og.png (1200x630) from the real household home screenshot.

Usage: python scripts/make_landing_og.py
Needs Pillow. Downloads the Manrope variable font to a temp folder on first run.
"""
from __future__ import annotations

import math
import os
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps" / "landing" / "public" / "og.png"
PHONE = ROOT / "apps" / "landing" / "public" / "images" / "household-home.png"
FONT_URL = "https://github.com/google/fonts/raw/main/ofl/manrope/Manrope%5Bwght%5D.ttf"

INK = (20, 40, 31)
MUTED = (85, 101, 92)
PRIMARY = (10, 96, 67)
SOFT = (204, 229, 198)
CANVAS = (250, 251, 245)
CARD = (255, 255, 255)


def font_file() -> str:
    target = Path(tempfile.gettempdir()) / "Manrope-variable.ttf"
    if not target.exists():
        req = urllib.request.Request(FONT_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            target.write_bytes(resp.read())
    return str(target)


def font(path: str, size: int, weight: int) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(path, size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def leaf(size: int) -> Image.Image:
    """Flat leaf mark: a rotated lens with a mint vein, in the brand colours."""
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = s * 0.52, s * 0.48
    length, width, angle = s * 0.42, s * 0.26, math.radians(-38)
    pts = []
    for i in range(121):
        t = -1 + 2 * i / 120
        x = length * t
        y = width * (1 - t * t) ** 0.85
        pts.append((x, -y))
    for i in range(121):
        t = 1 - 2 * i / 120
        x = length * t
        y = width * (1 - t * t) ** 0.85
        pts.append((x, y))
    rot = [(cx + x * math.cos(angle) - y * math.sin(angle), cy + x * math.sin(angle) + y * math.cos(angle)) for x, y in pts]
    d.polygon(rot, fill=PRIMARY + (255,))
    vein = [(cx + length * 0.9 * t * math.cos(angle) - 0 * math.sin(angle), cy + length * 0.9 * t * math.sin(angle)) for t in (-0.85, 0.8)]
    d.line(vein, fill=SOFT + (255,), width=int(s * 0.05))
    return img.resize((size, size), Image.LANCZOS)


def rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius=radius, fill=255)
    return mask


def main() -> None:
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), CANVAS)
    d = ImageDraw.Draw(img)
    ff = font_file()
    bold = font(ff, 58, 800)
    semi = font(ff, 26, 700)
    body = font(ff, 24, 500)
    small = font(ff, 19, 600)
    word = font(ff, 34, 800)

    # soft flat circle behind the phone, no gradient
    d.ellipse([770, 90, 1130, 450], fill=SOFT)

    # phone frame with the real household home screen (demo data)
    phone = Image.open(PHONE).convert("RGB")
    ph_h = 540
    ph_w = int(phone.width * ph_h / phone.height)
    phone = phone.resize((ph_w, ph_h), Image.LANCZOS)
    pad = 10
    fx0 = 1120 - ph_w - pad * 2
    fy0 = 52
    fw, fh = ph_w + pad * 2, ph_h + pad * 2
    d.rounded_rectangle([fx0 + 14, fy0 + 18, fx0 + fw + 14, fy0 + fh + 18], radius=36, fill=(222, 231, 218))
    d.rounded_rectangle([fx0, fy0, fx0 + fw, fy0 + fh], radius=36, fill=INK)
    img.paste(phone, (fx0 + pad, fy0 + pad), rounded_mask((ph_w, ph_h), 27))

    # brand row
    img.paste(leaf(42), (76, 80), leaf(42))
    d.text((126, 82), "EcoChain", font=word, fill=INK)

    # headline and support lines
    d.text((76, 190), "Recyclables", font=bold, fill=INK)
    d.text((76, 256), "collected.", font=bold, fill=INK)
    d.text((76, 322), "No phone number", font=bold, fill=PRIMARY)
    d.text((76, 388), "needed.", font=bold, fill=PRIMARY)
    d.text((78, 486), "Request a pickup. Show your code.", font=body, fill=MUTED)
    d.text((78, 518), "Earn points when the collector arrives.", font=body, fill=MUTED)

    # proof strip
    d.rounded_rectangle([78, 566, 380, 604], radius=19, fill=SOFT)
    d.text((96, 573), "Random sticker ID. No personal details.", font=small, fill=PRIMARY)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, "PNG", optimize=True)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB) {img.size}")


if __name__ == "__main__":
    main()
