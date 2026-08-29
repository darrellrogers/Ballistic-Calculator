"""Generate the app icons.

    python3 tools/make_icons.py

The mark is the idea of the app in one picture: a bullet path crossing the
line of sight twice, with both crossings dotted. Drawn at 4x and downsampled
so the curve stays smooth at 192 px.
"""

import os

from PIL import Image, ImageDraw

BG = (17, 19, 24, 255)
ACCENT = (255, 164, 27, 255)
SIGHT = (152, 160, 173, 255)
ZERO = (78, 203, 113, 255)
OUT = "docs/icons"
SS = 4                      # supersample factor


def trajectory(w, h, inset):
    """Points of a stylised path: starts low left, arcs over, falls away."""
    x0, x1 = inset, w - inset
    los = h * 0.56
    start = los + h * 0.10          # below the sight line, as a real bullet is
    apex = los - h * 0.17
    pts = []
    steps = 220
    for i in range(steps + 1):
        t = i / steps
        x = x0 + (x1 - x0) * t
        # A parabola through (0, start) with its top at t=0.45, falling after.
        y = start - (start - apex) * (1 - ((t - 0.45) / 0.45) ** 2)
        pts.append((x, y))
    return pts, los


def crossings(pts, los):
    out = []
    for a, b in zip(pts, pts[1:]):
        if (a[1] - los) * (b[1] - los) <= 0 and a[1] != b[1]:
            f = (los - a[1]) / (b[1] - a[1])
            out.append((a[0] + f * (b[0] - a[0]), los))
    return out


def render(size, maskable=False):
    s = size * SS
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    if maskable:
        # Maskable icons get cropped to a circle by the launcher, so the mark
        # must sit inside the safe zone and the background must bleed to edge.
        d.rectangle([0, 0, s, s], fill=BG)
        inset = s * 0.26
    else:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=s * 0.22, fill=BG)
        inset = s * 0.16

    pts, los = trajectory(s, s, inset)

    # line of sight, dashed
    dash, gap = s * 0.045, s * 0.030
    x = inset * 0.72
    while x < s - inset * 0.72:
        d.line([(x, los), (min(x + dash, s - inset * 0.72), los)],
               fill=SIGHT, width=max(1, int(s * 0.016)))
        x += dash + gap

    # PIL's polyline joints leave spikes on a tight curve at this weight, so
    # stamp a round brush along the path instead -- slower, but clean.
    brush = max(2, int(s * 0.048))
    for x, y in pts:
        d.ellipse([x - brush, y - brush, x + brush, y + brush], fill=ACCENT)

    r = s * 0.042
    for cx, cy in crossings(pts, los):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ZERO,
                  outline=BG, width=max(1, int(s * 0.012)))

    return img.resize((size, size), Image.LANCZOS)


def main():
    os.makedirs(OUT, exist_ok=True)
    jobs = [("icon-192.png", 192, False), ("icon-512.png", 512, False),
            ("icon-512-maskable.png", 512, True),
            ("apple-touch-icon.png", 180, False)]
    for name, size, maskable in jobs:
        img = render(size, maskable)
        if name == "apple-touch-icon.png":
            # iOS applies its own rounding and does not honour transparency.
            flat = Image.new("RGB", img.size, BG[:3])
            flat.paste(img, mask=img.split()[3])
            flat.save(os.path.join(OUT, name))
        else:
            img.save(os.path.join(OUT, name))
        print("wrote %s (%dx%d)" % (name, size, size))

    fav = render(64, False)
    fav.save("docs/favicon.png")
    print("wrote favicon.png")


if __name__ == "__main__":
    main()
