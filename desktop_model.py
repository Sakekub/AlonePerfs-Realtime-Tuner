"""Native Tuner workspace. Pure offline editing and exact-hash map viewer."""
import hashlib, math, struct, json
import rna_tout
import rna_axes
from phase6_scaling import lambda_quantize,lambda_encode,lambda_decode
from pathlib import Path
from dataclasses import dataclass, field
from bench_probe import PROFILE_HASHES
from axis_model import strictly_ascending

RPM = [500,750,1000,1250,1500,1750,2000,2250,2500,2750,3000,3500,4000,4500,5000,5500,6000,6500,7000,7500]
LOAD = [20,30,40,50,60,70,80,90,100,110]
Y730_HASH = "dfd3fa0cce5abc5f0071198fb54e939137e3ad854202446a9dea242b81017447"
DEFS = {
 "d87f81df8002704c36f5ce7843cc7fff51ae5d56dbcf005dbf98a9522c25cde1": ("37805-RNA-J040", (),None),
 "49bf3554bc81c14809deb3e71674638caf8de17cf583225bf1656ff78844a0f2": rna_axes.table_profile("37805-RNA-Y710"),
 "1b4dbe14d13adcafd8cce5a7cfe6697a8905a7d26fca9efa76b60dbff579052f": rna_axes.table_profile("37805-RNA-Y750"),
 "0ea31014cfd7589bc7e4d6911370f93abd87a07491ce742af959ed16fa449720": rna_axes.table_profile("37805-RNA-Y820"),
 "07c1fd9873152b8fa6a145c3e2489a5a1a50c3896dd698a4ed999f4837fe8886": rna_axes.table_profile("37805-RNA-Y830"),
 "6e2e14f610e6390d9101fc8e095d6d401951ccf8e3da68d13cb6985bd4a11ac5": rna_axes.table_profile("37805-RNA-Y840"),
 PROFILE_HASHES["RNA-Y330"]: rna_axes.table_profile("37805-RNA-Y330"),
 Y730_HASH: rna_axes.table_profile("37805-RNA-Y730"),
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
    indexed_ignition:bool=False
    bin_axes:bool=False
    def __post_init__(self):
        self.original_x=self.x[:];self.original_y=self.y[:]
    @property
    def display_dp(self):
        """Presentation only. Edits, clipboard and draft round trips use dp."""
        return getattr(self,"kp_display_dp",self.dp)

    @property
    def page_step(self):
        """Physical increments only where the editor knows the display unit."""
        if hasattr(self,"kp_step") and not self.kp_codec.inverse:return self.kp_step
        if self.id in ("pwLow","pwHigh") and self.unit.split()[0]=="ms" and self.dp>=1:
            return .1
        if self.id.startswith("ign") and self.unit=="°" and self.dp>=1:
            return .1 if self.indexed_ignition or getattr(self,"file_ignition",False) else .5
        return None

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

# Table-only simulation. No ROM image is associated with a demo Workspace.
SD_DEMOS={
 **{name:(rna_tout.RPM,rna_tout.MAP_RAW,(0x7ED00,0x7F040),f"RNA {cal} TOUT")
    for name,cal in rna_tout.PROFILES.items()},
 "RNA-Y330 blank":(rna_tout.RPM,rna_tout.MAP_RAW,(0x7ED00,0x7F040),"RNA P2 LOCKED"),
 "RB7-Z530 SD PW":([500,650,800,1000,1250,1500,1750,2000,2500,3000,3500,4000,4500,5000,5500,6000,6600,7000,7800,8500],
 [1000,1800,2300,2692,3000,3462,4000,4615,5000,6000,6923,7769,8077,8461,8846,9231,9615,10000,10385,10769],
 (0x7EF00,0x7F220),"RB7 Phase34 LOCKED"),
}
def sd_demo_maps(profile):
    x,raw_y,offsets,source=SD_DEMOS[profile]
    y=[round(v*.0133,2) for v in raw_y]
    logged=profile in rna_tout.PROFILES
    values=[v/1000 for v in rna_tout.PW_RAW] if logged else [0.0]*400
    note=" · offline demo only · not for flash" if logged else " demo only · 0 = blank · scaling not hardware validated"
    pw=[Map("pw"+name,"Direct PW · "+name+" cam","16-bit BE","ms" if logged else "ms (candidate)",
            0,65.535,3,values[:],values[:],offset,list(x),y[:],source+note)
        for name,offset in zip(("Low","High"),offsets)]
    return pw+demo_maps()[2:]

class Workspace:
    def __init__(self): self.demo()
    @property
    def empty(self):
        return self.raw is None and not self.maps
    def close_bin(self):
        self.kp_session=None;self.kp_binding=None
        self.phase5_profile=None;self.phase5_targets={};self.phase5_status=""
        self.layout_sha=None;self.matching_boot=False;self.indexed_sw=False;self.bin_note="";self.protected=False
        self.raw=self.sha=self.demo_profile=self.tune_source=None
        self.maps=[];self.undo=[];self.saved_edits=[];self.ram_sim=None
        self.index=0;self.sel=(0,0,0,0)
        self.name="No BIN open";self.table_status=""
    def demo(self,profile="Stock Honda"):
        if profile!="Stock Honda" and profile not in SD_DEMOS:raise ValueError("Unknown demo profile")
        self.kp_session=None;self.kp_binding=None
        self.phase5_profile=None;self.phase5_targets={};self.phase5_status=""
        self.layout_sha=None;self.matching_boot=False;self.indexed_sw=False;self.bin_note="";self.protected=False
        self.raw=None;self.maps=sd_demo_maps(profile) if profile in SD_DEMOS else demo_maps()
        self.name="Demo · Honda CAN" if profile=="Stock Honda" else "Demo · "+profile;self.sha=None;self.index=0 if profile in SD_DEMOS else 2;self.undo=[];self.sel=(0,0,0,0)
        self.tune_source=None;self.saved_edits=[];self.ram_sim=None
        self.demo_profile=profile
        if profile in rna_tout.PROFILES:self.name+=" · TOUT"
    @property
    def tout_cal(self):
        return rna_tout.PROFILES.get(self.demo_profile) if self.active and self.active.id in ("pwLow","pwHigh") else None
    @property
    def active(self):return self.maps[self.index] if self.maps else None
    @property
    def bin_badge(self):
        # Identity belongs to the file snapshot, independently of unsaved edits.
        if self.raw is None:return ""
        if self.layout_sha not in DEFS or DEFS[self.layout_sha][0]!=self.name:return "NO ORI"
        return "ORI BIN" if self.sha==self.layout_sha else "MOD BIN"

    @classmethod
    def file_info(cls,name,raw,digest,profile,reason):
        obj=cls()
        obj.close_bin()
        obj.raw=bytes(raw);obj.name=name;obj.sha=digest;obj.layout_sha=profile
        obj.table_status=reason
        return obj

    def load(self,raw):
        sha=hashlib.sha256(raw).hexdigest()
        if len(raw)!=1048576 or sha not in DEFS:
            raise ValueError("Unknown or modified BIN. Only exact reference firmware is supported.")
        self._load_tables(raw,sha,sha)

    def _load_tables(self,raw,sha,profile,source=None,matching_boot=True,*,indexed_sw=False):
        # A local SW match does not establish ORI or boot equivalence.
        if indexed_sw and (source!="Imported ECU BIN" or sha==profile or matching_boot):
            raise ValueError("Invalid indexed file source")
        name,ign,lam=DEFS[profile];maps=[]
        if name=="37805-RNA-J040" and matching_boot and sha==profile:
            import j040_trace
            maps=j040_trace.maps(raw)
            source=source or "Fresh ORI"
        elif name=="37805-RNA-J040" and matching_boot and source:
            import j040_trace
            maps=j040_trace.modified_tables(raw)
        if not matching_boot and not indexed_sw:ign,lam=(),None
        axes={}
        if ign and name in rna_axes.LAYOUTS:
            try:axes=rna_axes.read_axes(raw,name)
            except ValueError:
                if indexed_sw:raise
                # Unverified descriptors never provide physical coordinates.
                axes={}
        def mk(id,title,offset,bits,dp,unit,cells):
            item=Map(id,title,bits,unit,0,255 if bits=="8-bit" else 65535,dp,cells,cells[:],offset)
            if source or name in rna_axes.LAYOUTS:
                item.x=list(range(1,21));item.original_x=item.x[:]
                item.y=list(range(1,11));item.original_y=item.y[:]
                item.source=(source or "Reference")+" / raw indexes"
                rna_axes.bind(item,axes)
            return item
        for i,offset in enumerate(ign):
            words=struct.unpack_from(">200H",raw,offset)
            # The indexed RNA editor shares the 0.1 degree unit with J040,
            # but has its own map IDs, axes and draft encoding.
            item=mk("ign"+str(i),"Ignition "+("A" if i==0 else "B"),offset,"16-bit BE",1,"°",[v/10 for v in words])
            item.hi=6553.5
            item.indexed_ignition=True
            maps.append(item)
        if lam is not None:
            for i in range(6):
                offset=lam+i*200
                if source:
                    maps.append(mk("lambda"+str(i+1),"Lambda target "+str(i+1),offset,"8-bit",0,"raw",list(raw[offset:offset+200])))
                    continue
                cells=[round(128/x,3) if x else None for x in raw[offset:offset+200]]
                maps.append(mk("lambda"+str(i+1),"Lambda target "+str(i+1),offset,"8-bit",3,"λ (candidate)",cells))
        self.bin_note="";self.protected=False
        self.kp_session=None;self.kp_binding=None
        self.phase5_profile=None;self.phase5_targets={};self.phase5_status=""
        self.layout_sha=profile;self.matching_boot=matching_boot;self.indexed_sw=indexed_sw
        self.ram_sim=None
        self.tune_source=source
        self.saved_edits=[]
        self.table_status="No table definitions for this calibration" if matching_boot else "Boot area differs from ORI. Table layout not confirmed."
        if indexed_sw:self.table_status="SW and map descriptors matched · Local draft only"
        self.demo_profile=None;self.raw=bytes(raw);self.maps=maps;self.name=name;self.sha=sha;self.index=0;self.undo=[];self.sel=(0,0,0,0)
        if maps and name=="37805-RNA-J040":
            self.index=next(i for i,m in enumerate(maps) if m.id=="ignA")
        if sha==profile and matching_boot:
            import rna_phase5
            rna_phase5.attach(self)
    def choose(self,i):
        if not 0<=i<len(self.maps):raise ValueError("Map out of range")
        self.index=i;self.sel=(0,0,0,0)
    def select(self,r1,c1,r2,c2):
        if self.active is None or not all(0<=v<lim for v,lim in zip((r1,c1,r2,c2),(self.active.rows,self.active.cols,self.active.rows,self.active.cols))):raise ValueError("Selection out of range")
        self.sel=(r1,c1,r2,c2)
    def selected(self):
        if not self.active:return []
        a,b,c,d=self.sel
        return [r*self.active.cols+k for r in range(min(a,c),max(a,c)+1) for k in range(min(b,d),max(b,d)+1)]
    def start_ram_sim(self,mode,phase):
        from j040_sim import IgnitionSim
        if mode!="offline" or phase!="idle" or not self.tune_source:
            raise ValueError("Simulation requires an offline J040 file.")
        self.ram_sim=IgnitionSim.from_workspace(self)
    def reset_ram_sim(self):
        if self.ram_sim is None:raise ValueError("Start simulation first.")
        self.apply_many({i:dict(enumerate(m.original)) for i,m in enumerate(self.maps)
                         if getattr(m,"file_ignition",False)},"offline","idle")
    def _sync_sim(self,prepared):
        if self.ram_sim is not None:
            self.ram_sim.apply({self.maps[i].id:values for i,values in prepared.items() if getattr(self.maps[i],"file_ignition",False)})
    def editable(self,mode,phase):
        return self._can_edit_map(self.active,mode,phase)
    def _can_edit_map(self,m,mode,phase):
        if m is None or getattr(m,"phase5_review",False):return False
        if hasattr(m,"kp_number"):
            return bool(self.kp_binding and self.tune_source and not self.protected
                        and mode in ("offline","hardware") and phase=="idle" and not self.ram_sim)
        if getattr(m,"sd_model",False) and (mode not in ("offline","hardware") or phase!="idle"):return False
        if self.ram_sim is not None and (mode!="offline" or phase!="idle"):return False
        if getattr(m,"j040",False):
            from j040_trace import DIGEST
            if getattr(m,"file_lambda",False):
                # A validated BIN-backed target table, never the measured lambda grid.
                return bool(self.tune_source and self.raw is not None
                            and (not self.protected or self.sha==DIGEST)
                            and mode in ("offline","hardware") and phase=="idle" and self.ram_sim is None)
            if getattr(m,"modified_file_ignition",False):
                return bool(self.tune_source and self.raw is not None and not self.protected
                            and self.bin_badge=="MOD BIN" and mode in ("offline","hardware") and phase=="idle"
                            and self.ram_sim is None)
            if not (self.tune_source and self.sha==DIGEST and getattr(m,"file_ignition",False)):return False
        if self.tune_source:
            return (mode=="offline" and phase=="idle") or (mode=="hardware" and phase in ("idle","live","error"))
        return self.sha is None and mode=="demo" and phase=="idle"
    def edit(self,op,value,mode="demo",phase="idle"):
        if not self.editable(mode,phase):raise ValueError("Map editing locked")
        if op not in ("set","plus","minus","percent","reset") or not math.isfinite(value):raise ValueError("Invalid edit")
        m=self.active
        before=m.cells[:];after=before[:]
        if op=="reset":
            after=m.original[:]
        else:
            delta=-value if op=="minus" else value
            factor=1+value/100 if op=="percent" else None
            lo,hi,dp=m.lo,m.hi,m.dp
            for i in self.selected():
                old=before[i]
                new=value if op=="set" else old*factor if factor is not None else old+delta
                if (op in ("plus","minus") and delta and hasattr(m,"kp_codec")
                        and m.kp_codec.inverse and lo<=new<=hi):
                    codec=m.kp_codec
                    if codec.encode(new)==codec.encode(old):
                        n=struct.unpack(codec.fmt,codec.encode(old))[0]
                        n+=-1 if delta*codec.factor>0 else 1
                        if 1<=n<=codec.limits[1]:new=codec.display(n,dp)
                if op in ("plus","minus") and delta and getattr(m,"phase6_native_lambda",False) and lambda_quantize(m,new)==old:
                    word=lambda_encode(old)+(-1 if delta>0 else 1)
                    if 1<=word<=255:new=lambda_decode(word)
                after[i]=lambda_quantize(m,new)
        # Holding a key at a limit must not push real edits out of the undo stack.
        if before==after:return False
        if self.kp_binding and self.index in self.kp_binding.codecs:
            return self.apply_many({self.index:dict(enumerate(after))},mode,phase)
        self._sync_sim({self.index:after})
        m.cells=after
        self.undo.append((self.index,before))
        if len(self.undo)>100:self.undo.pop(0)
        return True
    def bounds(self):
        r,c,rr,cc=self.sel
        return min(r,rr),min(c,cc),max(r,rr),max(c,cc)
    def _apply(self,updates,mode,phase):
        if not self.editable(mode,phase):raise ValueError("Map editing locked")
        m=self.active
        if any(not isinstance(v,(float,int)) or not math.isfinite(v) for v in updates.values()):raise ValueError("Invalid value")
        if not updates:return
        after=m.cells[:]
        for i,v in updates.items():after[i]=lambda_quantize(m,v)
        if self.kp_binding and self.index in self.kp_binding.codecs:
            return self.apply_many({self.index:dict(enumerate(after))},mode,phase)
        self._sync_sim({self.index:after})
        self.undo.append((self.index,m.cells[:]))
        if len(self.undo)>100:self.undo.pop(0)
        m.cells=after
    def interpolate(self,mode="demo",phase="idle"):
        if not self.editable(mode,phase):raise ValueError("Map editing locked")
        a,b,c,d=self.bounds();m=self.active;old=m.cells[:]
        if (a!=c and m.y[a]==m.y[c]) or (b!=d and m.x[b]==m.x[d]):
            raise ValueError("Cannot interpolate between equal breakpoints.")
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
        if self.protected:raise ValueError("Protected source. Only draft edits can be saved.")
        if self.raw is not None and self.bin_badge!="ORI BIN":raise ValueError("Only a verified original can be copied as an ORI.")
        if self.tune_source:raise ValueError("Use Save tuning draft. No firmware export from this workspace.")
        if self.raw is None or self.sha is None:raise ValueError("Simulation has no firmware BIN. Export the edit audit instead.")
        if self.changes():raise ValueError("Unverified edited firmware cannot be saved as BIN")
        # Copy only: exact reference bytes, no recalculated or invented checksum.
        with Path(path).open("xb") as stream:stream.write(self.raw)
    def apply_many(self,updates,mode="demo",phase="idle",*,strict_kp=False):
        """One atomic, undoable offline/demo transaction over multiple maps."""
        prepared={}
        for index,values in updates.items():
            if not 0<=index<len(self.maps):raise ValueError("Map index invalid")
            m=self.maps[index]
            if not self._can_edit_map(m,mode,phase):raise ValueError("Map editing locked")
            out=m.cells[:]
            for i,v in values.items():
                if not 0<=i<len(out) or not isinstance(v,(float,int)) or not math.isfinite(v):
                    raise ValueError("Invalid cell")
                out[i]=lambda_quantize(m,v)
            if out!=m.cells:prepared[index]=out
        if self.kp_binding and self.kp_binding.codecs and prepared:
            prepared=self.kp_binding.expand(self,prepared,strict_kp)
        if not prepared:return False
        self._sync_sim(prepared)
        self.undo.append(("batch",{i:self.maps[i].cells[:] for i in prepared}))
        if len(self.undo)>100:self.undo.pop(0)
        for index,out in prepared.items():self.maps[index].cells=out
        return True
    def edit_axes(self,x,y,mode="demo",phase="idle"):
        if self.tune_source or not self.editable(mode,phase):raise ValueError("Axis editing locked")
        m=self.active;x=strictly_ascending(x,m.cols);y=strictly_ascending(y,m.rows)
        if x==m.x and y==m.y:return
        self.undo.append(("axes",(self.index,m.x[:],m.y[:])))
        if len(self.undo)>100:self.undo.pop(0)
        m.x=x;m.y=y
    def revert(self,mode="demo",phase="idle"):
        if not self.editable(mode,phase):raise ValueError("Map editing locked")
        if self.undo:
            i,cells=self.undo[-1]
            if i!="axes":self._sync_sim(cells if i=="batch" else {i:cells})
            self.undo.pop()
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

    @property
    def sd_model(self):
        return any(getattr(m,"sd_model",False) for m in self.maps)

    def unsaved(self):
        return self.saved_edits!=self.changes()

    def draft(self):
        if not self.tune_source or not self.maps:raise ValueError("No tuning tables open")
        # v1 files have always stored ign0 / ign1 as whole counts. Keep
        # recovery and older clients compatible. J040 ignA / ignB use degrees.
        changes=self.changes()
        indexed={m.id for m in self.maps if m.indexed_ignition}
        lambdas={m.id for m in self.maps if getattr(m,"phase6_native_lambda",False)}
        for record in changes:
            if record["map"] in lambdas:
                for field in ("original","value"):record[field]=lambda_encode(record[field])
            if record["map"] in indexed:
                for field in ("original","value"):
                    record[field]=round(record[field]*10)
        doc=dict(format="DidisTuningSuite.tables.v1",calibration=self.name,source=self.tune_source,
                 sha256=self.sha,changes=changes)
        if self.kp_binding and self.kp_binding.codecs:
            doc.update(format="DidisTuningSuite.kp.v1",kp_sha256=self.kp_binding.digest)
        return doc

    def restore_draft(self,doc,mode,phase):
        # Validate all records before replacing any cell. The unmodified bytes
        # and the source type must match, even for an ECU file identical to ORI.
        template=self.draft()
        # A saved two-pass read reopens as an imported BIN on the next launch.
        # Keep the current provenance label, never upgrade trust from the JSON.
        kp_doc=isinstance(doc,dict) and doc.get("format")=="DidisTuningSuite.kp.v1"
        if kp_doc and (not self.kp_binding or doc.get("kp_sha256")!=self.kp_binding.digest):
            raise ValueError("Import the same MapPack (.kp) before opening this draft.")
        if self.kp_binding and self.kp_binding.codecs and (mode not in ("offline","hardware") or phase!="idle" or self.ram_sim):
            raise ValueError("Open MapPack drafts offline with simulation stopped.")
        template["format"]="DidisTuningSuite.kp.v1" if kp_doc else "DidisTuningSuite.tables.v1"
        allowed=(self.tune_source,) if self.tune_source in ("Fresh ORI","MapPack BIN") else ("ECU ×2","Imported ECU BIN")
        if (not isinstance(doc,dict) or doc.get("source") not in allowed or
            any(doc.get(k)!=template[k] for k in ("format","calibration","sha256"))):
            raise ValueError("This draft belongs to a different source file or calibration")
        changes=doc.get("changes")
        if not isinstance(changes,list) or len(changes)>sum(len(m.cells) for m in self.maps):
            raise ValueError("Invalid changes")
        indexes={m.id:i for i,m in enumerate(self.maps) if self._can_edit_map(m,mode,phase)}
        if not kp_doc and self.kp_binding and any(m.cells!=m.original for m in self.maps if hasattr(m,"kp_number")):
            raise ValueError("Reopen the BIN before loading an older non-KP draft.")
        if not indexes:raise ValueError("Map editing locked")
        rows={i:dict(enumerate(self.maps[i].original)) for i in indexes.values()}
        seen=set()
        for record in changes:
            if not isinstance(record,dict):raise ValueError("Invalid cell record")
            key=record.get("map")
            if type(key)!=str or key not in indexes:raise ValueError("Unknown table")
            if key.startswith("kp_") and not kp_doc:raise ValueError("Missing KP draft identity")
            j=indexes[key];m=self.maps[j]
            r,c,v=(record.get(k) for k in ("row","column","value"))
            original=record.get("original")
            if getattr(m,"phase6_native_lambda",False):
                if not all(type(word) in (int,float) and 1<=word<=255 and int(word)==word for word in (original,v)):
                    raise ValueError("Invalid raw Lambda word in draft; zero has no reciprocal value")
                original,v=lambda_decode(original),lambda_decode(v)
            if m.indexed_ignition:
                if not all(type(word) in (int,float) and 0<=word<=65535 and int(word)==word for word in (original,v)):
                    raise ValueError("Invalid ignition word in draft")
                original,v=original/10,v/10
            if not (type(r)==type(c)==int and 1<=r<=m.rows and 1<=c<=m.cols and
                    type(v) in (int,float) and m.lo<=v<=m.hi and round(v,m.dp)==v):
                raise ValueError("Invalid table value")
            index=(r-1)*m.cols+c-1
            if original!=m.original[index] or (j,index) in seen:
                raise ValueError("Conflicting cell record")
            seen.add((j,index));rows[j][index]=float(v) if m.dp else int(v)
        self.apply_many(rows,mode,phase,strict_kp=kp_doc)
        self.saved_edits=self.changes()
