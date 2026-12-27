# Atlas AI installer

- `atlas-setup.nsi` — NSIS script. Build via `scripts\build-installer.ps1`
  (or `makensis installer\atlas-setup.nsi`). Output: `Atlas-Setup.exe`.
- `atlas.ico` — application icon embedded by the script.

## Optional AI model download (INetC plugin)

The installer offers an optional "Download AI Model (optional)" page after the
files are copied. It can download either model straight into the directory the
running app reads, so no second download happens on first AI use:

| Model | Size | Destination |
| --- | --- | --- |
| Phi-4 Mini Q4_K_S | ~2.3 GB | `%LOCALAPPDATA%\AtlasAI\models\phi-4-mini-q4_k_s.gguf` |
| Qwen2.5-0.5B Q4_K_M | ~400 MB | `%LOCALAPPDATA%\AtlasAI\models\qwen2.5-0.5b-instruct-q4_k_m.gguf` |

Both destinations and filenames match the runtime providers
(`packages/ai-core/atlas_ai/llm/provider.py` and `tiny_provider.py`), which
resolve the model directory from `ATLAS_DATA_DIRECTORY` (default
`%LOCALAPPDATA%\AtlasAI`).

The download itself uses the **INetC** NSIS plugin, which shows a native
Windows progress bar with a Cancel button. INetC is *not* bundled in this
repository, and it is not part of a stock NSIS installation.

### Installing the plugin

1. Download the Unicode build of the InetC plugin:
   - project page: <https://nsis.sourceforge.io/InetC_plug-in>
   - releases (contains `InetC.dll` builds for NSIS 3.x):
     <https://github.com/DigitalMediaServer/NSIS-INetC-plugin/releases>
2. Put `InetC.dll` in **one** of these places:
   - repo-bundled: `installer\plugins\x86-unicode\InetC.dll`
     (`scripts\build-installer.ps1` copies it into the NSIS plugins folder,
      or passes `/DATLAS_PLUGIN_DIR=...\installer\plugins` to `makensis`
      when the copy fails, e.g. without admin rights);
   - NSIS-installed: `C:\Program Files (x86)\NSIS\Plugins\x86-unicode\InetC.dll`.

### Behavior without the plugin

`atlas-setup.nsi` detects the plugin at compile time
(`ATLAS_PLUGIN_DIR` define or `${NSISDIR}\Plugins\x86-unicode\InetC.dll`).
Without the plugin the installer still compiles and works; it simply omits the
optional download page, and the models keep downloading lazily the first time
the user opens the AI drawer — exactly the pre-existing behavior. This is why
the plugin is documented here instead of being a hard build requirement.

## Uninstall behavior

The uninstaller removes program files, shortcuts, and the registry entry, but
intentionally keeps `%LOCALAPPDATA%\AtlasAI` (database, settings, and
downloaded AI models) so a reinstall resumes where the user left off.
