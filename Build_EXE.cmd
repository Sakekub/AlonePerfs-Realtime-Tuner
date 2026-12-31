@echo off
setlocal
cd /d "%~dp0"
title Build AlonePerfs Realtime Tuner x86
py -3-32 -c "import struct,sys;sys.exit(0 if struct.calcsize('P')==4 and sys.version_info>=(3,10) else 1)" >nul 2>&1
if errorlevel 1 (
 echo Install Windows 32-bit Python 3.10 or newer, with py launcher.
 pause
 exit /b 1
)
py -3-32 -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
 echo Optional EXE builder PyInstaller is not installed.
 echo To install it yourself: py -3-32 -m pip install pyinstaller
 echo Then run Build_EXE.cmd again.
 pause
 exit /b 1
)
py -3-32 -m PyInstaller --noconfirm --clean --onedir --windowed --name AlonePerfs_Realtime_Tuner --icon assets/branding/DidisTuningSuite.ico --add-data "assets/branding;assets/branding" --add-data "assets/fonts;assets/fonts" --add-data "assets/catalog/7d51b18c4e9a2f60.rsc;assets/catalog" --add-data "assets/catalog/21ad9f0c75e84b32.rsc;assets/catalog" desktop.py
if errorlevel 1 (
 echo Build failed. See messages above.
 pause
 exit /b 1
)
py -3-32 -m PyInstaller --noconfirm --clean --onefile --windowed --name AlonePerfs_UpdateHelper update_worker.py
if errorlevel 1 exit /b 1
copy /y "dist\AlonePerfs_UpdateHelper.exe" "dist\AlonePerfs_Realtime_Tuner\AlonePerfs_UpdateHelper.exe"
if errorlevel 1 exit /b 1
echo EXE built: dist\AlonePerfs_Realtime_Tuner\AlonePerfs_Realtime_Tuner.exe
pause
