"""Protect the local application resource key for this Windows account."""
import ctypes as c
from ctypes import wintypes as w
import os,sys
from pathlib import Path
from tempfile import NamedTemporaryFile

CONTEXT=b"DidisTuningSuite/LocalResources/v1"
UI_FORBIDDEN=1


class Blob(c.Structure):
    _fields_=[("cbData",w.DWORD),("pbData",c.POINTER(c.c_ubyte))]


def _blob(data):
    return Blob(len(data),(c.c_ubyte*len(data)).from_buffer_copy(data))


def dpapi(data,*,decrypt):
    if sys.platform!="win32":raise ValueError("Protected BIN access requires Windows.")
    api=c.WinDLL("crypt32.dll",use_last_error=True)
    free=c.WinDLL("kernel32.dll",use_last_error=True).LocalFree
    free.argtypes=[c.c_void_p]
    free.restype=c.c_void_p
    fn=api.CryptUnprotectData if decrypt else api.CryptProtectData
    ptr=c.POINTER(Blob)
    fn.argtypes=[ptr,c.POINTER(w.LPWSTR) if decrypt else w.LPCWSTR,ptr,c.c_void_p,c.c_void_p,w.DWORD,ptr]
    fn.restype=w.BOOL
    src,entropy,dst=_blob(data),_blob(CONTEXT),Blob()
    try:
        if not fn(c.byref(src),None,c.byref(entropy),None,None,UI_FORBIDDEN,c.byref(dst)):
            raise OSError(c.get_last_error(),"Windows could not access the protected credential.")
        if not 0<dst.cbData<=16384 or not dst.pbData:raise ValueError("Invalid Windows credential.")
        return c.string_at(dst.pbData,dst.cbData)
    finally:
        c.memset(src.pbData,0,src.cbData)
        if dst.pbData:
            if decrypt:c.memset(dst.pbData,0,dst.cbData)
            free(dst.pbData)


def save_blob(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with NamedTemporaryFile(dir=path.parent,delete=False) as f:
            tmp=Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)
