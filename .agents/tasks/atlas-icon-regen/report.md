# Atlas icon regeneration report

## Task
Replace `installer/atlas.ico` (single 16x16 frame, 368 bytes total) with a
high-quality multi-resolution ICO rendered from the project's vector logo,
keeping the existing path and all repo references intact.

## Logo source decision (open point)
Both candidate SVGs are byte-identical:

- `apps/web/src/assets/logo.svg` — SHA256 `A8ECF359078E1E29B94F4C7D4A88A8291005CFFCFE2FAD2E4897B1C2A0E8F4AF`, 2139 bytes
- `docs/images/logo.svg` — SHA256 `A8ECF359078E1E29B94F4C7D4A88A8291005CFFCFE2FAD2E4897B1C2A0E8F4AF`, 2139 bytes

Because the files are identical the choice cannot change the output. The
generator (`scripts/make_ico.py`) reads `apps/web/src/assets/logo.svg`, since
that path is the asset shipped with the application front end (the canonical
product logo location); `docs/images/logo.svg` is its documentation copy.

## What changed
- `scripts/make_ico.py`: rewritten to render the real vector logo instead of
  the previous Pillow approximation (navy circle, hand-drawn orbit lines and
  "A" triangle). It rasterises the SVG once per target size (no downscaling
  from a single raster), preferring cairosvg and falling back to a headless
  Chrome/Edge screenshot at an exact `--window-size`, then packs the PNG frames
  into an ICONDIR. Target sizes: 16, 24, 32, 48, 64, 128, 256 px. The visual
  design is unchanged: same SVG geometry, amber orbit, cyan globe, white "A",
  alpha transparency preserved (verified per frame below).
- `installer/atlas.ico`: regenerated, 81912 bytes, valid ICONDIR with seven
  PNG-compressed 32bpp frames.
- `.agents/tasks/atlas-icon-regen/verify_ico.py`: parse/verification harness;
  `.agents/tasks/atlas-icon-regen/preview256.png`: extracted 256px frame for
  visual inspection.

No SVG source or any other project file was modified. Existing unrelated
working-tree modifications (route/queue/test files) were left untouched and
are not part of the commit.

## ICO binary parse output
Command: `.venv\Scripts\python.exe .agents\tasks\atlas-icon-regen\verify_ico.py installer\atlas.ico`

```
file=installer\atlas.ico size=81912 bytes
ICONDIR: reserved=0 type=1 entries=7
entry[0] 16x16 planes=1 bpp=32 data=831B png=True frame=(16, 16) alpha_range=(0, 255) opaque_px=124
entry[1] 24x24 planes=1 bpp=32 data=1550B png=True frame=(24, 24) alpha_range=(0, 255) opaque_px=306
entry[2] 32x32 planes=1 bpp=32 data=2281B png=True frame=(32, 32) alpha_range=(0, 255) opaque_px=557
entry[3] 48x48 planes=1 bpp=32 data=4483B png=True frame=(48, 48) alpha_range=(0, 255) opaque_px=1292
entry[4] 64x64 planes=1 bpp=32 data=6989B png=True frame=(64, 64) alpha_range=(0, 255) opaque_px=2338
entry[5] 128x128 planes=1 bpp=32 data=19336B png=True frame=(128, 128) alpha_range=(0, 255) opaque_px=9624
entry[6] 256x256 planes=1 bpp=32 data=46324B png=True frame=(256, 256) alpha_range=(0, 255) opaque_px=38909
Pillow frame sizes: [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
```

Every entry decodes to a PNG whose pixel dimensions equal the declared
directory dimensions, each carries nonzero pixel data, and each alpha channel
spans (0, 255), i.e. transparency is preserved with an opaque glyph. File size
(81912 bytes) is plausible for seven PNG frames of a detailed logo. The 256px
entry stores width/height bytes as 0 per the ICO convention for 256px.

## Repo references still resolve
- `installer/atlas-setup.nsi`: `MUI_ICON`/`MUI_UNICON` point at
  `..\installer\atlas.ico`; `File "..\installer\atlas.ico"` copies it into
  `$INSTDIR` — path unchanged, file present.
- `scripts/atlas-service.spec`: `atlas_ico = repository_root / "installer" /
  "atlas.ico"` appended to `datas` (bundled at bundle root, matching
  `tray.py`'s `_MEIPASS/atlas.ico` lookup) — path unchanged, file present.
- `apps/api/atlas_service/runtime/tray.py`: `_ico_path()` walks up to
  `installer/atlas.ico` and `build_tray_icon_image()` opens it with Pillow,
  which decodes the PNG frames.

## Verification runs (single pass, after the final edits)
1. `.venv\Scripts\python.exe scripts\make_ico.py`
   → `Created ...\installer\atlas.ico  (81912 bytes)`; rerender is
   byte-count-stable with the previously produced file.
2. `.venv\Scripts\python.exe .agents\tasks\atlas-icon-regen\verify_ico.py installer\atlas.ico`
   → parse output above; exit 0.
3. `.venv\Scripts\python.exe -m pytest tests\test_tray.py -q`
   → 7 passed (includes `test_tray_icon_image_renders_at_the_expected_size`,
   which exercises loading the new ICO through the tray code path); exit 0.
4. 256px frame extracted to `preview256.png` for visual review; size (256, 256).

Rendering note: cairosvg is installed in `.venv` but its native cairo DLL is
missing on this machine, so the generator used its headless-browser fallback;
the script retains the cairosvg fast path for environments where cairo is
available.
