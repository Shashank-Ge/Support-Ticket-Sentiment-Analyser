"""Generates the extension's toolbar icons with Pillow.

Run once with the project's venv:
    PROJECT/.venv/Scripts/python.exe PROJECT/extension/icons/make_icons.py

Draws a simple geometric mark -- a rounded square in the near-black canvas
colour with a brand-indigo "S" (for "Sentiment") split into a smile/frown
curve, so the icon reads at both 16px (toolbar) and 128px (store listing)
without needing a photographic asset or an external image tool.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

CANVAS = (10, 10, 12, 255)       # #0A0A0C
BRAND = (99, 102, 241, 255)      # #6366F1 indigo
POSITIVE = (16, 185, 129, 255)   # #10B981 emerald (bright)
NEGATIVE = (251, 113, 133, 255)  # #FB7185 rose (bright)

OUT_DIR = Path(__file__).resolve().parent


def draw_icon(size: int) -> Image.Image:
    # Supersample 4x then downscale for clean anti-aliased edges at small sizes.
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded-square canvas background.
    radius = int(s * 0.22)
    draw.rounded_rectangle([0, 0, s - 1, s - 1], radius=radius, fill=CANVAS)

    # Brand-indigo ring inset from the edge.
    inset = int(s * 0.10)
    ring_width = max(int(s * 0.07), scale)
    draw.rounded_rectangle(
        [inset, inset, s - 1 - inset, s - 1 - inset],
        radius=int(radius * 0.8),
        outline=BRAND,
        width=ring_width,
    )

    # Sentiment glyph: a half-emerald / half-rose circle split by a
    # diagonal, evoking "positive vs negative" at a glance.
    cx, cy = s // 2, s // 2
    r = int(s * 0.27)
    bbox = [cx - r, cy - r, cx + r, cy + r]
    # Emerald upper-left half (the "positive" side).
    draw.pieslice(bbox, start=200, end=20, fill=POSITIVE)
    # Rose lower-right half (the "negative" side).
    draw.pieslice(bbox, start=20, end=200, fill=NEGATIVE)
    # Thin brand-indigo divider line through the circle for definition.
    draw.line(
        [
            (cx + r * 0.9, cy - r * 0.42),
            (cx - r * 0.9, cy + r * 0.42),
        ],
        fill=BRAND,
        width=max(int(s * 0.025), scale),
    )

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    for size in (16, 48, 128):
        icon = draw_icon(size)
        out_path = OUT_DIR / f"icon{size}.png"
        icon.save(out_path)
        print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
