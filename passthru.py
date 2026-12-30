"""Machine-registered J2534 04.04 x86 drivers. Settings only contain a family."""
import ctypes as C
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

LABELS = {"auto": "Auto", "sm2": "Scanmatik SM2 / SM2 Pro USB",
          "openport": "Tactrix Openport 2.0"}
REGISTRY = r"SOFTWARE\PassThruSupport.04.04"
_choice = None

@dataclass(frozen=True)
class Driver:
    family: str
    name: str
    path: str
    usb: bool = False

def preference_file():
    import appearance
    return appearance.program_directory() / "Settings" / "J2534.json"

def selection():
    global _choice
    if _choice is None:
        try:
            value=json.loads(preference_file().read_text(encoding="utf-8-sig"))["adapter"]
            _choice=value if isinstance(value,str) and value in LABELS else "auto"
        except (OSError,ValueError,KeyError,TypeError,RecursionError):
            _choice="auto"
    return _choice

def remember(value):
    global _choice
    if value not in LABELS:
        raise ValueError("Unknown J2534 adapter")
    import appearance
    appearance._replace(preference_file(),json.dumps({"adapter":value}).encode("ascii"))
    _choice=value

def identify(key,name,path):
    # Do not load a wireless profile or SM3 just because the vendor matches.
    file=PureWindowsPath(path)
    if (not file.is_absolute() or len(file.drive)!=2 or file.suffix.lower()!=".dll"
            or ".." in file.parts or ":" in str(file)[2:]):
        return None
    tag=(key+" "+name).casefold()
    dll=file.name.casefold()
    if re.search(r"bluetooth|wi[\s-]?fi|\bbt\d*\b|wireless|sm[\s_-]*3",tag):
        return None
    if (re.search(r"(?<![a-z0-9])sm[\s_-]*2(?!\d)|scanmatik[\s_-]*2(?!\d)",tag)
            or (dll=="smj2534.dll" and "scanmatik" in tag)):
        return Driver("sm2",name or key,path,"usb" in tag)
    if "tactrix" in tag or "openport" in tag or dll=="op20pt32.dll":
        return Driver("openport",name or key,path)
    return None

def registered(reg):
    access=reg.KEY_READ | reg.KEY_WOW64_32KEY
    try:
        root=reg.OpenKey(reg.HKEY_LOCAL_MACHINE,REGISTRY,0,access)
    except FileNotFoundError:
        return
    with root:
        i=0
        while True:
            try:
                key=reg.EnumKey(root,i)
            except OSError as exc:
                if getattr(exc,"winerror",None)!=259: raise
                break
            i+=1
            try:
                with reg.OpenKey(root,key,0,access) as sub:
                    path=reg.QueryValueEx(sub,"FunctionLibrary")[0]
                    if not isinstance(path,str): continue
                    try: name=reg.QueryValueEx(sub,"Name")[0]
                    except OSError: name=key
                    item=identify(key,str(name),os.path.expandvars(path.strip().strip('"')))
                    if item: yield item
            except OSError:
                continue

def x86_file(path):
    try:
        with open(path,"rb") as stream:
            if stream.read(2)!=b"MZ": return False
            stream.seek(60)
            start=int.from_bytes(stream.read(4),"little")
            stream.seek(start)
            return stream.read(6)==b"PE\x00\x00\x4c\x01"
    except (OSError,ValueError,OverflowError):
        return False

def installed():
    if os.name!="nt" or C.sizeof(C.c_void_p)!=4:
        raise OSError("Use the Windows x86 edition and 32-bit J2534 drivers.")
    import winreg
    entries=list(registered(winreg))
    system=Path(os.environ.get("WINDIR",r"C:\Windows"))
    for sub in ("SysWOW64","System32"):
        path=system/sub/"op20pt32.dll"
        if path.is_absolute() and path.is_file():
            entries.append(Driver("openport",LABELS["openport"],str(path)))
    entries.sort(key=lambda d:(not d.usb,d.name.casefold(),d.path.casefold()))
    return entries

def resolve(mode=None,entries=None):
    if mode is None:mode=selection()
    if mode not in LABELS:raise ValueError("Unknown J2534 adapter")
    if entries is None:entries=installed()
    families=("openport","sm2") if mode=="auto" else (mode,)
    for family in families:
        for item in entries:
            if item.family==family and x86_file(item.path):
                return item
    label=LABELS[mode] if mode!="auto" else "SM2 USB or Openport"
    raise OSError(f"{label} driver unavailable. Install the 32-bit J2534 04.04 driver. See ECU > J2534 adapter.")

def driver_path():
    return resolve().path

def driver_label():
    try:
        return {"openport":"Openport 2.0","sm2":"SM2 USB"}[resolve().family]
    except OSError:
        return {"openport":"Openport 2.0","sm2":"SM2 USB","auto":"J2534"}[selection()]

def load_library(path):
    try:
        return C.WinDLL(path)
    except OSError as exc:
        raise OSError(f"Cannot load {PureWindowsPath(path).name}. Check the vendor x86 J2534 installation. {exc}") from exc
