"""Generate installer/atlas.ico from the Atlas logo geometry using Pillow.

Produces a Windows ICO with four embedded sizes: 16, 32, 48, 256.
Run with:  python scripts/make_ico.py
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw


def _draw_atlas_icon(size: int) -> Image.Image:
    """Render the Atlas logo at the given square pixel size."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    cx = size / 2
    cy = size / 2
    r_outer = size / 2 - 1

    # Dark navy background circle
    draw.ellipse(
        [cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer],
        fill=(7, 13, 26, 255),
    )

    # Amber outer ring
    ring_w = max(1, int(size * 0.025))
    draw.ellipse(
        [cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer],
        outline=(245, 158, 11, 180),
        width=ring_w,
    )

    # Cyan globe circle
    globe_r = size * 0.28
    draw.ellipse(
        [cx - globe_r, cy - globe_r, cx + globe_r, cy + globe_r],
        outline=(6, 182, 212, 200),
        width=max(1, int(size * 0.02)),
    )

    # Amber tilted orbit ellipse (approximated as a rotated ellipse)
    orbit_rx = size * 0.40
    orbit_ry = size * 0.14
    angle_deg = -20
    angle_rad = math.radians(angle_deg)
    steps = max(60, size * 2)
    orbit_points: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = 2 * math.pi * i / steps
        x = orbit_rx * math.cos(t)
        y = orbit_ry * math.sin(t)
        xr = x * math.cos(angle_rad) - y * math.sin(angle_rad)
        yr = x * math.sin(angle_rad) + y * math.cos(angle_rad)
        orbit_points.append((cx + xr, cy + yr))
    orbit_w = max(1, int(size * 0.028))
    draw.line(orbit_points, fill=(245, 158, 11, 230), width=orbit_w)

    # White "A" glyph in the centre - drawn as a triangle outline
    letter_h = size * 0.38
    letter_w = size * 0.30
    ax = cx - letter_w / 2
    bx = cx + letter_w / 2
    top_y = cy - letter_h * 0.55
    bot_y = cy + letter_h * 0.45
    mid_y = cy + letter_h * 0.05
    glyph_w = max(1, int(size * 0.07))

    # Left leg
    draw.line([(ax, bot_y), (cx, top_y)], fill=(241, 245, 249, 255), width=glyph_w)
    # Right leg
    draw.line([(cx, top_y), (bx, bot_y)], fill=(241, 245, 249, 255), width=glyph_w)
    # Crossbar
    cross_lx = cx - letter_w * 0.28
    cross_rx = cx + letter_w * 0.28
    draw.line([(cross_lx, mid_y), (cross_rx, mid_y)], fill=(241, 245, 249, 255), width=glyph_w)

    # Amber satellite dot on orbit
    sat_angle = math.radians(-20 + 45)
    sat_x = cx + orbit_rx * math.cos(sat_angle)
    sat_y = cy + orbit_ry * math.sin(math.radians(-20 + 45))
    sat_r = max(1, int(size * 0.045))
    draw.ellipse(
        [sat_x - sat_r, sat_y - sat_r, sat_x + sat_r, sat_y + sat_r],
        fill=(245, 158, 11, 230),
    )

    return img


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    out_path = repo_root / "installer" / "atlas.ico"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    sizes = [16, 32, 48, 256]
    frames = [_draw_atlas_icon(s).convert("RGBA") for s in sizes]

    # ICO format: save the largest first; Pillow builds a valid multi-size ICO
    frames[0].save(
        out_path,
        format="ICO",
        sizes=[(s, s) for s in sizes],
        append_images=frames[1:],
    )
    print(f"Created {out_path}  ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
