"""Private in-process RAM model for two ignition maps. No device interface."""
import hashlib
import struct
from j040_trace import ID, DIGEST, AXES

KEYS=("ignA","ignB")
CELLS=200
SIZE=2*CELLS
BLOCK=struct.Struct(">200H")


def encode(cells):
    if len(cells)!=CELLS:raise ValueError("Expected 20 × 10 ignition values")
    words=[]
    for v in cells:
        if type(v) not in (float,int) or not 0<=v<=6553.5 or round(v,1)!=v:
            raise ValueError("Expected 0.1 degree resolution")
        words.append(round(v*10))
    return BLOCK.pack(*words)


class IgnitionSim:
    """Local working copy. All offsets are relative to the 800-byte buffer."""
    @classmethod
    def from_workspace(cls,ws):
        if ws.name!=ID or ws.sha!=DIGEST or not ws.raw or hashlib.sha256(ws.raw).hexdigest()!=DIGEST:
            raise ValueError("Open the exact J040 original first.")
        tables=[m for m in ws.maps if getattr(m,"file_ignition",False)]
        if tuple(m.id for m in tables)!=KEYS:raise ValueError("Missing ignition tables")
        blocks=[]
        for m in tables:
            if (tuple(m.x),tuple(m.y))!=AXES:raise ValueError("J040 axes changed")
            source=ws.raw[m.offset:m.offset+SIZE]
            if source!=encode(m.original):raise ValueError("Original table differs from BIN")
            blocks.append(source)
        sim=cls(b"".join(blocks))
        sim.apply({m.id:m.cells for m in tables})
        return sim

    def __init__(self,source):
        if len(source)!=2*SIZE:raise ValueError("Expected two complete ignition maps")
        self.original=bytes(source)
        self._memory=bytearray(source)
        self._expected=self.original
        self.edited=(0,0)
        self.revision=0
        self.replay=None

    def read(self,key,index):
        if key not in KEYS or type(index)!=int or not 0<=index<CELLS:raise ValueError("Invalid RAM cell")
        return struct.unpack_from(">H",self._memory,SIZE*KEYS.index(key)+2*index)[0]/10

    def verify(self):
        return bytes(self._memory)==self._expected

    def apply(self,updates):
        if not self.verify():raise ValueError("Simulated RAM mismatch. Restart simulation.")
        staged=bytearray(self._memory)
        for key,values in updates.items():
            base=SIZE*KEYS.index(key)
            staged[base:base+SIZE]=encode(values)
        if staged==self._memory:return
        expected=bytes(staged)
        # Check both tables before publishing one atomic revision.
        counts=[]
        for bank,key in enumerate(KEYS):
            base=bank*SIZE
            words=BLOCK.unpack_from(staged,base)
            if key in updates and [x/10 for x in words]!=list(updates[key]):
                raise ValueError("Simulated RAM readback failed")
            counts.append(sum(a!=b for a,b in zip(words,BLOCK.unpack_from(self.original,base))))
        self._memory,self._expected=staged,expected
        self.edited=tuple(counts)
        self.revision+=1


class Replay:
    """Local RPM / absolute MAP cursor only. Never feeds the live logger."""
    def __init__(self,log,now):
        if not all(k in log.columns for k in ("rpm","map")):
            raise ValueError("CSV needs time, RPM and MAP (kPa).")
        self.times=log.times
        self.rpm,self.pressure=log.columns["rpm"],log.columns["map"]
        if not any(r is not None and p is not None for r,p in zip(self.rpm,self.pressure)):
            raise ValueError("No paired RPM and MAP samples.")
        self.start=now
        self.paused=None

    def toggle(self,now):
        if self.paused is None:self.paused=now
        else:
            self.start+=now-self.paused
            self.paused=None

    def position(self,now,delay_ms,enabled):
        from bisect import bisect_right
        from map_log import trace_cell
        if not enabled:return None,"Trace off"
        elapsed=(self.paused if self.paused is not None else now)-self.start-delay_ms/1000
        i=bisect_right(self.times,elapsed)-1
        if i<0:return None,"Delay"
        rpm,p=self.rpm[i],self.pressure[i]
        if i+1<len(self.times) and elapsed-self.times[i]>3.5:return None,"CSV gap"
        state="End" if i==len(self.times)-1 else "Paused" if self.paused is not None else "CSV"
        if rpm is None or p is None:return None,state+" · No sample"
        cell=trace_cell(AXES,rpm,p)
        if cell is None:return None,state+(" · Engine stopped" if rpm<=0 else " · Outside grid")
        return cell,f"{state} {rpm:.0f} rpm / {p:g} kPa"
