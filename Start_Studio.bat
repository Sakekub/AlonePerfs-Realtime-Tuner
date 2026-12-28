@echo off
cd /d "%~dp0"
py -3.12-32 desktop.py
if errorlevel 1 pause
