"""Experimental, bounded, default-session read-only ISO15765 transport.
No session change, security access, erase, download, write, reset or arbitrary RAM.
The connected ECU may reject Mode 09 or standard read-memory; stop on that result.
"""
import ctypes as C
import struct
import time
import hashlib
import threading
from j2534 import Msg, TIMEOUT, EMPTY
from passthru import driver_path, load_library
from flash_preflight import PROFILES, ROM_SIZE, get_profile, inspect, sha

ISO15765=6
FLOW_CONTROL_FILTER=3
PAD=0x40
TX_ID=0x7E0
RX_ID=0x7E8
CHUNK=256
READ_DELAY=.02
ID_REQUEST=b"\x09\x04"
CVN_REQUEST=b"\x09\x06"
RPM_REQUEST=b"\x01\x0c"
SPEED_REQUEST=b"\x01\x0d"

def rom_request(address,length):
    if type(address) is not int or type(length) is not int or length not in (16,CHUNK) or not 0<=address<=ROM_SIZE-length or address%16:
        raise ValueError("Read outside allowlisted flash window or alignment")
    return b"\x23\x24"+struct.pack(">IH",address,length)

def validate_request(payload):
    if payload in (ID_REQUEST,CVN_REQUEST,RPM_REQUEST,SPEED_REQUEST):return
    if len(payload)==8 and payload[:2]==b"\x23\x24":
        addr,n=struct.unpack(">IH",payload[2:])
        if rom_request(addr,n)==payload:return
    raise ValueError("Only identification, stationary checks and bounded flash reads permitted")

def msg(data,flags=PAD):
    if len(data)>4128:raise ValueError("Message too long")
    m=Msg();m.ProtocolID=ISO15765;m.TxFlags=flags;m.DataSize=len(data);m.Data[:len(data)]=data
    return m

def payload_from_msg(m):
    if m.ProtocolID!=ISO15765 or m.RxStatus!=0 or not 5<=m.DataSize<=4128:return None
    b=bytes(m.Data[:m.DataSize])
    if b[:4]!=struct.pack(">I",RX_ID):return None
    if 4<m.ExtraDataIndex<m.DataSize:b=b[:m.ExtraDataIndex]
    return b[4:]

def parse_cal_ids(payload):
    # SAE Mode 09 PID 04: number of 16-byte CALID records, then records.
    if len(payload)<3 or payload[:2]!=b"\x49\x04":raise ValueError("No Mode 09 calibration identification")
    n=payload[2]
    if not 1<=n<=8 or len(payload)!=3+16*n:raise ValueError("Unexpected CALID format; do not infer ECU identity")
    ids=[]
    for i in range(n):
        value=payload[3+i*16:19+i*16].strip(b"\x00\xff ").decode("ascii","strict")
        if not value or any(ord(c)<32 or ord(c)>126 for c in value):raise ValueError("Invalid CALID")
        ids.append(value)
    return ids

class IsoReadPort:
    """Physical 11-bit CAN through official x86 J2534 DLL ISO-TP channel."""
    def __init__(self):
        self.path=driver_path();self.dll=load_library(self.path)
        U=C.c_uint32;P=C.POINTER(U);M=C.POINTER(Msg)
        for name,args in {"PassThruOpen":[C.c_void_p,P],"PassThruClose":[U],"PassThruConnect":[U,U,U,U,P],"PassThruDisconnect":[U],"PassThruStartMsgFilter":[U,U,M,M,M,P],"PassThruReadMsgs":[U,M,P,U],"PassThruWriteMsgs":[U,M,P,U],"PassThruGetLastError":[C.c_void_p]}.items():
            f=getattr(self.dll,name);f.argtypes=args;f.restype=C.c_int32
        self.dev=U();self.ch=U();self.opened=False;self.connected=False
        try:
            self.check("PassThruOpen",self.dll.PassThruOpen(None,C.byref(self.dev)));self.opened=True
            self.check("PassThruConnect",self.dll.PassThruConnect(self.dev,ISO15765,0,500000,C.byref(self.ch)));self.connected=True
            mask=msg(b"\xff"*4);pattern=msg(struct.pack(">I",RX_ID));flow=msg(struct.pack(">I",TX_ID));fid=U()
            self.check("PassThruStartMsgFilter",self.dll.PassThruStartMsgFilter(self.ch,FLOW_CONTROL_FILTER,C.byref(mask),C.byref(pattern),C.byref(flow),C.byref(fid)))
        except BaseException:self.close();raise
    def check(self,name,rc):
        if rc:
            buf=C.create_string_buffer(256)
            try:self.dll.PassThruGetLastError(buf)
            except Exception:pass
            raise OSError(f"{name}: 0x{rc:02X} {buf.value.decode('ascii','replace')}")
    def voltage(self):
        if not self.opened:return {"status":"UNAVAILABLE"}
        fn=getattr(self.dll,"PassThruIoctl",None)
        if fn is None:return {"status":"UNAVAILABLE"}
        fn.argtypes=[C.c_uint32,C.c_uint32,C.c_void_p,C.c_void_p];fn.restype=C.c_int32
        mv=C.c_uint32()
        try:
            self.check("READ_VBATT",fn(self.dev,3,None,C.byref(mv)))
            return {"status":"SAMPLED","millivolts":mv.value,"continuous_supervision":False} if 0<mv.value<100000 else {"status":"INVALID"}
        except (OSError,ValueError) as e:return {"status":"UNAVAILABLE","error":str(e)}
    def close(self):
        errors=[]
        if self.connected:
            try:self.check("PassThruDisconnect",self.dll.PassThruDisconnect(self.ch))
            except Exception as e:errors.append(str(e))
            finally:self.connected=False
        if self.opened:
            try:self.check("PassThruClose",self.dll.PassThruClose(self.dev))
            except Exception as e:errors.append(str(e))
            finally:self.opened=False
        if errors:raise OSError("J2534 CLOSE FAILED: "+"; ".join(errors))
    def exchange(self,payload):
        validate_request(payload)
        m=msg(struct.pack(">I",TX_ID)+payload);n=C.c_uint32(1)
        self.check("PassThruWriteMsgs",self.dll.PassThruWriteMsgs(self.ch,C.byref(m),C.byref(n),100))
        if n.value!=1:raise OSError("J2534 request count mismatch")
        until=time.monotonic()+1.5
        while time.monotonic()<until:
            m=Msg();n=C.c_uint32(1)
            rc=self.dll.PassThruReadMsgs(self.ch,C.byref(m),C.byref(n),max(1,min(40,int((until-time.monotonic())*1000))))
            if rc not in (0,EMPTY,TIMEOUT):self.check("PassThruReadMsgs",rc)
            if rc==0 and n.value==1:
                data=payload_from_msg(m)
                if not data:continue
                if len(data)>=3 and data[:2]==bytes((0x7f,payload[0])):raise OSError(f"ECU rejected read service: NRC 0x{data[2]:02X}. No alternate service attempted.")
                if data[0]==payload[0]+0x40:return data
            if rc==EMPTY:time.sleep(.005)
        raise TimeoutError("Read service timed out. No unlock, retry or alternate protocol attempted.")

def stationary(port):
    if port.exchange(RPM_REQUEST)!=b"\x41\x0c\x00\x00" or port.exchange(SPEED_REQUEST)!=b"\x41\x0d\x00":
        raise ValueError("Confirmed RPM=0 and speed=0 required; stop")

def read_block(port,addr,n):
    response=port.exchange(rom_request(addr,n))
    if len(response)!=n+1 or response[0]!=0x63:raise OSError("Invalid or short memory response; no partial BIN saved")
    return response[1:]

class ReadTrace:
    def __init__(self,port):self.port=port;self.first=[];self.tail=[];self.count=0
    def exchange(self,p):
        validate_request(p);start=time.monotonic();row={"request":p.hex().upper()}
        try:
            v=self.port.exchange(p);row.update(response=v.hex().upper() if len(v)<=36 else None,sha256=sha(v),length=len(v));return v
        except Exception as e:row["error"]=str(e);raise
        finally:
            row["ms"]=round((time.monotonic()-start)*1000,2);self.count+=1
            if len(self.first)<12:self.first.append(row)
            else:self.tail=(self.tail+[row])[-16:]
    def snapshot(self):return {"count":self.count,"first":self.first,"recent":self.tail}
def parse_cvns(data):
    if len(data)<3 or data[:2]!=b"\x49\x06" or not 1<=data[2]<=8 or len(data)!=3+4*data[2]:raise ValueError("Unexpected CVN format")
    return [data[3+i*4:7+i*4].hex().upper() for i in range(data[2])]
def identify(port,reference):
    profile=get_profile(reference);stationary(port)
    ids=parse_cal_ids(port.exchange(ID_REQUEST))
    if ids!=[profile.cal_id]:raise ValueError("CALID mismatch: "+str(ids))
    report={"status":"CALID_MATCH_ONLY","calibration_ids":ids,"profile":profile.key,"flash_authorized":False}
    try:report["cvn"]={"status":"OBSERVED_ONLY","values":parse_cvns(port.exchange(CVN_REQUEST))}
    except (OSError,ValueError) as e:report["cvn"]={"status":"UNAVAILABLE","error":str(e)}
    return report

def probe(port,reference):
    p=get_profile(reference)
    stationary(port)
    ids=parse_cal_ids(port.exchange(ID_REQUEST))
    # Never accept bootloader or family ID alone, or an ambiguous second CALID.
    if ids!=[p.cal_id]:raise ValueError("Connected ECU CALID does not exactly match selected application reference: "+str(ids))
    # Read two independent, aligned flash anchors before attempting a full read.
    anchors=(0,p.cal_offset//16*16)
    for addr in anchors:
        if read_block(port,addr,16)!=reference[addr:addr+16]:raise ValueError(f"Flash anchor mismatch at 0x{addr:X}; stop")
    stationary(port)
    return {"profile":p.key,"calibration_ids":ids,"anchors_match":True,"status":"READ_PROBE_PASS_ONLY",
            "flash_write_verified":False,"recovery_verified":False}

def capture_full(port,reference,stop=None,progress=lambda stage,n,total:None):
    stop=stop or threading.Event();report=probe(port,reference)
    def pass_read(number):
        buf=bytearray()
        for addr in range(0,ROM_SIZE,CHUNK):
            if stop.is_set():raise InterruptedError("Read cancelled. No partial file saved.")
            if addr%0x10000==0:stationary(port)
            data=read_block(port,addr,CHUNK);buf.extend(data)
            if len(buf)%0x1000==0:progress(f"Read pass {number}",len(buf),ROM_SIZE)
            if stop.wait(READ_DELAY):raise InterruptedError("Read cancelled. No partial file saved.")
        stationary(port)
        probe(port,reference)
        return bytes(buf)
    first=pass_read(1);second=pass_read(2)
    if stop.is_set():raise InterruptedError("Read cancelled; no backup saved")
    if first!=second:raise ValueError("Independent readbacks differ. No verified backup saved.")
    report.update(status="TWO_READS_MATCH",pass_count=2,reads_equal=True,sha256=sha(first),bytes=len(first),exact_stock_match=first==reference,
                  preflight=inspect(reference,first),flash_write_verified=False,recovery_verified=False)
    if not all(report["preflight"]["checks"][k] for k in ("boot_identical","calibration_id_identical","header_identical_except_sum8","reference_sum8_valid")):
        raise ValueError("Readbacks match each other but protected reference mismatch; no backup saved.")
    return first,report
