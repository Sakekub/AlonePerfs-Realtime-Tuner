"""J040 live sample grids and separate, local file-based ignition drafts."""
from collections import deque
import math
import struct
from rna_axes import decode_axes

from honda_channels import j040_matches
from map_log import trace_cell

ID="37805-RNA-J040"
DIGEST="d87f81df8002704c36f5ce7843cc7fff51ae5d56dbcf005dbf98a9522c25cde1"
RPM=(500,650,750,1000,1250,1500,1750,2000,2250,2500,2750,3000,3250,3500,4000,4500,5000,5500,6000,7000)
PB=(1000,1800,2300,3000,4000,5000,6000,7000,7300,7800)
AXES=RPM,tuple(round(p*.0133,2) for p in PB)
OBSERVED=(("fuelLive","Fuel · Injector PW","ms",3,"injector_pw",0,12),
          ("ignLive","Ignition · Timing log","°",1,"ign",-25,60),
          ("lambdaLive","Lambda · Measured","λ",3,"lambda",.65,1.35))


def tagged(m):
    return getattr(m,"j040",False)


def has_axes(m):
    return tagged(m) and getattr(m,"log_axes",None) is not None


def bind(m):
    m.j040=True
    m.x,m.y=map(list,AXES)
    m.original_x,m.original_y=m.x[:],m.y[:]
    m.log_axes=AXES
    m.source="J040 · RPM / MAP reference"
    return m


def ignition(index,words,start):
    from desktop_model import Map
    # J040 Ignition Main is 16-bit BE with a scale of 0.1 and zero offset.
    cells=[word/10 for word in words]
    m=bind(Map(("ignA","ignB")[index],("Ignition Low","Ignition High")[index],
               "16-bit BE","°",0,6553.5,1,cells,cells[:],start))
    m.file_ignition=True
    return m


def maps(raw=None):
    from desktop_model import Map
    result=[]
    for key,name,unit,dp,signal,lo,hi in OBSERVED:
        m=bind(Map(key,name,"Live",unit,lo,hi,dp,[None]*200,[None]*200))
        m.observed=signal
        result.append(m)
    if raw is None:return result
    # Called only on the exact local original. Verify both axis sets and each
    # table descriptor before decoding. The trace does not imply cam state.
    import hashlib
    if hashlib.sha256(raw).hexdigest()!=DIGEST:raise ValueError("Expected exact RNA-J040 original")
    return _tables(raw,result,False)


def modified_tables(raw):
    """Read validated local J040 tables for offline editing."""
    from ori_library import application_sw
    if application_sw(raw)!=ID or raw[:0x8000] in (bytes(0x8000),b"\xff"*0x8000):
        raise ValueError("Expected a full J040 application and boot area.")
    return _tables(raw,[],True)


def _tables(raw,result,modified):
    from desktop_model import Map
    for i,desc in enumerate((0xc7a8,0xc7bc,0xbef8,0xbf0c,0xbf20,0xbf34,0xbf4c,0xbf60)):
        header,x,y,start=struct.unpack_from(">8sIII",raw,desc)
        ign=i<2
        name=("Ignition Low","Ignition High")[i] if ign else f"Lambda {i-1}"
        expected_x=0x13d98 if i in (0,3,5,6) else 0x13f64
        expected_start=(0x13dd4,0x13f8c)[i] if ign else 0x12a9e+200*(i-2)
        if (x,y,start)!=(expected_x,0x13dc0,expected_start):
            raise ValueError(f"J040 · {name} · Table or axis pointer differs. File information only.")
        if header!=bytes.fromhex("14660a6666000000" if ign else "14660a6603000000"):
            raise ValueError(f"J040 · {name} · Unsupported table header. File information only.")
        pair=decode_axes(raw,x,y)
        if not modified and pair!=AXES:
            raise ValueError(f"Unexpected J040 reference axes for {name}")
        if ign:
            m=ignition(i,struct.unpack_from(">200H",raw,start),start)
            if not modified:
                result.insert(i+1,m)
                continue
            # The descriptor and both axes must match the supported layout.
            m.file_ignition=pair is not None
            m.modified_file_ignition=m.file_ignition
        else:
            cells=list(struct.unpack_from(">200B",raw,start))
            m=bind(Map("lambda"+str(i-1),("Lambda · BIN " if modified else "Lambda · ORI ")+str(i-1),
                       "8-bit","raw",0,255,0,cells,cells[:],start))
            m.file_lambda=pair is not None
            m.bin_axes=m.file_lambda
        if modified:
            # Invalid axes retain an index-only, read-only view.
            m.log_axes=pair
            m.bin_axes=pair is not None
            m.x,m.y=map(list,pair if pair else (range(1,21),range(1,11)))
            m.original_x,m.original_y=m.x[:],m.y[:]
            m.source="BIN · RPM / MAP" if pair else "INDEX · check BIN axes"
        result.append(m)
    return result


def ready(ws):
    return ws.name==ID and tagged(ws.active)


def open_live(ws):
    """Never replace another calibration or a modified draft."""
    if not ready(ws):
        if ws.raw is not None or ws.unsaved() or ws.tune_source:return False
        ws.close_bin()
        ws.name=ID
        ws.maps=maps()
    for m in ws.maps:
        if getattr(m,"observed",None):
            m.cells[:]=m.original[:]=[None]*200
    return True


def attach_original(ws,raw):
    """Attach once after F3. Retain observations and the current RPM/MAP selection."""
    if not ready(ws) or ws.raw is not None or ws.unsaved():return False
    current=ws.active.id
    live={m.id:m for m in ws.maps if getattr(m,"observed",None)}
    loaded=[live.get(m.id,m) for m in maps(raw)]
    target="ignA" if current=="ignLive" else current
    index=next(i for i,m in enumerate(loaded) if m.id==target)
    ws.maps,ws.index=loaded,index
    ws.raw=bytes(raw)
    ws.sha=ws.layout_sha=DIGEST
    ws.matching_boot=True
    ws.tune_source="Fresh ORI"
    import rna_phase5
    rna_phase5.attach(ws)
    return True


def fresh(event):
    now=event["_t"]
    stamps=event.get("received_at",{})
    data=event["data"]
    for k in ("rpm","map"):
        if k not in stamps or not 0<=now-stamps[k]<=.35 or data.get(k) is None:return None
    return data["rpm"],data["map"]


class Tracker:
    def __init__(self):
        self.reset()

    def reset(self,scan=None):
        self.active=bool(scan and j040_matches(scan))
        self.samples=deque(maxlen=512)
        self.dirty=set()

    def ingest(self,ws,event,values):
        if not self.active or not ready(ws):return
        t=event["_t"]
        pair=fresh(event)
        self.samples.append((t,pair))
        if not pair or pair[0]<=0:return
        fields=event["sample_fields"]
        # Attribute each reading once. A held value must not paint other cells.
        for m in ws.maps:
            key=getattr(m,"observed",None)
            if not key:continue
            if key not in fields and not (key=="lambda" and set(fields)&{"o2_eq_i_1","o2_eq_v_1"}):continue
            value=values.get(key)
            if value is None or not math.isfinite(value):continue
            pos=pair
            if key=="injector_pw" and event.get("sample_request")=="222610_DA10":
                b=bytes.fromhex(event["response_raw"])
                if len(b)<26:continue
                pos=int.from_bytes(b[6:8],"big")/4,b[15]
            cell=trace_cell(AXES,*pos)
            if cell is None:continue
            i=cell[0]*m.cols+cell[1]
            if m.cells[i]!=value:
                m.cells[i]=m.original[i]=value
                self.dirty.add(m.id)

    def position(self,now,delay_ms,enabled,axes=AXES):
        if axes is None:return None,"INDEX · check BIN axes"
        if not self.active:return None,"Disconnected"
        if not enabled:return None,"Trace off"
        if not self.samples or now-self.samples[-1][0]>.4 or not self.samples[-1][1]:
            return None,"Waiting for RPM / MAP"
        if self.samples[-1][1][0]<=0:return None,"Engine stopped"
        target=now-delay_ms/1000
        for t,pair in reversed(self.samples):
            if t>target:continue
            if not pair or target-t>.4:break
            rpm,p=pair
            cell=trace_cell(axes,rpm,p)
            state="TRACE" if cell is not None else "Outside grid"
            return cell,f"{state}   {rpm:.0f} rpm  /  {p:g} kPa"
        return None,"Waiting for trace"
