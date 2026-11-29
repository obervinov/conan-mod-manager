"""Draws the app icon: a bronze double-bitted axe on a dark stone badge.

Writes conan_mm/assets/icon.ico (16-256 px, used by the exe and the window) and icon.png (256 px).
Needs Pillow, which is a build-time tool only: `pip install pillow && python tools/make_icon.py`.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

S = 1024  # drawn large, then downsampled for clean edges
OUT = Path(__file__).resolve().parent.parent / "conan_mm" / "assets"

STONE_TOP, STONE_BOTTOM = (58, 49, 42), (22, 18, 15)
BRONZE, BRONZE_LIGHT, BRONZE_DARK = (200, 135, 58), (238, 184, 104), (122, 74, 28)
HANDLE, HANDLE_DARK = (120, 82, 50), (74, 48, 28)


def badge():
    """Rounded square with a vertical stone gradient and a bronze rim."""
    grad = Image.new("RGBA", (S, S))
    px = grad.load()
    for y in range(S):
        k = y / (S - 1)
        c = tuple(round(a + (b - a) * k) for a, b in zip(STONE_TOP, STONE_BOTTOM)) + (255,)
        for x in range(S):
            px[x, y] = c
    mask = Image.new("L", (S, S), 0)
    m = 40
    ImageDraw.Draw(mask).rounded_rectangle((m, m, S - m, S - m), radius=190, fill=255)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    img.paste(grad, mask=mask)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((m, m, S - m, S - m), radius=190, outline=BRONZE_DARK, width=34)
    d.rounded_rectangle((m + 30, m + 30, S - m - 30, S - m - 30), radius=165, outline=BRONZE, width=14)
    return img


def blade(cx, cy, side):
    """One axe bit: narrow at the handle, flaring to a convex cutting edge."""
    neck_half, reach, edge_half, bulge = 70, 290, 250, 70
    x0 = cx + side * 40
    x1 = cx + side * reach
    pts = [(x0, cy - neck_half)]
    pts.append((cx + side * (reach * 0.55), cy - edge_half * 0.62))
    pts.append((x1, cy - edge_half))
    for i in range(1, 24):  # convex edge from top tip to bottom tip
        a = -math.pi / 2 + math.pi * i / 24
        pts.append((x1 + side * bulge * math.cos(a), cy + edge_half * math.sin(a)))
    pts.append((x1, cy + edge_half))
    pts.append((cx + side * (reach * 0.55), cy + edge_half * 0.62))
    pts.append((x0, cy + neck_half))
    return pts


def axe(img):
    cx, cy = S // 2, 400
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # handle with a darker grip wrap
    d.rounded_rectangle((cx - 34, 210, cx + 34, 860), radius=30, fill=HANDLE)
    for y in range(640, 840, 46):
        d.rounded_rectangle((cx - 38, y, cx + 38, y + 24), radius=10, fill=HANDLE_DARK)
    d.ellipse((cx - 48, 830, cx + 48, 900), fill=BRONZE_DARK)
    for side in (-1, 1):
        d.polygon(blade(cx, cy, side), fill=BRONZE)
    # bevel: lighter inner band along each edge
    for side in (-1, 1):
        inner = [(cx + (x - cx) * 0.86, cy + (y - cy) * 0.82) for x, y in blade(cx, cy, side)]
        d.polygon(inner, fill=BRONZE_LIGHT)
        core = [(cx + (x - cx) * 0.72, cy + (y - cy) * 0.66) for x, y in blade(cx, cy, side)]
        d.polygon(core, fill=BRONZE)
    d.rounded_rectangle((cx - 62, cy - 96, cx + 62, cy + 96), radius=26, fill=BRONZE_DARK)
    d.rounded_rectangle((cx - 40, cy - 74, cx + 40, cy + 74), radius=16, fill=BRONZE)
    alpha = layer.split()[3].filter(ImageFilter.GaussianBlur(18)).point(lambda a: a * 150 // 255)
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    shadow.putalpha(alpha)
    img.alpha_composite(shadow, (14, 22))
    img.alpha_composite(layer)
    return img


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    img = axe(badge())
    sizes = [256, 128, 64, 48, 32, 24, 16]
    img.resize((256, 256), Image.LANCZOS).save(OUT / "icon.png")
    img.save(OUT / "icon.ico", sizes=[(s, s) for s in sizes])
    print(f"wrote {OUT / 'icon.ico'} and icon.png")


if __name__ == "__main__":
    main()
