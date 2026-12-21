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

model_file = (
    repository_root
    / "packages"
    / "ai-core"
    / "atlas_ai"
    / "nlp"
    / "model"
    / "intent_classifier.joblib"
)
if not model_file.is_file():
    raise SystemExit(
        "trained model is missing, run "
        "python scripts/train_nlp.py before packaging the service"
    )

knowledge_data = (
    repository_root / "packages" / "ai-core" / "atlas_ai" / "knowledge" / "data"
)

vendor_aria2c = repository_root / "vendor" / "aria2" / "aria2c.exe"
if not vendor_aria2c.is_file():
    raise SystemExit(
        "vendor/aria2/aria2c.exe is missing. Run:\n"
        "  curl -L -o vendor/aria2/aria2.zip https://github.com/aria2/aria2/releases/download/release-1.37.0/aria2-1.37.0-win-64bit-build1.zip\n"
        "  Expand-Archive vendor/aria2/aria2.zip vendor/aria2 -Force\n"
        "then copy aria2c.exe to vendor/aria2/aria2c.exe"
    )

entry = str(repository_root / "apps" / "api" / "service_entry.py")
# Every module imported by database/migrations/env.py (atlas_service.config,
# atlas_media.infrastructure.models) must also appear in hiddenimports: the
# Alembic environment runs inside the frozen process where imports are only
# resolvable through the bundle graph.
pathex = [
    str(repository_root / "apps" / "api"),
    str(repository_root / "packages" / "ai-core"),
    str(repository_root / "packages" / "my-engine"),
    str(repository_root / "packages" / "my-dl"),
    str(repository_root / "packages" / "agents"),
    str(repository_root / "packages" / "media"),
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
    (
        str(model_file),
        "atlas_ai/nlp/model",
    ),
    (
        str(knowledge_data),
        "atlas_ai/knowledge/data",
    ),
    (
        str(vendor_aria2c),
        "vendor",
    ),
]

# Atlas .ico for the tray and Windows taskbar
atlas_ico = repository_root / "installer" / "atlas.ico"
if atlas_ico.is_file():
    datas.append((str(atlas_ico), "."))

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
    "atlas_ai",
    "atlas_ai.nlp",
    "atlas_ai.nlp.classifier",
    "atlas_ai.nlp.preprocessing",
    "atlas_ai.nlp.features",
    "atlas_ai.conversation",
    "atlas_ai.conversation.session",
    "atlas_ai.conversation.slots",
    "atlas_ai.conversation.store",
    "atlas_ai.memory",
    "atlas_ai.memory.long_term",
    "atlas_ai.knowledge",
    "atlas_ai.knowledge.store",
    "atlas_ai.routing",
    "atlas_ai.routing.actions",
    "atlas_ai.routing.router",
    "atlas_ai.pipeline",
    "atlas_agents",
    "atlas_agents.base",
    "atlas_agents.bus",
    "atlas_agents.bus.envelope",
    "atlas_agents.bus.message_bus",
    "atlas_agents.bus.topics",
    "atlas_agents.bus.dlq_store",
    "atlas_agents.download_agent",
    "atlas_agents.search_agent",
    "atlas_agents.media_agent",
    "atlas_agents.browser_agent",
    "atlas_agents.system_agent",
    "atlas_agents.verification_agent",
    "atlas_media",
    "atlas_media.domain",
    "atlas_media.domain.entities",
    "atlas_media.domain.errors",
    "atlas_media.ffmpeg",
    "atlas_media.ffmpeg.probe",
    "atlas_media.ffmpeg.converter",
    "atlas_media.ffmpeg.thumbnail",
    "atlas_media.infrastructure",
    "atlas_media.infrastructure.models",
    "atlas_media.infrastructure.repository",
    "atlas_media.application",
    "atlas_media.application.library_service",
    "atlas_media.library",
    "atlas_media.thumbnail",
    "atlas_media.thumbnail.service",
    "atlas_media.conversion",
    "atlas_media.conversion.queue",
    "my_dl",
    "my_dl.cli",
    "atlas_service.infrastructure.dependency_bootstrap",
    "atlas_ai.llm",
    "atlas_ai.llm.provider",
    "atlas_ai.llm.training_logger",
    "llama_cpp",
    "sklearn",
    "sklearn.svm",
    "sklearn.calibration",
    "sklearn.pipeline",
    "sklearn.feature_extraction.text",
    "sklearn.linear_model",
    "joblib",
]

binaries = []
# llama-cpp-python ships native wheels; force-collect its shared libraries so
# the local LLM can load inside the frozen process when the wheel is present.
try:
    from PyInstaller.utils import hooks as pyinstaller_hooks

    binaries += pyinstaller_hooks.collect_dynamic_libs("llama_cpp")
except Exception:
    pass

a = Analysis(
    [entry],
    pathex=pathex,
    binaries=binaries,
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
    console=False,
    icon=str(atlas_ico) if atlas_ico.is_file() else None,
)
