@echo off
setlocal
cd /d "%~dp0"
title AlonePerfs Realtime Tuner v0.1
if exist "dist\AlonePerfs_Realtime_Tuner.exe" (
  start "" "dist\AlonePerfs_Realtime_Tuner.exe"
  exit /b
)
where py >nul 2>&1
if errorlevel 1 goto fallback
py -3-32 -c "import struct,sys;sys.exit(0 if struct.calcsize('P')==4 and sys.version_info>=(3,10) else 1)" >nul 2>&1
if errorlevel 1 goto fallback
py -3-32 launcher.py
goto done
:fallback
where python >nul 2>&1
if errorlevel 1 goto nopy
python -c "import struct,sys;sys.exit(0 if struct.calcsize('P')==4 and sys.version_info>=(3,10) else 1)" >nul 2>&1
if errorlevel 1 goto nopy
python launcher.py
goto done
:nopy
echo 32-bit Python 3.10 or newer is required for the Tactrix J2534 DLL.
echo Install Windows x86 Python from python.org, including the py launcher.
echo For simulation without installation, open ui\index.html instead.
:done
pause
