"""Generate installer/atlas.ico from the Atlas vector logo.

Renders apps/web/src/assets/logo.svg at each target pixel size (the SVG is
rasterised per size, never downscaled from one large render) and packs the
resulting PNG frames into a Windows ICO. Frames are PNG-compressed for every
size including 256px, which Windows has supported since Vista.

Run with:  python scripts/make_ico.py
"""

from __future__ import annotations

import struct
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

SIZES = [16, 24, 32, 48, 64, 128, 256]

BROWSER_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def _browser_executable() -> str:
    for candidate in BROWSER_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    raise SystemExit("no Chrome or Edge executable found to rasterise the logo")


def _svg_sized(svg_text: str, size: int) -> str:
    """Return the logo markup rendered at the exact requested pixel size."""
    root = svg_text.split(">", 1)[0]
    sized_root = root.replace('width="64"', f'width="{size}"').replace(
        'height="64"', f'height="{size}"'
    )
    return sized_root + ">" + svg_text.split(">", 1)[1]


def _render_with_cairosvg(svg_text: str, size: int) -> Image.Image:
    import cairosvg
    from io import BytesIO

    png = cairosvg.svg2png(
        bytestring=svg_text.encode("utf-8"), output_width=size, output_height=size
    )
    return Image.open(BytesIO(png)).convert("RGBA")


def _render_with_headless_browser(svg_text: str, size: int) -> Image.Image:
    """Rasterise the SVG with a headless Chrome/Edge screenshot."""
    html = (
        "<!doctype html><html><head><style>"
        "html,body{margin:0;padding:0;background:transparent;overflow:hidden}"
        "</style></head><body>"
        + _svg_sized(svg_text, size)
        + "</body></html>"
    )
    with tempfile.TemporaryDirectory() as workdir:
        html_path = Path(workdir) / "logo.html"
        png_path = Path(workdir) / "logo.png"
        html_path.write_text(html, encoding="utf-8")
        subprocess.run(
            [
                _browser_executable(),
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                f"--user-data-dir={Path(workdir) / 'profile'}",
                "--default-background-color=00000000",
                f"--window-size={size},{size}",
                f"--screenshot={png_path}",
                html_path.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )
        img = Image.open(png_path).convert("RGBA")
        if img.size != (size, size):
            img = img.resize((size, size), Image.Resampling.LANCZOS)
        return img


def _render_frame(svg_text: str, size: int) -> Image.Image:
    """Render the vector logo at exactly ``size`` x ``size`` pixels."""
    try:
        return _render_with_cairosvg(svg_text, size)
    except Exception:
        return _render_with_headless_browser(svg_text, size)


def _png_bytes(img: Image.Image) -> bytes:
    from io import BytesIO

    buffer = BytesIO()
    img.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def _pack_ico(frames: dict[int, bytes]) -> bytes:
    """Assemble an ICONDIR whose entries point at PNG-compressed frames."""
    sizes = sorted(frames)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    entries = b""
    blobs = b""
    offset = 6 + 16 * len(sizes)
    for size in sizes:
        data = frames[size]
        entries += struct.pack(
            "<BBBBHHII",
            size % 256,  # 0 marks a 256px frame
            size % 256,
            0,
            0,
            1,
            32,
            len(data),
            offset,
        )
        blobs += data
        offset += len(data)
    return header + entries + blobs


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    logo_path = repo_root / "apps" / "web" / "src" / "assets" / "logo.svg"
    out_path = repo_root / "installer" / "atlas.ico"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    svg_text = logo_path.read_text(encoding="utf-8")
    frames = {size: _png_bytes(_render_frame(svg_text, size)) for size in SIZES}
    out_path.write_bytes(_pack_ico(frames))
    print(f"Created {out_path}  ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
