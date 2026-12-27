; Atlas AI Installer
; Installs atlas-service.exe, creates shortcuts, and optionally downloads the
; Phi-4 Mini AI model (or the small Qwen2.5-0.5B model) inside the installer.
; If the model download is skipped, it downloads lazily the first time the AI
; drawer is opened.
;
; Build with:  makensis installer\atlas-setup.nsi
; Output:      installer\Atlas-Setup.exe
;
; The optional download page uses the INetC plugin, which is vendored at
; installer\plugins\x86-unicode\InetC.dll. scripts\build-installer.ps1 copies
; it into NSIS (or passes the plugin dir to makensis) and fails the release
; build when the plugin is missing, so a stock build machine cannot silently
; emit an installer without the download page. See installer\README.md.

Unicode True

!define APP_NAME      "Atlas AI"
!define APP_VERSION   "0.13.0"
!define APP_PUBLISHER "Atlas AI"
!define APP_EXE       "atlas-service.exe"
!define APP_DIR       "$PROGRAMFILES64\Atlas AI"
!define DATA_DIR      "$LOCALAPPDATA\AtlasAI"
!define MODELS_DIR    "$LOCALAPPDATA\AtlasAI\models"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\AtlasAI"

; Model download details.
; CANONICAL SOURCE: apps/api/atlas_service/container.py wires both providers
; with models_dir = settings.data_directory / "models" (ATLAS_DATA_DIRECTORY,
; default %LOCALAPPDATA%\AtlasAI) -- that wiring is what makes the destination
; below agree with the running app. The URLs and filenames mirror
; packages/ai-core/atlas_ai/llm/provider.py (MODEL_FILENAME/MODEL_DOWNLOAD_URL)
; and tiny_provider.py (TINY_MODEL_FILENAME/TINY_MODEL_DOWNLOAD_URL). Keep the
; defines below in sync with those Python constants; nothing else enforces the
; match, and a drift makes the installer download a model the app never finds.
!define MODEL_URL     "https://huggingface.co/bartowski/microsoft_Phi-4-mini-instruct-GGUF/resolve/main/microsoft_Phi-4-mini-instruct-Q4_K_S.gguf"
!define MODEL_FILE    "phi-4-mini-q4_k_s.gguf"
!define TINY_MODEL_URL "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf"
!define TINY_MODEL_FILE "qwen2.5-0.5b-instruct-q4_k_m.gguf"

; INetC plugin detection. ATLAS_PLUGIN_DIR is passed by
; scripts/build-installer.ps1 when installer\plugins\x86-unicode\InetC.dll
; exists and the plugin is not installed into NSIS itself.
!ifdef ATLAS_PLUGIN_DIR
    !addplugindir "${ATLAS_PLUGIN_DIR}\x86-unicode"
    !define ATLAS_INETC
    !echo "ATLAS: INetC found (repo-bundled) -- optional model download page will be compiled."
!else
    !if /FileExists "${NSISDIR}\Plugins\x86-unicode\InetC.dll"
        !define ATLAS_INETC
        !echo "ATLAS: INetC found (NSIS-installed) -- optional model download page will be compiled."
    !else
        !warning "INetC plugin not found; building WITHOUT the optional model download page. Restore installer\plugins\x86-unicode\InetC.dll or install the plugin into NSIS; scripts\build-installer.ps1 fails the build in this state."
    !endif
!endif

; ---- Installer appearance ----
Name "${APP_NAME} ${APP_VERSION}"
OutFile "Atlas-Setup.exe"
InstallDir "${APP_DIR}"
InstallDirRegKey HKLM "${UNINSTALL_KEY}" "InstallLocation"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
ShowInstDetails hide

; Modern UI
!include "MUI2.nsh"
!include "nsDialogs.nsh"
!include "LogicLib.nsh"
!include "WinMessages.nsh"

!define MUI_ABORTWARNING
!define MUI_ICON '..\installer\atlas.ico'
!define MUI_UNICON '..\installer\atlas.ico'
!define MUI_WELCOMEPAGE_TITLE "Welcome to Atlas AI ${APP_VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Atlas AI is your intelligent download manager.$\r$\n$\r$\nThis setup will install Atlas AI on your computer.$\r$\n$\r$\nAtlas starts immediately; you can also download the AI model (~2.3 GB) during setup, or let Atlas fetch it in the background the first time you open the AI drawer.$\r$\n$\r$\nClick Next to continue."
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Launch Atlas AI now"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_TEXT "Atlas AI has been installed.$\r$\n$\r$\nIf you downloaded an AI model during setup it is ready to use immediately. Otherwise Atlas downloads it in the background the first time you open the AI drawer. Everything else works immediately."

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!ifdef ATLAS_INETC
Page custom ModelDownloadCreate ModelDownloadLeave "Download AI Model (optional)"
!endif
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"

; ============================================================
; Optional model download page (only built when INetC is available)
; ============================================================

!ifdef ATLAS_INETC

Var ModelRadioBig
Var ModelRadioSmall
Var ModelRadioSkip

; Data directory targets under the INSTALLING user's profile. When a standard
; user elevates with a different admin account, the elevated installer process
; sees that admin's $LOCALAPPDATA, while the unelevated app later reads its own
; profile; ResolveUserModelDirs rewrites these to the console-session user's
; profile when the lookup succeeds. Defaults keep same-account elevation
; pointing at %LOCALAPPDATA%.
Var AtlasUserRoot
Var AtlasUserModels

Function ResolveUserModelDirs
    nsExec::ExecToStack 'powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$$u=(Get-CimInstance Win32_ComputerSystem).UserName; if(-not $$u){exit 3}; $$sid=([Security.Principal.NTAccount]$$u).Translate([Security.Principal.SecurityIdentifier]).Value; $$m=Get-CimInstance Win32_UserProfile|Where-Object{$$_.SID -eq $$sid}|Select-Object -First 1; if($$m){$$m.LocalPath}else{exit 3}"'
    Pop $0
    Pop $1
    ${If} $0 == 0
    ${AndIf} $1 != ""
        ; Strip the trailing CR/LF that nsExec appends to stack output.
trim_profile:
        StrCpy $2 "$1" 1 -1
        ${If} $2 == "$\r"
        ${OrIf} $2 == "$\n"
            StrCpy $1 "$1" -1
            Goto trim_profile
        ${EndIf}
        ${If} $1 != ""
        ${AndIf} ${FileExists} "$1"
            StrCpy $AtlasUserRoot   "$1\AppData\Local\AtlasAI"
            StrCpy $AtlasUserModels "$AtlasUserRoot\models"
        ${EndIf}
    ${EndIf}
FunctionEnd

Function .onInit
    StrCpy $AtlasUserRoot   "${DATA_DIR}"
    StrCpy $AtlasUserModels "${MODELS_DIR}"
    Call ResolveUserModelDirs
FunctionEnd

Function ModelDownloadCreate
    !insertmacro MUI_HEADER_TEXT \
        "Download AI Model (optional)" \
        "Choose whether Atlas should fetch an AI model now or on first use."

    nsDialogs::Create 1018
    Pop $0
    ${If} $0 == error
        Abort
    ${EndIf}

    ${NSD_CreateLabel} 0 0 100% 40u "Atlas can download its local AI model now, so AI replies work the moment you first open the drawer. If a download fails or is cancelled, Atlas resumes it automatically (from where it stopped) the first time you use AI."
    Pop $0

    ${NSD_CreateRadioButton} 0 48u 100% 12u "Download now (2.3 GB, requires internet)"
    Pop $ModelRadioBig
    ${NSD_CreateRadioButton} 0 64u 100% 12u "Download small AI model for quick commands (400 MB)"
    Pop $ModelRadioSmall
    ${NSD_CreateRadioButton} 0 80u 100% 12u "Skip - download later when I first use AI"
    Pop $ModelRadioSkip
    ${NSD_Check} $ModelRadioSkip

    nsDialogs::Show
FunctionEnd

Function ModelDownloadLeave
    ${NSD_GetState} $ModelRadioBig $0
    ${IfThen} $0 == ${BST_CHECKED} ${|} Call DownloadPhiModel ${|}
    ${NSD_GetState} $ModelRadioSmall $0
    ${IfThen} $0 == ${BST_CHECKED} ${|} Call DownloadTinyModel ${|}
FunctionEnd

Function DownloadPhiModel
    DetailPrint "Downloading Phi-4 Mini AI model (~2.3 GB)..."
    SetDetailsPrint both
    CreateDirectory "$AtlasUserRoot"
    CreateDirectory "$AtlasUserModels"
retry_phi:
    INetC::get "${MODEL_URL}" "$AtlasUserModels\${MODEL_FILE}"
    Pop $0
    ${If} $0 == "OK"
        DetailPrint "Phi-4 Mini AI model downloaded."
        Return
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "The AI model download failed ($0).$\r$\nAtlas will finish the download automatically the first time you use AI, resuming from where this attempt stopped.$\r$\n$\r$\nRetry the download now?" IDRETRY retry_phi
    Return
FunctionEnd

Function DownloadTinyModel
    DetailPrint "Downloading small AI model (~400 MB)..."
    SetDetailsPrint both
    CreateDirectory "$AtlasUserRoot"
    CreateDirectory "$AtlasUserModels"
retry_tiny:
    INetC::get "${TINY_MODEL_URL}" "$AtlasUserModels\${TINY_MODEL_FILE}"
    Pop $0
    ${If} $0 == "OK"
        DetailPrint "Small AI model downloaded."
        Return
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "The small AI model download failed ($0).$\r$\nAtlas will finish the download automatically the first time you use AI, resuming from where this attempt stopped.$\r$\n$\r$\nRetry the download now?" IDRETRY retry_tiny
    Return
FunctionEnd

!endif ; ATLAS_INETC

; ============================================================
; Installer sections
; ============================================================

Section "Atlas AI (required)" SecMain
    SectionIn RO

    ; Stop a running instance so an upgrade can overwrite the executable.
    nsExec::ExecToLog 'taskkill /F /IM "${APP_EXE}" /T'
    Sleep 1500

    SetOutPath "$INSTDIR"
    SetOverwrite on

    ; Copy the main executable
    File "..\dist\${APP_EXE}"

    ; Copy atlas icon
    File "..\installer\atlas.ico"

    ; Copy aria2c for background downloads
    File "..\vendor\aria2\aria2c.exe"

    ; Create data directories under the installing user's profile (see
    ; ResolveUserModelDirs), so the model files land where the unelevated
    ; app reads them even when elevation switched accounts. Plugin-less
    ; builds have no profile resolution and use %LOCALAPPDATA% directly.
!ifdef ATLAS_INETC
    CreateDirectory "$AtlasUserRoot"
    CreateDirectory "$AtlasUserModels"
!else
    CreateDirectory "${DATA_DIR}"
    CreateDirectory "${MODELS_DIR}"
!endif

    ; Start Menu shortcut
    CreateDirectory "$SMPROGRAMS\Atlas AI"
    CreateShortcut "$SMPROGRAMS\Atlas AI\Atlas AI.lnk" "$INSTDIR\${APP_EXE}" \
        "" "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL \
        "" "Atlas AI - Intelligent Download Manager"
    CreateShortcut "$SMPROGRAMS\Atlas AI\Uninstall Atlas AI.lnk" \
        "$INSTDIR\Uninstall.exe"

    ; Desktop shortcut
    CreateShortcut "$DESKTOP\Atlas AI.lnk" "$INSTDIR\${APP_EXE}" \
        "" "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL \
        "" "Atlas AI - Intelligent Download Manager"

    ; Write uninstall registry entries
    WriteRegStr   HKLM "${UNINSTALL_KEY}" "DisplayName"      "${APP_NAME}"
    WriteRegStr   HKLM "${UNINSTALL_KEY}" "DisplayVersion"   "${APP_VERSION}"
    WriteRegStr   HKLM "${UNINSTALL_KEY}" "Publisher"        "${APP_PUBLISHER}"
    WriteRegStr   HKLM "${UNINSTALL_KEY}" "InstallLocation"  "$INSTDIR"
    WriteRegStr   HKLM "${UNINSTALL_KEY}" "UninstallString"  "$INSTDIR\Uninstall.exe"
    WriteRegStr   HKLM "${UNINSTALL_KEY}" "DisplayIcon"      "$INSTDIR\${APP_EXE}"
    WriteRegDWORD HKLM "${UNINSTALL_KEY}" "NoModify"         1
    WriteRegDWORD HKLM "${UNINSTALL_KEY}" "NoRepair"         1
    ; Estimated size in KB
    WriteRegDWORD HKLM "${UNINSTALL_KEY}" "EstimatedSize"    97280

    ; Write uninstaller
    WriteUninstaller "$INSTDIR\Uninstall.exe"

    ; The AI model download is triggered lazily (POST /api/v1/ai/model-start)
    ; the first time the user opens the AI drawer; startup only loads an
    ; already-present model file. When the INetC plugin is available, the
    ; optional download page after this section offers an install-time
    ; download into $AtlasUserModels (the installing user's models dir) with
    ; a real progress bar, so the app finds the model on first launch and
    ; never re-downloads it.
    DetailPrint "AI model downloads when the AI drawer is first opened (optional install-time download page offered)."
SectionEnd

; ============================================================
; Uninstaller
; ============================================================

Section "Uninstall"

    ; Stop running process
    nsExec::ExecToLog 'taskkill /F /IM "${APP_EXE}" /T'

    ; Remove files
    Delete "$INSTDIR\${APP_EXE}"
    Delete "$INSTDIR\atlas.ico"
    Delete "$INSTDIR\aria2c.exe"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir  "$INSTDIR"

    ; Remove shortcuts
    Delete "$SMPROGRAMS\Atlas AI\Atlas AI.lnk"
    Delete "$SMPROGRAMS\Atlas AI\Uninstall Atlas AI.lnk"
    RMDir  "$SMPROGRAMS\Atlas AI"
    Delete "$DESKTOP\Atlas AI.lnk"

    ; Remove registry entries
    DeleteRegKey HKLM "${UNINSTALL_KEY}"

    ; NOTE: User data (the installing user's %LOCALAPPDATA%\AtlasAI) is
    ; intentionally kept so downloads and settings survive a reinstall.
    ; The uninstaller does NOT delete the AI model or database.

SectionEnd
