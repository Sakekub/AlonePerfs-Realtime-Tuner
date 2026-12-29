"""Native Tuner workspace. Pure offline editing and exact-hash map viewer."""
import hashlib, math, struct, json
from pathlib import Path
from dataclasses import dataclass, field
from bench_probe import PROFILE_HASHES
from axis_model import strictly_ascending

RPM = [500,750,1000,1250,1500,1750,2000,2250,2500,2750,3000,3500,4000,4500,5000,5500,6000,6500,7000,7500]
LOAD = [20,30,40,50,60,70,80,90,100,110]
Y730_HASH = "dfd3fa0cce5abc5f0071198fb54e939137e3ad854202446a9dea242b81017447"
DEFS = {
 PROFILE_HASHES["RNA-Y330"]: ("37805-RNA-Y330", (81044,81484), 76126),
 Y730_HASH: ("37805-RNA-Y730", (81364,81804),76446),
 PROFILE_HASHES["RB7-Z530"]: ("37805-RB7-Z530", (),None),
}
@dataclass
class Map:
    id:str
    name:str
    bits:str
    unit:str
    lo:float
    hi:float
    dp:int
    cells:list
    original:list
    offset:int|None=None
    x:list=field(default_factory=lambda:RPM[:])
    y:list=field(default_factory=lambda:LOAD[:])
    source:str="Sample axes / simulation"
    def __post_init__(self):
        self.original_x=self.x[:];self.original_y=self.y[:]
    @property
    def rows(self):return len(self.y)
    @property
    def cols(self):return len(self.x)


def demo_maps():
    def mk(id,name,bits,unit,lo,hi,dp,fn):
        cells=[round(max(lo,min(hi,fn(r,c))),dp) for r in range(10) for c in range(20)]
        return Map(id,name,bits,unit,lo,hi,dp,cells,cells[:])
    out=[
      mk("fuelH","Fuel · High cam","8-bit","raw",0,255,0,lambda r,c:45+r*5+c*2+math.sin(c*.5)*5),
      mk("fuelL","Fuel · Low cam","8-bit","raw",0,255,0,lambda r,c:40+r*4+c*2+math.sin(c*.4)*4),
      mk("ignH","Ignition · High cam","16-bit","°",-64,63.5,1,lambda r,c:12+(9-r)*1.8+math.sin(c*.13)*12),
      mk("ignL","Ignition · Low cam","16-bit","°",-64,63.5,1,lambda r,c:10+(9-r)*1.6+math.sin(c*.14)*11),
    ]
    for i in range(1,7):out.append(mk("lambda"+str(i),"Lambda target "+str(i),"8-bit","λ",.5,1.5,3,lambda r,c,i=i:1.02-.015*r-.001*c+i*.002))
    return out

# Axes and all-zero 16-bit tables independently extracted from the owner's
# RNA SD P2 and RB7 Phase34 locked files. Only axes and blank values; no ROM/code.
SD_DEMOS={
 "RNA-Y330 SD PW":([500,650,750,1000,1250,1500,1750,2000,2250,2500,2750,3000,3250,3500,4000,4500,5000,5500,6000,7000],
 [1000,1400,1800,2050,2300,2650,3000,3250,3500,3750,4000,4250,4500,5000,5500,6000,6500,7000,7300,7800],
 (0x7ED00,0x7F040),"RNA P2 LOCKED"),
 "RB7-Z530 SD PW":([500,650,800,1000,1250,1500,1750,2000,2500,3000,3500,4000,4500,5000,5500,6000,6600,7000,7800,8500],
 [1000,1800,2300,2692,3000,3462,4000,4615,5000,6000,6923,7769,8077,8461,8846,9231,9615,10000,10385,10769],
 (0x7EF00,0x7F220),"RB7 Phase34 LOCKED"),
}
def sd_demo_maps(profile):
    x,raw_y,offsets,source=SD_DEMOS[profile]
    y=[round(v*.0133,2) for v in raw_y]
    pw=[Map("pw"+name,"Direct PW · "+name+" cam","16-bit BE","ms (candidate)",0,65.535,3,[0.0]*400,[0.0]*400,offset,x[:],y[:],
            source+" demo only · 0 = blank · scaling not hardware validated") for name,offset in zip(("Low","High"),offsets)]
    return pw+demo_maps()[2:]

class Workspace:
    def __init__(self): self.demo()
    def demo(self,profile="Stock Honda"):
        if profile!="Stock Honda" and profile not in SD_DEMOS:raise ValueError("Unknown demo profile")
        self.raw=None;self.maps=sd_demo_maps(profile) if profile in SD_DEMOS else demo_maps()
        self.name="Demo · Honda CAN" if profile=="Stock Honda" else "Demo · "+profile;self.sha=None;self.index=0 if profile in SD_DEMOS else 2;self.undo=[];self.sel=(0,0,0,0)
        self.demo_profile=profile
    @property
    def active(self):return self.maps[self.index] if self.maps else None
    def load(self,raw):
        sha=hashlib.sha256(raw).hexdigest()
        if len(raw)!=1048576 or sha not in DEFS:
            raise ValueError("Unknown or modified BIN. Only exact reference firmware is supported.")
        name,ign,lam=DEFS[sha];maps=[]
        def mk(id,name,offset,bits,dp,unit,cells):
            return Map(id,name,bits,unit,0,65535,dp,cells,cells[:],offset)
        for i,offset in enumerate(ign):
            maps.append(mk("ign"+str(i),"Ignition "+("A" if i==0 else "B"),offset,"16-bit BE",0,"raw",list(struct.unpack_from(">200H",raw,offset))))
        if lam is not None:
            for i in range(6):
                offset=lam+i*200
                cells=[round(128/x,3) if x else None for x in raw[offset:offset+200]]
                maps.append(mk("lambda"+str(i+1),"Lambda target "+str(i+1),offset,"8-bit",3,"λ (candidate)",cells))
        self.demo_profile=None;self.raw=bytes(raw);self.maps=maps;self.name=name;self.sha=sha;self.index=0;self.undo=[];self.sel=(0,0,0,0)
    def choose(self,i):
        if not 0<=i<len(self.maps):raise ValueError("Map out of range")
        self.index=i;self.sel=(0,0,0,0)
    def select(self,r1,c1,r2,c2):
        if self.active is None or not all(0<=v<lim for v,lim in zip((r1,c1,r2,c2),(self.active.rows,self.active.cols,self.active.rows,self.active.cols))):raise ValueError("Selection out of range")
        self.sel=(r1,c1,r2,c2)
    def selected(self):
        a,b,c,d=self.sel
        return [r*self.active.cols+k for r in range(min(a,c),max(a,c)+1) for k in range(min(b,d),max(b,d)+1)]
    def editable(self,mode,phase):
        return self.sha is None and mode=="demo" and phase=="idle" and self.active is not None
    def edit(self,op,value,mode="demo",phase="idle"):
        if not self.editable(mode,phase):raise ValueError("Map editing locked")
        if op not in ("set","plus","minus","percent","reset") or not math.isfinite(value):raise ValueError("Invalid edit")
        m=self.active;self.undo.append((self.index,m.cells[:]))
        if len(self.undo)>100:self.undo.pop(0)
        if op=="reset":m.cells=m.original[:];return
        for i in self.selected():
            old=m.cells[i]
            new={"set":value,"plus":old+value,"minus":old-value,"percent":old*(1+value/100)}[op]
            m.cells[i]=round(max(m.lo,min(m.hi,new)),m.dp)
    def bounds(self):
        r,c,rr,cc=self.sel
        return min(r,rr),min(c,cc),max(r,rr),max(c,cc)
    def _apply(self,updates,mode,phase):
        if not self.editable(mode,phase):raise ValueError("Map editing locked")
        m=self.active
        if any(not isinstance(v,(float,int)) or not math.isfinite(v) for v in updates.values()):raise ValueError("Invalid value")
        if not updates:return
        self.undo.append((self.index,m.cells[:]))
        if len(self.undo)>100:self.undo.pop(0)
        for i,v in updates.items():m.cells[i]=round(max(m.lo,min(m.hi,v)),m.dp)
    def interpolate(self,mode="demo",phase="idle"):
        if not self.editable(mode,phase):raise ValueError("Map editing locked")
        a,b,c,d=self.bounds();m=self.active;old=m.cells[:]
        if a==c and b==d:return
        out={}
        for r in range(a,c+1):
            y=(m.y[r]-m.y[a])/(m.y[c]-m.y[a]) if c!=a else 0
            for k in range(b,d+1):
                x=(m.x[k]-m.x[b])/(m.x[d]-m.x[b]) if d!=b else 0
                out[r*m.cols+k]=(1-y)*((1-x)*old[a*m.cols+b]+x*old[a*m.cols+d])+y*((1-x)*old[c*m.cols+b]+x*old[c*m.cols+d])
        self._apply(out,mode,phase)
    def copy_text(self):
        if not self.active:return ""
        a,b,c,d=self.bounds();m=self.active
        return "\n".join("\t".join("" if m.cells[r*m.cols+k] is None else f"{m.cells[r*m.cols+k]:.{m.dp}f}" for k in range(b,d+1)) for r in range(a,c+1))
    def paste_text(self,text,mode="demo",phase="idle"):
        if not self.editable(mode,phase):raise ValueError("Map editing locked")
        if len(text)>1024*1024:raise ValueError("Clipboard data exceeds the table size")
        rows=[line.split("\t") for line in text.rstrip("\r\n").splitlines()]
        if not rows or len(rows)>self.active.rows or not rows[0] or len(rows[0])>self.active.cols or any(len(row)!=len(rows[0]) for row in rows):raise ValueError("Paste requires a rectangular TSV block")
        vals=[[float(v.strip()) for v in row] for row in rows]
        a,b,c,d=self.bounds();h=len(vals);w=len(vals[0])
        if h==w==1:
            self._apply({i:vals[0][0] for i in self.selected()},mode,phase);return
        if a+h>self.active.rows or b+w>self.active.cols:raise ValueError("Paste exceeds map bounds")
        self._apply({(a+r)*self.active.cols+b+k:v for r,row in enumerate(vals) for k,v in enumerate(row)},mode,phase)
        self.select(a,b,a+h-1,b+w-1)
    def save_bin_copy(self,path):
        if self.raw is None or self.sha is None:raise ValueError("Simulation has no firmware BIN. Export the edit audit instead.")
        if self.changes():raise ValueError("Unverified edited firmware cannot be saved as BIN")
        # Copy only: exact reference bytes, no recalculated or invented checksum.
        with Path(path).open("xb") as stream:stream.write(self.raw)
    def apply_many(self,updates,mode="demo",phase="idle"):
        """One atomic, undoable offline/demo transaction over multiple maps."""
        if not self.editable(mode,phase):raise ValueError("Map editing locked")
        prepared={}
        for index,values in updates.items():
            if not 0<=index<len(self.maps):raise ValueError("Map index invalid")
            m=self.maps[index];out=m.cells[:]
            for i,v in values.items():
                if not 0<=i<len(out) or not isinstance(v,(float,int)) or not math.isfinite(v):
                    raise ValueError("Invalid cell")
                out[i]=round(max(m.lo,min(m.hi,v)),m.dp)
            if out!=m.cells:prepared[index]=out
        if not prepared:return
        self.undo.append(("batch",{i:self.maps[i].cells[:] for i in prepared}))
        if len(self.undo)>100:self.undo.pop(0)
        for index,out in prepared.items():self.maps[index].cells=out
    def edit_axes(self,x,y,mode="demo",phase="idle"):
        if not self.editable(mode,phase):raise ValueError("Axis editing locked")
        m=self.active;x=strictly_ascending(x,m.cols);y=strictly_ascending(y,m.rows)
        if x==m.x and y==m.y:return
        self.undo.append(("axes",(self.index,m.x[:],m.y[:])))
        if len(self.undo)>100:self.undo.pop(0)
        m.x=x;m.y=y
    def revert(self,mode="demo",phase="idle"):
        if not self.editable(mode,phase):raise ValueError("Map editing locked")
        if self.undo:
            i,cells=self.undo.pop()
            if i=="batch":
                for index,values in cells.items():self.maps[index].cells=values
            elif i=="axes":
                index,x,y=cells;self.choose(index);self.active.x=x;self.active.y=y
            else:self.choose(i);self.active.cells=cells
    def changes(self):
        changes=[{"map":m.id,"row":i//m.cols+1,"column":i%m.cols+1,"original":a,"value":b}
          for m in self.maps for i,(a,b) in enumerate(zip(m.original,m.cells)) if a!=b]
        changes.extend({"map":m.id,"axis":name,"index":i+1,"original":a,"value":b}
            for m in self.maps for name,old,new in (("rpm",m.original_x,m.x),("map",m.original_y,m.y))
            for i,(a,b) in enumerate(zip(old,new)) if a!=b)
        return changes
