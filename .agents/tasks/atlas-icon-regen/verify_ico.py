"""Parse installer/atlas.ico and report its ICONDIR contents."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PIL import Image

ico_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("installer/atlas.ico")
data = ico_path.read_bytes()

reserved, icon_type, count = struct.unpack_from("<HHH", data, 0)
print(f"file={ico_path} size={len(data)} bytes")
print(f"ICONDIR: reserved={reserved} type={icon_type} entries={count}")

offset = 6
for index in range(count):
    (
        width,
        height,
        colors,
        _reserved,
        planes,
        bitcount,
        data_size,
        data_offset,
    ) = struct.unpack_from("<BBBBHHII", data, offset)
    offset += 16
    blob = data[data_offset : data_offset + data_size]
    is_png = blob[:8] == b"\x89PNG\r\n\x1a\n"
    with Image.open(__import__("io").BytesIO(blob)) as frame:
        frame.load()
        alpha = frame.getchannel("A")
        extrema = alpha.getextrema()
        opaque = sum(1 for a in alpha.getdata() if a == 255)
    print(
        f"entry[{index}] {width or 256}x{height or 256} planes={planes} "
        f"bpp={bitcount} data={data_size}B png={is_png} "
        f"frame={frame.size} alpha_range={extrema} opaque_px={opaque}"
    )

with Image.open(ico_path) as ico:
    ico.load()
    print(f"Pillow frame sizes: {sorted(ico.info.get('sizes', []))}")
