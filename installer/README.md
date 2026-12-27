# Atlas AI installer

- `atlas-setup.nsi` — NSIS script. Build via `scripts\build-installer.ps1`
  (or `makensis installer\atlas-setup.nsi`). Output: `Atlas-Setup.exe`.
- `atlas.ico` — application icon embedded by the script.
- `plugins\x86-unicode\InetC.dll` — vendored Unicode INetC plugin used by the
  optional install-time model download page (details below).

## Optional AI model download (INetC plugin)

The installer offers an optional "Download AI Model (optional)" page after the
files are copied. It can download either model straight into the directory the
running app reads, so no second download happens on first AI use:

| Model | Size | Destination |
| --- | --- | --- |
| Phi-4 Mini Q4_K_S | ~2.3 GB | `%LOCALAPPDATA%\AtlasAI\models\phi-4-mini-q4_k_s.gguf` |
| Qwen2.5-0.5B Q4_K_M | ~400 MB | `%LOCALAPPDATA%\AtlasAI\models\qwen2.5-0.5b-instruct-q4_k_m.gguf` |

### Canonical source of the destination and constants

The destination agreement is wired in `apps/api/atlas_service/container.py`:
it constructs both providers with `models_dir = settings.data_directory /
"models"`, and `settings.data_directory` resolves `ATLAS_DATA_DIRECTORY`
(default `%LOCALAPPDATA%\AtlasAI`). The URLs and filenames themselves live in
`packages/ai-core/atlas_ai/llm/provider.py` (`MODEL_FILENAME`,
`MODEL_DOWNLOAD_URL`) and `tiny_provider.py` (`TINY_MODEL_FILENAME`,
`TINY_MODEL_DOWNLOAD_URL`); those Python constants are the canonical values,
and `atlas-setup.nsi` duplicates them as `!define`s that must be kept in sync
(nothing else enforces the match — a drift makes the installer download a
model the app never finds). The nsi carries a comment pointing at
`container.py` for the same reason.

### Which profile the model lands in

The installer elevates (`RequestExecutionLevel admin`). When the installing
user is already an administrator, `%LOCALAPPDATA%` is their own profile and
the paths match trivially. When a standard user elevates with a different
admin account, the elevated process would otherwise resolve that admin's
`%LOCALAPPDATA%`, stranding the 2.3 GB download in a profile the app never
reads. `atlas-setup.nsi` therefore resolves the console-session (installing)
user's profile directory via `Win32_ComputerSystem`/`Win32_UserProfile` during
`.onInit` (`ResolveUserModelDirs`) and writes the model into
`<that profile>\AppData\Local\AtlasAI\models`, falling back to `%LOCALAPPDATA%`
when the lookup fails (same-account elevation, where the fallback is correct).

### Resume behavior

The install-time download itself uses INetC and is not resumable: a retry
restarts the transfer from zero. The download page and the failure dialog say
so explicitly, and both point out that if the download fails or is cancelled,
Atlas resumes it automatically (with `aria2c --continue=true`) the first time
AI is used. The lazy path is the resumable one; the install-time page is a
convenience for users who want the model present before first launch.

### Plugin build requirement

The download uses the **INetC** NSIS plugin, which shows a native Windows
progress bar with a Cancel button. The Unicode `InetC.dll` is vendored in this
repository at `installer\plugins\x86-unicode\InetC.dll`
(SHA-256 `83005624A3C515E8E4454A416693BA0FBF384FF5EA0E1471F520DFAE790D4AB7`,
244224 bytes, from the v1.0.5.7 release of
<https://github.com/DigitalMediaServer/NSIS-INetC-plugin/releases>, which
fixed progress reporting for files larger than 2 GB). It is not part of a
stock NSIS installation, which is why it is committed here.

`scripts\build-installer.ps1` copies the vendored DLL into
`C:\Program Files (x86)\NSIS\Plugins\x86-unicode\`, or — when that copy fails,
e.g. without admin rights — passes the repo plugin directory to `makensis`
via `/DATLAS_PLUGIN_DIR`. Compiling the nsi directly with a bare
`makensis installer\atlas-setup.nsi` works without the plugin but emits a
compile-time `!warning` that the download page is omitted. The release build
script, in contrast, fails loudly when neither the vendored DLL nor the NSIS
plugins folder contains `InetC.dll`, so a stock build machine can never
silently produce an installer without the download page. If the DLL is ever
deleted, restore it from the release above before building.

## Uninstall behavior

The uninstaller removes program files, shortcuts, and the registry entry, but
intentionally keeps `%LOCALAPPDATA%\AtlasAI` (database, settings, and
downloaded AI models) so a reinstall resumes where the user left off.
