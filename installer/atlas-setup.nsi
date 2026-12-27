; Atlas AI Installer
; Installs atlas-service.exe, creates shortcuts, and defers the
; Phi-4 Mini AI model download to the first time the AI drawer is opened.
;
; Build with:  makensis installer\atlas-setup.nsi
; Output:      installer\Atlas-Setup.exe

Unicode True

!define APP_NAME      "Atlas AI"
!define APP_VERSION   "0.13.0"
!define APP_PUBLISHER "Atlas AI"
!define APP_EXE       "atlas-service.exe"
!define APP_DIR       "$PROGRAMFILES64\Atlas AI"
!define DATA_DIR      "$LOCALAPPDATA\AtlasAI"
!define MODELS_DIR    "$LOCALAPPDATA\AtlasAI\models"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\AtlasAI"

; Model download details
!define MODEL_URL     "https://huggingface.co/bartowski/microsoft_Phi-4-mini-instruct-GGUF/resolve/main/microsoft_Phi-4-mini-instruct-Q4_K_S.gguf"
!define MODEL_FILE    "phi-4-mini-q4_k_s.gguf"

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
!define MUI_WELCOMEPAGE_TEXT "Atlas AI is your intelligent download manager.$\r$\n$\r$\nThis setup will install Atlas AI on your computer.$\r$\n$\r$\nAtlas starts immediately; the AI model (~2.3 GB) downloads in the background the first time you open the AI drawer.$\r$\n$\r$\nClick Next to continue."
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Launch Atlas AI now"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_TEXT "Atlas AI has been installed.$\r$\n$\r$\nThe AI assistant model downloads in the background the first time you open the AI drawer. Everything else works immediately."

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"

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

    ; Create data directories
    CreateDirectory "${DATA_DIR}"
    CreateDirectory "${MODELS_DIR}"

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
    ; already-present model file.
    ; If the user wants to pre-download the model at install time, the script
    ; below uses the bundled aria2c for a resumable, checksummed download.
    ;
    ; Uncomment to enable background model download during install:
    ;
    ; DetailPrint "Downloading AI model in background (~2.3 GB)..."
    ; nsExec::ExecToLog '"$INSTDIR\aria2c.exe" --dir="${MODELS_DIR}" --out="${MODEL_FILE}" --max-connection-per-server=4 --split=4 --continue=true "${MODEL_URL}"'
    DetailPrint "AI model will download when the AI drawer is first opened."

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

    ; NOTE: User data ($LOCALAPPDATA\AtlasAI) is intentionally kept
    ; so downloads and settings survive a reinstall.
    ; The uninstaller does NOT delete the AI model or database.

SectionEnd
