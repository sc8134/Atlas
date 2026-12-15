# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Atlas background service executable."""

from pathlib import Path

repository_root = Path(SPECPATH).resolve().parent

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
    )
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
