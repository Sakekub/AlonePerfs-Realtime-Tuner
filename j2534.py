"""Read-only J2534 04.04 OBD-II client. Sends Mode 01 only; no memory writes."""
import ctypes as C
import os
import struct
import time
from dataclasses import dataclass
from pathlib import Path

CAN = 5
EXTENDED = 0x100
PASS_FILTER = 1
TIMEOUT = 0x09
EMPTY = 0x10

class Msg(C.Structure):
    _fields_ = [(name, C.c_uint32) for name in
                ("ProtocolID", "RxStatus", "TxFlags", "Timestamp", "DataSize", "ExtraDataIndex")] + [
                    ("Data", C.c_ubyte * 4128)]

assert C.sizeof(Msg) == 4152

@dataclass(frozen=True)
class Transport:
    label: str
    tx: int
    rx: int
    extended: bool

TRANSPORTS = {
    "can11": Transport("CAN 11-bit / physical", 0x7E0, 0x7E8, False),
    "can11f": Transport("CAN 11-bit / functional", 0x7DF, 0x7E8, False),
    "can29": Transport("CAN 29-bit / physical", 0x18DA10F1, 0x18DAF110, True),
}

def make_msg(data, flags):
    if len(data) > 4128:
        raise ValueError("Message too long")
    m = Msg()
    m.ProtocolID, m.TxFlags, m.DataSize = CAN, flags, len(data)
    m.Data[:len(data)] = data
    return m

def request_bytes(transport, pid):
    if pid not in PID_DEFS and pid != 0:
        raise ValueError("Only allowlisted Mode 01 PIDs are accepted")
    return struct.pack(">I", transport.tx) + bytes((2, 1, pid, 0, 0, 0, 0, 0))

def parse_reply(m, transport, pid, length):
    # Physical ECM reply only; ignore loopback, wrong addressing, ISO-TP multi-frame.
    if m.ProtocolID != CAN or m.RxStatus & 1 or m.DataSize < 7 or m.DataSize > 12:
        return None
    b = bytes(m.Data[:m.DataSize])
    if int.from_bytes(b[:4], "big") != transport.rx:
        return None
    if bool(m.RxStatus & EXTENDED) != transport.extended:
        return None
    size = b[4]
    if size >> 4 or size < 2 + length or size > 7 or len(b) < 5 + size:
        return None
    if b[5:7] != bytes((0x41, pid)):
        return None
    return b[7:7 + length]

def ab(b): return b[0] * 256 + b[1]
def pct(b): return b[0] * 100 / 255
def trim(b): return (b[0] - 128) * 100 / 128

# key, expected length, decoder
PID_DEFS = {
    0x0C: ("rpm", 2, lambda b: ab(b)/4),
    0x0B: ("map", 1, lambda b: b[0]),
    0x11: ("tps", 1, pct),
    0x0E: ("ign", 1, lambda b: b[0]/2-64),
    0x06: ("stft", 1, trim),
    0x07: ("ltft", 1, trim),
    0x05: ("ect", 1, lambda b: b[0]-40),
    0x0F: ("iat", 1, lambda b: b[0]-40),
    0x10: ("maf", 2, lambda b: ab(b)/100),
    0x0D: ("speed", 1, lambda b: b[0]),
    0x04: ("load", 1, pct),
    0x03: ("loop", 2, lambda b: {1:"OPEN", 2:"CLOSED", 4:"OPEN / LOAD", 8:"OPEN / FAULT", 16:"CLOSED / FAULT"}.get(b[0], "0x%02X"%b[0])),
}

def supported_pids(mask):
    if mask is None or len(mask) != 4:
        return list(PID_DEFS)
    bits = int.from_bytes(mask,"big")
    return [p for p in PID_DEFS if bits & (1 << (32-p)) or p == 0x0C]

def driver_path():
    if os.name != "nt":
        raise OSError("J2534 hardware connection requires Windows + 32-bit Python.")
    if C.sizeof(C.c_void_p) != 4:
        raise OSError("Install/run 32-bit Python (x86) to load op20pt32.dll.")
    import winreg
    paths = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\PassThruSupport.04.04", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_32KEY) as root:
            i = 0
            while True:
                try: key = winreg.EnumKey(root, i)
                except OSError: break
                i += 1
                try:
                    with winreg.OpenKey(root,key) as sub:
                        path = winreg.QueryValueEx(sub,"FunctionLibrary")[0]
                        try: name = winreg.QueryValueEx(sub,"Name")[0]
                        except OSError: name = key
                        if any(k in (key+" "+name+" "+str(path)).lower() for k in ("tactrix","openport","op20pt32")):
                            paths.append(os.path.expandvars(str(path)))
                except OSError: pass
    except OSError: pass
    w = Path(os.environ.get("WINDIR",r"C:\Windows"))
    paths.extend([str(w/"SysWOW64"/"op20pt32.dll"),str(w/"System32"/"op20pt32.dll")])
    for p in paths:
        p = Path(p)
        if p.is_absolute() and p.is_file():
            return str(p)
    raise OSError("Tactrix Openport 2.0 J2534 driver not found. Install the official driver first.")

class J2534:
    def __init__(self, transport):
        self.t = transport
        self.flags = EXTENDED if transport.extended else 0
        self.dev = C.c_uint32()
        self.ch = C.c_uint32()
        self.opened = self.connected = False
        self.path = driver_path()
        self.dll = C.WinDLL(self.path)
        U, P = C.c_uint32, C.POINTER(C.c_uint32)
        M = C.POINTER(Msg)
        for name, args in {
            "PassThruOpen": [C.c_void_p,P],
            "PassThruClose": [U],
            "PassThruConnect": [U,U,U,U,P],
            "PassThruDisconnect": [U],
            "PassThruStartMsgFilter": [U,U,M,M,M,P],
            "PassThruReadMsgs": [U,M,P,U],
            "PassThruWriteMsgs": [U,M,P,U],
            "PassThruGetLastError": [C.c_void_p],
        }.items():
            fn = getattr(self.dll,name)
            fn.argtypes,fn.restype = args,C.c_int32
        try:
            self.check("PassThruOpen",self.dll.PassThruOpen(None,C.byref(self.dev)))
            self.opened = True
            self.check("PassThruConnect",self.dll.PassThruConnect(self.dev,CAN,self.flags,500000,C.byref(self.ch)))
            self.connected = True
            mask = make_msg(b"\xff"*4,self.flags)
            pattern = make_msg(struct.pack(">I",transport.rx),self.flags)
            filter_id = U()
            self.check("PassThruStartMsgFilter",self.dll.PassThruStartMsgFilter(self.ch,PASS_FILTER,C.byref(mask),C.byref(pattern),None,C.byref(filter_id)))
        except Exception:
            self.close()
            raise

    def check(self,name,rc):
        if rc:
            error = C.create_string_buffer(256)
            try: self.dll.PassThruGetLastError(error)
            except Exception: pass
            raise OSError("%s rc=0x%02X %s"%(name,rc,error.value.decode("ascii","replace")))

    def close(self):
        try:
            if self.connected:
                try: self.dll.PassThruDisconnect(self.ch)
                finally: self.connected = False
        finally:
            if self.opened:
                try: self.dll.PassThruClose(self.dev)
                finally: self.opened = False

    def read_pid(self,pid,expected,timeout=.22):
        m = make_msg(request_bytes(self.t,pid),self.flags)
        count = C.c_uint32(1)
        self.check("PassThruWriteMsgs",self.dll.PassThruWriteMsgs(self.ch,C.byref(m),C.byref(count),100))
        if count.value != 1: raise OSError("CAN request not transmitted")
        until = time.monotonic()+timeout
        while time.monotonic()<until:
            rx = Msg(); count = C.c_uint32(1)
            ms=max(1,min(40,int((until-time.monotonic())*1000)))
            rc = self.dll.PassThruReadMsgs(self.ch,C.byref(rx),C.byref(count),ms)
            if rc not in (0,TIMEOUT,EMPTY): self.check("PassThruReadMsgs",rc)
            if count.value == 1 and rc in (0,TIMEOUT):
                result = parse_reply(rx,self.t,pid,expected)
                if result is not None: return result
            if rc == EMPTY: time.sleep(.005)
        return None
