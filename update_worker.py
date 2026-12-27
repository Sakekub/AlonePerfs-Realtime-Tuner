"""Standalone helper: waits for tuner exit, verifies again, installs silently, restarts."""
import argparse, ctypes, json, os, subprocess, sys
from pathlib import Path
import hashlib, re

def wait_parent(pid):
    if os.name!="nt":raise RuntimeError("Windows required.")
    from ctypes import wintypes as W
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD];k.OpenProcess.restype=W.HANDLE
    k.WaitForSingleObject.argtypes=[W.HANDLE,W.DWORD];k.WaitForSingleObject.restype=W.DWORD
    k.CloseHandle.argtypes=[W.HANDLE]
    h=k.OpenProcess(0x00100000,False,pid)
    if not h:
        # ERROR_INVALID_PARAMETER: process already exited.
        if ctypes.get_last_error()==87:return
        raise RuntimeError("Could not verify tuner has closed.")
    try:
        if k.WaitForSingleObject(h,60000)!=0:raise RuntimeError("Tuner is still running. Update cancelled.")
    finally:k.CloseHandle(h)

def validate(installer,sha,appdir):
    if not re.fullmatch(r"[0-9a-f]{64}",sha) or not re.fullmatch(r"AlonePerfs_Realtime_Tuner_v\d+\.\d+_Setup_x86\.exe",installer.name):
        raise ValueError("Unexpected installer.")
    if not (appdir/"AlonePerfs_Realtime_Tuner.exe").is_file() or not (appdir/"Uninstall.exe").is_file():
        raise ValueError("Existing tuner installation not found.")
    with installer.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=sha:raise ValueError("Update verification failed.")

def apply(installer,sha,appdir,parent,relaunch=True):
    wait_parent(parent);validate(installer,sha,appdir)
    # NSIS /D must be last, unquoted, and may contain spaces; no command shell.
    command=f'"{installer}" /S /D={appdir}'
    ctypes.windll.kernel32.SetDllDirectoryW(None)
    rc=subprocess.run(command,executable=str(installer),timeout=240).returncode
    if rc or not (appdir/"AlonePerfs_Realtime_Tuner.exe").is_file():raise RuntimeError(f"Installer failed (exit {rc}).")
    if relaunch:subprocess.Popen([str(appdir/"AlonePerfs_Realtime_Tuner.exe")],cwd=appdir,env={**os.environ,"PYINSTALLER_RESET_ENVIRONMENT":"1"})

def main():
    p=argparse.ArgumentParser();p.add_argument("--parent",type=int,required=True)
    p.add_argument("--installer",type=Path,required=True);p.add_argument("--sha256",required=True)
    p.add_argument("--appdir",type=Path,required=True);p.add_argument("--no-relaunch",action="store_true")
    a=p.parse_args();status=a.installer.parent/"update-result.json"
    try:
        apply(a.installer.resolve(),a.sha256,a.appdir.resolve(),a.parent,not a.no_relaunch)
        status.write_text(json.dumps({"ok":True}),encoding="utf-8");return 0
    except Exception as e:
        try:status.write_text(json.dumps({"ok":False,"error":str(e)}),encoding="utf-8")
        except OSError:pass
        if not a.no_relaunch and os.name=="nt":
            ctypes.windll.user32.MessageBoxW(None,f"Update failed. Your installer is still available.\n{e}","AlonePerfs Update",0x10)
        return 1
if __name__=="__main__":raise SystemExit(main())
