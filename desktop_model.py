"""Native Tuner workspace. Pure offline editing and exact-hash map viewer."""
import hashlib, math, struct
from dataclasses import dataclass
from bench_probe import PROFILE_HASHES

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

class Workspace:
    def __init__(self): self.demo()
    def demo(self):
        self.maps=demo_maps();self.name="Demo · Honda CAN";self.sha=None;self.index=2;self.undo=[];self.sel=(0,0,0,0)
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
        self.maps=maps;self.name=name;self.sha=sha;self.index=0;self.undo=[];self.sel=(0,0,0,0)
    def choose(self,i):
        if not 0<=i<len(self.maps):raise ValueError("Map out of range")
        self.index=i;self.sel=(0,0,0,0)
    def select(self,r1,c1,r2,c2):
        if not all(0<=v<lim for v,lim in zip((r1,c1,r2,c2),(10,20,10,20))):raise ValueError("Selection out of range")
        self.sel=(r1,c1,r2,c2)
    def selected(self):
        a,b,c,d=self.sel
        return [r*20+k for r in range(min(a,c),max(a,c)+1) for k in range(min(b,d),max(b,d)+1)]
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
    def revert(self,mode="demo",phase="idle"):
        if not self.editable(mode,phase):raise ValueError("Map editing locked")
        if self.undo:
            i,cells=self.undo.pop();self.choose(i);self.active.cells=cells
    def changes(self):
        return [{"map":m.id,"row":i//20+1,"column":i%20+1,"original":a,"value":b}
          for m in self.maps for i,(a,b) in enumerate(zip(m.original,m.cells)) if a!=b]
