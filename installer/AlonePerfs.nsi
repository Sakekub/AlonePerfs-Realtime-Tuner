Unicode true
!include "MUI2.nsh"
!define APP "AlonePerfs Realtime Tuner"
!define EXE "AlonePerfs_Realtime_Tuner.exe"
!define ROOT ".."
!define REGKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\AlonePerfsRealtimeTuner"
Name "${APP} Desktop 0.5"
OutFile "${ROOT}\release\AlonePerfs_Realtime_Tuner_v0.5_Setup_x86.exe"
InstallDir "$LOCALAPPDATA\Programs\AlonePerfs\Realtime Tuner"
InstallDirRegKey HKCU "${REGKEY}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
VIProductVersion "0.5.1.0"
VIAddVersionKey "ProductName" "${APP}"
VIAddVersionKey "CompanyName" "AlonePerfs"
VIAddVersionKey "FileDescription" "AlonePerfs Realtime Tuner setup"
VIAddVersionKey "FileVersion" "0.5.1"
VIAddVersionKey "LegalCopyright" "AlonePerfs"

!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  SetShellVarContext current
FunctionEnd

Section "AlonePerfs Realtime Tuner (required)"
  SectionIn RO
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  Delete "$INSTDIR\_internal\ui\index.html"
  RMDir "$INSTDIR\_internal\ui"
  File /r "${ROOT}\dist\AlonePerfs_Realtime_Tuner\*"
  File "${ROOT}\installer\README_INSTALL_TH.txt"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\AlonePerfs Realtime Tuner"
  CreateShortcut "$SMPROGRAMS\AlonePerfs Realtime Tuner\AlonePerfs Realtime Tuner.lnk" "$INSTDIR\${EXE}"
  Delete "$SMPROGRAMS\AlonePerfs Realtime Tuner\Y330 RAM Bench Probe (Read Only).lnk"
  CreateShortcut "$SMPROGRAMS\AlonePerfs Realtime Tuner\RNA RB7 RAM Bench Probe (Read Only).lnk" "$INSTDIR\${EXE}" "--bench-probe"
  CreateShortcut "$SMPROGRAMS\AlonePerfs Realtime Tuner\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${REGKEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${REGKEY}" "DisplayVersion" "0.5.1"
  WriteRegStr HKCU "${REGKEY}" "Publisher" "AlonePerfs"
  WriteRegStr HKCU "${REGKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REGKEY}" "DisplayIcon" "$INSTDIR\${EXE}"
  WriteRegStr HKCU "${REGKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${REGKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${REGKEY}" "NoRepair" 1
SectionEnd

Section /o "Desktop shortcut"
  SetShellVarContext current
  CreateShortcut "$DESKTOP\AlonePerfs Realtime Tuner.lnk" "$INSTDIR\${EXE}"
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  Delete "$DESKTOP\AlonePerfs Realtime Tuner.lnk"
  Delete "$SMPROGRAMS\AlonePerfs Realtime Tuner\AlonePerfs Realtime Tuner.lnk"
  Delete "$SMPROGRAMS\AlonePerfs Realtime Tuner\Y330 RAM Bench Probe (Read Only).lnk"
  Delete "$SMPROGRAMS\AlonePerfs Realtime Tuner\RNA RB7 RAM Bench Probe (Read Only).lnk"
  Delete "$SMPROGRAMS\AlonePerfs Realtime Tuner\Uninstall.lnk"
  RMDir "$SMPROGRAMS\AlonePerfs Realtime Tuner"
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\AlonePerfs_UpdateHelper.exe"
  Delete "$INSTDIR\README_INSTALL_TH.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir /r "$INSTDIR\_internal"
  DeleteRegKey HKCU "${REGKEY}"
  RMDir "$INSTDIR"
SectionEnd
