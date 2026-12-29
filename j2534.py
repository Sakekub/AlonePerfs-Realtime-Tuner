"""Read-only J2534 04.04 diagnostic client. Allowlisted Mode 01, CALID and Honda Mode 22."""
import ctypes as C
import os
import struct
import time
from dataclasses import dataclass
from pathlib import Path
from honda_scan import parse_calids,parse_software_id,HONDA_PATHS,PATH_LABELS
from can_parameters import STANDARD, HONDA, BITMAPS, profile_list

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
    **{key:Transport(PATH_LABELS[key],tx,rx,True) for key,(tx,rx,_,_) in HONDA_PATHS.items()},
}

def make_msg(data, flags):
    if len(data) > 4128:
        raise ValueError("Message too long")
    m = Msg()
    m.ProtocolID, m.TxFlags, m.DataSize = CAN, flags, len(data)
    m.Data[:len(data)] = data
    return m

def request_bytes(transport, pid):
    if pid not in STANDARD and pid not in BITMAPS:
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

# Compatibility interface for existing scripts and callers.
PID_DEFS={pid:(q.fields[0].key,q.length,q.fields[0].decode) for pid,q in STANDARD.items()}
def supported_pids(mask):
    if mask is None or len(mask)!=4:return [0x0C]
    bits=int.from_bytes(mask,"big")
    return [p for p in PID_DEFS if p<=32 and (bits&(1<<(32-p)) or p==0x0C)]

def frame_data(m,transport):
    if m.ProtocolID!=CAN or m.RxStatus&1 or not 5<=m.DataSize<=12:return None
    b=bytes(m.Data[:m.DataSize])
    if int.from_bytes(b[:4],"big")!=transport.rx or bool(m.RxStatus&EXTENDED)!=transport.extended:return None
    return b[4:]

class IsoTpResponse:
    """Bounded classic CAN reassembly for one expected positive response.
    Returns (payload,flow_control_needed); malformed streams cannot return partial data.
    """
    def __init__(self,prefix,max_length=4095):
        self.prefix=bytes(prefix);self.max_length=max_length;self.buf=bytearray();self.total=0;self.seq=1;self.bad=False
    def feed(self,b):
        if not b or self.bad:return None,False
        kind=b[0]>>4
        if kind==0:
            if self.total:return None,False
            n=b[0]&15
            if not 1<=n<=7 or len(b)<1+n:return None,False
            val=bytes(b[1:1+n])
            return (val if val.startswith(self.prefix) else None),False
        if kind==1:
            if self.total or len(b)!=8:return None,False
            n=(b[0]&15)*256+b[1]
            if not 7<n<=self.max_length or not b[2:].startswith(self.prefix):return None,False
            self.total=n;self.buf.extend(b[2:]);return None,True
        if kind==2 and self.total:
            remain=self.total-len(self.buf)
            if b[0]&15!=self.seq or len(b)<min(remain,7)+1:
                self.bad=True;return None,False
            self.buf.extend(b[1:]);self.seq=(self.seq+1)&15
            if len(self.buf)>=self.total:return bytes(self.buf[:self.total]),False
        return None,False

def honda_transport(module):
    if module not in {q.module for qs in HONDA.values() for q in qs}:raise ValueError("Unknown Honda reference module")
    return Transport(f"Honda DA{module:02X}",0x18DA00F1|(module<<8),0x18DAF100|module,True)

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
        self.advertised=set();self.honda_queries={};self.filters=set()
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
            self.add_filter(transport)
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
        errors=[]
        if self.connected:
            try:self.check("PassThruDisconnect", self.dll.PassThruDisconnect(self.ch))
            except Exception as e:errors.append(str(e))
            finally:self.connected=False
        if self.opened:
            try:self.check("PassThruClose", self.dll.PassThruClose(self.dev))
            except Exception as e:errors.append(str(e))
            finally:self.opened=False
        if errors:raise OSError("J2534 CLOSE FAILED: "+" / ".join(errors))

    def add_filter(self,t):
        identity=(t.rx,t.extended)
        if identity in self.filters:return
        flags=EXTENDED if t.extended else 0
        mask=make_msg(b"\xff"*4,flags);pattern=make_msg(struct.pack(">I",t.rx),flags);filter_id=C.c_uint32()
        self.check("PassThruStartMsgFilter",self.dll.PassThruStartMsgFilter(self.ch,PASS_FILTER,C.byref(mask),C.byref(pattern),None,C.byref(filter_id)))
        self.filters.add(identity)

    def select_ecm(self,route):
        # Reuse one channel and exact receive filters. frame_data also verifies
        # the current responder so delayed replies from other IDs are ignored.
        if not self.t.extended or route not in HONDA_PATHS:
            raise ValueError("Unsupported Honda ECM path")
        target=TRANSPORTS[route]
        self.add_filter(target)
        self.t=target

    def set_advertised(self,pids):
        self.advertised={p for p in pids if type(p) is int and p in STANDARD}

    def configure_honda(self,profiles):
        self.honda_queries={}
        if profiles and not self.t.extended:
            raise ValueError("Honda candidate profiles require the CAN 29-bit connection.")
        for profile in profile_list(profiles):
            for q in HONDA[profile]:
                self.add_filter(honda_transport(q.module));self.honda_queries[(q.module,q.code)]=q

    def _send(self,t,can_id,payload):
        m=make_msg(struct.pack(">I",can_id)+bytes(payload),EXTENDED if t.extended else 0)
        count=C.c_uint32(1)
        self.check("PassThruWriteMsgs",self.dll.PassThruWriteMsgs(self.ch,C.byref(m),C.byref(count),100))
        if count.value!=1:raise OSError("CAN frame not transmitted")

    def _exchange(self,t,request,prefix,timeout):
        # Request must be a single-frame Mode 01, Mode 09 or allowlisted Mode 22.
        self._send(t,t.tx,bytes((len(request),))+request+b"\x00"*(7-len(request)))
        until=time.monotonic()+timeout;decoder=IsoTpResponse(prefix)
        while time.monotonic()<until:
            rx=Msg();count=C.c_uint32(1)
            ms=max(1,min(20,int((until-time.monotonic())*1000)))
            rc=self.dll.PassThruReadMsgs(self.ch,C.byref(rx),C.byref(count),ms)
            if rc not in (0,TIMEOUT,EMPTY):self.check("PassThruReadMsgs",rc)
            if count.value==1 and rc in (0,TIMEOUT):
                frame=frame_data(rx,t)
                if frame:
                    if frame[0]>>4==0 and len(frame)>=4 and frame[1:3]==bytes((0x7F,request[0])):
                        if frame[3]!=0x78:return None
                    payload,flow=decoder.feed(frame)
                    if flow:
                        # Functional 7DF request, physical ECM 7E8 answer -> physical 7E0 FC.
                        tx=0x7E0 if t.tx==0x7DF else t.tx
                        self._send(t,tx,b"\x30\x00\x00\x00\x00\x00\x00\x00")
                    if decoder.bad:return None
                    if payload is not None:return payload[len(prefix):]
            if rc==EMPTY:time.sleep(.002)
        return None

    def read_pid(self,pid,expected,timeout=.22):
        request_bytes(self.t,pid)  # preserve allowlist; bitmap queries allowed
        b=self._exchange(self.t,bytes((1,pid)),bytes((0x41,pid)),timeout)
        if pid==0x0C and b is not None and len(b)!=2:return None
        return b[:expected] if b is not None and len(b)>=expected else None

    def read_calids(self,stop):
        self.calid_error=""
        if stop():return ()
        mask=self._exchange(self.t,b"\x09\x00",b"\x49\x00",.25)
        if not mask or len(mask)!=4 or not mask[0]&0x10 or stop():return ()
        data=self._exchange(self.t,b"\x09\x04",b"\x49\x04",.55)
        ids=parse_calids(data)
        if data is not None and not ids:self.calid_error="Invalid CALID response"
        return ids

    def read_software_id(self,stop):
        """One application ID on the selected physical ECM. No session changes."""
        if stop() or self.t not in (TRANSPORTS["can11"],*(TRANSPORTS[k] for k in HONDA_PATHS)):
            return "",""
        data=self._exchange(self.t,b"\x22\xf1\x81",b"\x62\xf1\x81",.55)
        if data is None or stop():return "",""
        number=parse_software_id(data)
        return number,("" if number else "Unrecognized F181 response")

    def read_advertised(self,pid,timeout=.18):
        if pid not in STANDARD or pid not in self.advertised:raise ValueError("PID not advertised by this ECM")
        return self._exchange(self.t,bytes((1,pid)),bytes((0x41,pid)),timeout)

    def read_honda(self,module,did,timeout=.25):
        if (module,did) not in self.honda_queries:raise ValueError("Honda DID not enabled")
        code=did.to_bytes(2,"big")
        return self._exchange(honda_transport(module),b"\x22"+code,b"\x62"+code,timeout)
