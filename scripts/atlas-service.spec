# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Atlas background service executable."""

from pathlib import Path

repository_root = Path(SPECPATH).resolve().parent

web_dist = repository_root / "apps" / "web" / "dist"
if not (web_dist / "index.html").is_file():
    raise SystemExit(
        "web assets are missing under apps/web/dist, run "
        "npm run build --workspace @atlas/web before packaging the service"
    )

entry = str(repository_root / "apps" / "api" / "service_entry.py")
pathex = [
    str(repository_root / "apps" / "api"),
    str(repository_root / "packages" / "my-engine"),
    str(repository_root / "packages" / "my-dl"),
]
datas = [
    (
        str(repository_root / "database" / "migrations"),
        "migrations",
    ),
    (
        str(web_dist),
        "web",
    ),
]

hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "pystray._win32",
    "webview.platforms.edgechrom",
    "webview.platforms.winforms",
    "yt_dlp",
    "yt_dlp.extractor",
    "yt_dlp.postprocessor",
]

a = Analysis(
    [entry],
    pathex=pathex,
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="atlas-service",
    debug=False,
    strip=False,
    upx=False,
    console=True,
)
