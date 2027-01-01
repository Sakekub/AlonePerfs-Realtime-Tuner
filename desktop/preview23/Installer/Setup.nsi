Target amd64-unicode
!include MUI2.nsh
!include LogicLib.nsh
!include WordFunc.nsh
!include generated.nsh
!define PRODUCT "DidisTuningSuite 2"
!define ROOT "$LOCALAPPDATA\Programs\AlonePerfs\DidisTuningSuite 2"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\DidisTuningSuite2"
!define APP "$INSTDIR\app\DidisTuningSuite.exe"
Name "DidisTuningSuite ${VER}"
Caption "DidisTuningSuite Setup"
OutFile "${EXE}"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\AlonePerfs\DidisTuningSuite 2"
SetCompressor zlib
CRCCheck force
VIProductVersion "${NUM}"
VIAddVersionKey "ProductName" "DidisTuningSuite"
VIAddVersionKey "CompanyName" "AlonePerfs"
VIAddVersionKey "FileDescription" "DidisTuningSuite 2 Setup"
VIAddVersionKey "FileVersion" "${VER}"
VIAddVersionKey "ProductVersion" "${VER}"
VIAddVersionKey "LegalCopyright" "AlonePerfs"
!define MUI_ICON "Didis.ico"
!define MUI_UNICON "Didis.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "Wizard.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "Wizard.bmp"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "DidisTuningSuite 2$\r$\nWindows x64"
!define MUI_WELCOMEPAGE_TEXT "Version ${VER}$\r$\n$\r$\nSetup installs the desktop app for your Windows account. Your Garage, settings and version 1 installation are kept separately.$\r$\n$\r$\nPlease save your work and disconnect the ECU before continuing."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "${APP}"
!define MUI_FINISHPAGE_RUN_TEXT "Open DidisTuningSuite"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

!macro CheckRunning
 StrCpy $1 0
 checkapp:
 System::Call 'kernel32::OpenMutexW(i 0x00100000, i 0, w "Local\DidisTuningSuite.V2.Running") p.r0'
 StrCmp $0 0 appclosed
 System::Call 'kernel32::CloseHandle(p r0)'
 IntOp $1 $1 + 1
 Sleep 250
 IntCmp $1 24 retryapp checkapp retryapp
 retryapp:
 MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Close DidisTuningSuite 2 first. Save your work and disconnect the ECU, then select Retry." /SD IDCANCEL IDRETRY checkapp
 Abort
 appclosed:
!macroend

!macro InitSetup
 SetShellVarContext current
 SetRegView 64
 StrCpy $INSTDIR "${ROOT}"
 System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Local\DidisTuningSuite.V2.Setup") p.r0 ?e'
 Pop $1
 StrCmp $1 183 0 +3
 MessageBox MB_ICONEXCLAMATION "Another Setup is already running." /SD IDOK
 Abort
 !insertmacro CheckRunning
!macroend

Function .onInit
 !insertmacro InitSetup
 ReadRegStr $0 HKCU "${KEY}" "BuildNumber"
 StrCmp $0 "" ok
 ${VersionCompare} "$0" "${NUM}" $1
 StrCmp $1 1 0 ok
 MessageBox MB_ICONEXCLAMATION "A newer version is already installed." /SD IDOK
 Abort
 ok:
FunctionEnd
Function un.onInit
 !insertmacro InitSetup
FunctionEnd

Section "DidisTuningSuite 2  (required)" CoreFiles
 SectionIn RO
 !insertmacro CheckRunning
 CreateDirectory "$INSTDIR"
 SetOutPath "$INSTDIR"
 !insertmacro CleanOwned "$INSTDIR\incoming"
 IfFileExists "$INSTDIR\incoming\*.*" blocked
 ClearErrors
 SetOutPath "$INSTDIR\incoming"
 File /r "payload\*"
 IfErrors failed
 WriteUninstaller "$INSTDIR\incoming\Uninstall.exe"
 IfErrors failed
 SetOutPath "$INSTDIR"
 IfFileExists "$INSTDIR\incoming\DidisTuningSuite.exe" 0 failed
 IfFileExists "$INSTDIR\incoming\Core.dll" 0 failed
 IfFileExists "$INSTDIR\app\*.*" 0 promote
 IfFileExists "$INSTDIR\app\DidisTuningSuite.exe" 0 blocked
 !insertmacro CleanOwned "$INSTDIR\previous"
 IfFileExists "$INSTDIR\previous\*.*" blocked
 ClearErrors
 Rename "$INSTDIR\app" "$INSTDIR\previous"
 IfErrors blocked
 promote:
 ClearErrors
 Rename "$INSTDIR\incoming" "$INSTDIR\app"
 IfErrors rollback
 SetOutPath "$INSTDIR\app"
 CreateShortcut "$SMPROGRAMS\DidisTuningSuite 2.lnk" "${APP}" "" "${APP}" 0
 WriteRegStr HKCU "${KEY}" "DisplayName" "DidisTuningSuite 2 (x64)"
 WriteRegStr HKCU "${KEY}" "DisplayIcon" "${APP}"
 WriteRegStr HKCU "${KEY}" "Publisher" "AlonePerfs"
 WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VER}"
 WriteRegStr HKCU "${KEY}" "BuildNumber" "${NUM}"
 WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR\app"
 WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\app\Uninstall.exe"'
 WriteRegDWORD HKCU "${KEY}" "NoModify" 1
 WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
 Goto finished
 rollback:
 IfFileExists "$INSTDIR\previous\DidisTuningSuite.exe" 0 failed
 Rename "$INSTDIR\previous" "$INSTDIR\app"
 failed:
 MessageBox MB_ICONSTOP "Could not complete the installation. Check free space and retry." /SD IDOK
 Abort
 blocked:
 MessageBox MB_ICONSTOP "Close the app and check for locked or personal files in the installation folders. Setup did not replace the active version." /SD IDOK
 Abort
 finished:
SectionEnd

Section "Desktop shortcut"
 CreateShortcut "$DESKTOP\DidisTuningSuite 2.lnk" "${APP}" "" "${APP}" 0
SectionEnd

Section "Uninstall"
 !insertmacro CheckRunning
 SetOutPath "$TEMP"
 !insertmacro CleanOwned "$INSTDIR\app"
 !insertmacro CleanOwned "$INSTDIR\previous"
 !insertmacro CleanOwned "$INSTDIR\incoming"
 Delete "$DESKTOP\DidisTuningSuite 2.lnk"
 Delete "$SMPROGRAMS\DidisTuningSuite 2.lnk"
 DeleteRegKey HKCU "${KEY}"
 RMDir "$INSTDIR"
SectionEnd
