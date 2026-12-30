Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"
!define PORTRAIT "$INSTDIR\_internal\assets\branding\DidisTuningSuite.ico"

; Use the bundled ICO explicitly. An existing shortcut can otherwise keep the
; previous EXE icon across silent updates. Notify only the changed shell item.
!macro AppLink link args
  CreateShortcut "${link}" "$INSTDIR\${EXE}" "${args}" "${PORTRAIT}" 0
  ${IfNot} ${Errors}
    System::Call 'shell32::SHChangeNotify(i 0x00002000, i 0x0005, w "${link}", p 0)'
  ${EndIf}
!macroend
!define APP "DidisTuningSuite"
!define EXE "AlonePerfs_Realtime_Tuner.exe"
!define ROOT ".."
!define REGKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\AlonePerfsRealtimeTuner"
Name "${APP} Desktop 0.7.26"
OutFile "${ROOT}\release\AlonePerfs_Realtime_Tuner_v0.7_Setup_x86.exe"
InstallDir "$LOCALAPPDATA\Programs\AlonePerfs\Realtime Tuner"
InstallDirRegKey HKCU "${REGKEY}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
VIProductVersion "0.7.26.0"
VIAddVersionKey "ProductName" "${APP}"
VIAddVersionKey "CompanyName" "AlonePerfs"
VIAddVersionKey "FileDescription" "DidisTuningSuite setup"
VIAddVersionKey "FileVersion" "0.7.26"
VIAddVersionKey "LegalCopyright" "AlonePerfs"

!define MUI_ICON "${ROOT}\assets\branding\DidisTuningSuite.ico"
!define MUI_UNICON "${ROOT}\assets\branding\DidisTuningSuite.ico"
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

Section "DidisTuningSuite (required)"
  SectionIn RO
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  Delete "$INSTDIR\_internal\ui\index.html"
  RMDir "$INSTDIR\_internal\ui"
  ; Settings is owned by the user, including during a silent update.
  File /r /x "Settings" "${ROOT}\dist\AlonePerfs_Realtime_Tuner\*"
  File "${ROOT}\installer\README_INSTALL_TH.txt"
  File "${ROOT}\README_TH.txt"
  Delete "$SMPROGRAMS\AlonePerfs Realtime Tuner\AlonePerfs Realtime Tuner.lnk"
  Delete "$SMPROGRAMS\AlonePerfs Realtime Tuner\Y330 RAM Bench Probe (Read Only).lnk"
  Delete "$SMPROGRAMS\AlonePerfs Realtime Tuner\RNA RB7 RAM Bench Probe (Read Only).lnk"
  Delete "$SMPROGRAMS\AlonePerfs Realtime Tuner\Uninstall.lnk"
  RMDir "$SMPROGRAMS\AlonePerfs Realtime Tuner"
  ; Keep the user's desktop shortcut choice during /S updates.
  ${If} ${FileExists} "$DESKTOP\DidisTuningSuite.lnk"
  ${OrIf} ${FileExists} "$DESKTOP\AlonePerfs Realtime Tuner.lnk"
    ClearErrors
    !insertmacro AppLink "$DESKTOP\DidisTuningSuite.lnk" ""
    ${IfNot} ${Errors}
      Delete "$DESKTOP\AlonePerfs Realtime Tuner.lnk"
    ${EndIf}
  ${EndIf}
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\DidisTuningSuite"
  ClearErrors
  !insertmacro AppLink "$SMPROGRAMS\DidisTuningSuite\DidisTuningSuite.lnk" ""
  Delete "$SMPROGRAMS\DidisTuningSuite\Y330 RAM Bench Probe (Read Only).lnk"
  ClearErrors
  !insertmacro AppLink "$SMPROGRAMS\DidisTuningSuite\RNA RB7 RAM Bench Probe (Read Only).lnk" "--bench-probe"
  CreateShortcut "$SMPROGRAMS\DidisTuningSuite\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${REGKEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${REGKEY}" "DisplayVersion" "0.7.26"
  WriteRegStr HKCU "${REGKEY}" "Publisher" "AlonePerfs"
  WriteRegStr HKCU "${REGKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REGKEY}" "DisplayIcon" "${PORTRAIT}"
  WriteRegStr HKCU "${REGKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${REGKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${REGKEY}" "NoRepair" 1
SectionEnd

Section /o "Desktop shortcut"
  SetShellVarContext current
  ClearErrors
  !insertmacro AppLink "$DESKTOP\DidisTuningSuite.lnk" ""
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  Delete "$DESKTOP\DidisTuningSuite.lnk"
  Delete "$SMPROGRAMS\DidisTuningSuite\DidisTuningSuite.lnk"
  Delete "$SMPROGRAMS\DidisTuningSuite\Y330 RAM Bench Probe (Read Only).lnk"
  Delete "$SMPROGRAMS\DidisTuningSuite\RNA RB7 RAM Bench Probe (Read Only).lnk"
  Delete "$SMPROGRAMS\DidisTuningSuite\Uninstall.lnk"
  RMDir "$SMPROGRAMS\DidisTuningSuite"
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\AlonePerfs_UpdateHelper.exe"
  Delete "$INSTDIR\README_INSTALL_TH.txt"
  Delete "$INSTDIR\README_TH.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir /r "$INSTDIR\_internal"
  DeleteRegKey HKCU "${REGKEY}"
  ; Non-recursive, so Settings survives uninstall/reinstall in the same location.
  RMDir "$INSTDIR"
SectionEnd
