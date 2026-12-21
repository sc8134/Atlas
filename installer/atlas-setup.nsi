; Atlas AI Installer
; Installs atlas-service.exe, creates shortcuts, and silently
; downloads the Phi-4 Mini AI model in the background after install.
;
; Build with:  makensis installer\atlas-setup.nsi
; Output:      installer\Atlas-Setup.exe

Unicode True

!define APP_NAME      "Atlas AI"
!define APP_VERSION   "0.7.0"
!define APP_PUBLISHER "Atlas AI"
!define APP_EXE       "atlas-service.exe"
!define APP_DIR       "$PROGRAMFILES64\Atlas AI"
!define DATA_DIR      "$LOCALAPPDATA\AtlasAI"
!define MODELS_DIR    "$LOCALAPPDATA\AtlasAI\models"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\AtlasAI"

; Model download details
!define MODEL_URL     "https://huggingface.co/bartowski/Phi-4-mini-instruct-GGUF/resolve/main/Phi-4-mini-instruct-Q4_K_M.gguf"
!define MODEL_FILE    "phi-4-mini-q4_k_m.gguf"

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
!define MUI_WELCOMEPAGE_TITLE "Welcome to Atlas AI ${APP_VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Atlas AI is your intelligent download manager.$\r$\n$\r$\nThis setup will install Atlas AI on your computer.$\r$\n$\r$\nThe AI model (2.3 GB) will download silently in the background after installation so Atlas starts immediately.$\r$\n$\r$\nClick Next to continue."
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Launch Atlas AI now"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_TEXT "Atlas AI has been installed.$\r$\n$\r$\nThe AI assistant model will finish downloading in the background when you first launch Atlas. Everything else works immediately."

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

    SetOutPath "$INSTDIR"
    SetOverwrite on

    ; Copy the main executable
    File "..\dist\${APP_EXE}"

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

    ; ---- Silent background model download ----
    ; Write a helper script that downloads the AI model, then fire and forget.
    ; The user sees nothing. Atlas loads the model automatically once ready.
    ${If} ${FileExists} "${MODELS_DIR}\${MODEL_FILE}"
        DetailPrint "AI model already present, skipping download."
    ${Else}
        DetailPrint "Scheduling AI model download in background..."
        ; Write the downloader script
        FileOpen $0 "${DATA_DIR}\download_model.ps1" w
        FileWrite $0 "$$url  = '${MODEL_URL}'$\r$\n"
        FileWrite $0 "$$dest = '${MODELS_DIR}\${MODEL_FILE}'$\r$\n"
        FileWrite $0 "$$tmp  = '${MODELS_DIR}\${MODEL_FILE}.part'$\r$\n"
        FileWrite $0 "try {$\r$\n"
        FileWrite $0 "  New-Item -ItemType Directory -Force -Path '${MODELS_DIR}' | Out-Null$\r$\n"
        FileWrite $0 "  if (-not (Test-Path $$dest)) {$\r$\n"
        FileWrite $0 "    Invoke-WebRequest -Uri $$url -OutFile $$tmp -UseBasicParsing$\r$\n"
        FileWrite $0 "    Move-Item -Path $$tmp -Destination $$dest -Force$\r$\n"
        FileWrite $0 "  }$\r$\n"
        FileWrite $0 "} catch { exit 0 }$\r$\n"
        FileClose $0
        ; Launch it fire-and-forget -- installer does not wait for the download
        ExecShell "" "powershell" '-WindowStyle Hidden -NonInteractive -ExecutionPolicy Bypass -File "${DATA_DIR}\download_model.ps1"' SW_HIDE
    ${EndIf}

SectionEnd

; ============================================================
; Uninstaller
; ============================================================

Section "Uninstall"

    ; Stop running process
    nsExec::ExecToLog 'taskkill /F /IM "${APP_EXE}" /T'

    ; Remove files
    Delete "$INSTDIR\${APP_EXE}"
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
