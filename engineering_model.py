"""Offline engineering analysis for recorded data; no ECU/CAN transmit code."""
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
import csv, math, statistics
from pathlib import Path
from log_model import LogData, CHANNELS

def num(v):
    try:
        v=float(v)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError,OverflowError):return None

def axis(values):
    values=tuple(float(x) for x in values)
    if not 2<=len(values)<=64 or any(not math.isfinite(x) for x in values) or any(b<=a for a,b in zip(values,values[1:])):
        raise ValueError("Axes must contain 2–64 finite, increasing values")
    return values

def nearest(centers,v):
    if v is None or not centers[0]<=v<=centers[-1]:return None
    i=bisect_left(centers,v)
    if i==0:return 0
    if i==len(centers):return i-1
    return i-1 if v-centers[i-1]<=centers[i]-v else i

@dataclass(frozen=True)
class GridResult:
    x:tuple
    y:tuple
    cells:tuple # tuple of dicts in row-major order
    accepted:int
    skipped:int
    counts:dict
    kind:str
    source:str

def analyze(log,x,y,kind="mixture",min_hits=5,max_suggestion=5.0,min_tps=0.0,settle=0.0):
    """Nearest-axis binning, not ECU interpolation. Missing/out-of-domain omitted.
    Requires measured Lambda and recorded lambda_target for mixture suggestions.
    Never applies changes to a firmware file. Knock uses logged knock retard only.
    """
    x,y=axis(x),axis(y)
    if kind not in ("mixture","knock","hits"):raise ValueError("Unknown analysis")
    if not math.isfinite(max_suggestion) or not 0<max_suggestion<=20 or not 1<=min_hits<=10000 or not 0<=min_tps<=100 or not 0<=settle<=5:
        raise ValueError("Invalid analysis options")
    required={"rpm","map"}|({"lambda","lambda_target"} if kind=="mixture" else {"knock"} if kind=="knock" else set())
    if min_tps>0 or settle>0:required.add("tps")
    missing=required-set(log.columns)
    if missing:raise ValueError("Missing required recorded channels: "+", ".join(sorted(missing)))
    n=log.count
    # Ensure chronological time and consistent columns before analysis.
    if any(len(log.columns[k])!=n for k in required):raise ValueError("Log columns inconsistent")
    bins=defaultdict(list);counts=defaultdict(int)
    last_tps=None;last_change=None
    col=log.columns
    for i,t in enumerate(log.times):
        vals={k:num(col[k][i]) for k in required}
        if any(v is None for v in vals.values()):
            counts["missing"]+=1
            if "tps" in required:last_tps=last_change=None
            continue
        if "tps" in vals:
            tps=vals["tps"]
            if not 0<=tps<=100:counts["invalid"]+=1;continue
            if last_tps is None or abs(tps-last_tps)>3:last_change=t
            last_tps=tps
            if tps<min_tps or (settle and last_change is not None and t-last_change<settle):
                counts["filtered"]+=1;continue
        c,r=nearest(x,vals["rpm"]),nearest(y,vals["map"])
        if c is None or r is None:counts["outside_axes"]+=1;continue
        if kind=="mixture":
            actual,target=vals["lambda"],vals["lambda_target"]
            if not (.4<=actual<=2 and .4<=target<=2):counts["invalid"]+=1;continue
            value=actual/target*100-100
        elif kind=="knock":
            value=vals["knock"]
            if not 0<=value<=90:counts["invalid"]+=1;continue
        else:value=1.
        bins[r*len(x)+c].append(value)
    cells=[]
    for i in range(len(x)*len(y)):
        v=bins[i];ncell=len(v)
        mean=statistics.mean(v) if v else None
        median=statistics.median(v) if v else None
        # Limit each suggested *offline* change and use median to reduce outliers.
        suggestion=max(-max_suggestion,min(max_suggestion,median)) if kind=="mixture" and ncell>=min_hits else None
        cells.append(dict(hits=ncell,mean=mean,median=median,min=min(v) if v else None,max=max(v) if v else None,
                          suggestion=suggestion,qualified=ncell>=min_hits))
    accepted=sum(len(v) for v in bins.values())
    return GridResult(x,y,tuple(cells),accepted,n-accepted,dict(counts),kind,log.source)

def export_grid(path,result):
    with Path(path).open("x",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(["sample_source","analysis","rpm","map_kpa","hits","mean","median","min","max","suggestion_pct","qualified"])
        for i,c in enumerate(result.cells):
            w.writerow([result.source,result.kind,result.x[i%len(result.x)],result.y[i//len(result.x)],c["hits"],c["mean"],c["median"],c["min"],c["max"],c["suggestion"],c["qualified"]])

def map_compare(m,other=None):
    vals=m.original if other is None else other.cells
    if other is not None and (m.x!=other.x or m.y!=other.y or m.unit!=other.unit or m.bits!=other.bits):
        raise ValueError("Compare requires identical map axes, units and bit format")
    if len(vals)!=len(m.cells):raise ValueError("Map shape mismatch")
    return [None if num(a) is None or num(b) is None else b-a for a,b in zip(vals,m.cells)]

def smooth(m,indices,strength=.5):
    if not 0<=strength<=1:raise ValueError("Invalid strength")
    result={}
    for i in set(indices):
        if not 0<=i<len(m.cells):raise ValueError("Index out of bounds")
        r,c=divmod(i,m.cols);v=num(m.cells[i])
        # Blank pulse-width cells must not turn into fabricated calibration.
        if v is None or (m.id.startswith("pw") and v<=0):continue
        n=[]
        for rr,cc in ((r-1,c),(r+1,c),(r,c-1),(r,c+1)):
            if 0<=rr<m.rows and 0<=cc<m.cols:
                a=num(m.cells[rr*m.cols+cc])
                if a is not None and (not m.id.startswith("pw") or a>0):n.append(a)
        if n:result[i]=v+(statistics.mean(n)-v)*strength
    return result

def merge_logs(base,external,offset,tolerance,channels):
    """Align timestamps relative to each file start plus explicit user offset.
    Nearest actual sample within tolerance only. Never fill absent measurements.
    Duplicated output channels are refused instead of overwritten.
    """
    offset,tolerance=float(offset),float(tolerance)
    if not math.isfinite(offset) or not math.isfinite(tolerance) or not 0<tolerance<=5:raise ValueError("Invalid sync offset/tolerance")
    channels=list(dict.fromkeys(channels))
    if not channels or any(k not in external.columns or k in base.columns for k in channels):raise ValueError("Select external-only channels; no overwrite")
    if not base.count or not external.count:raise ValueError("Both logs must have samples")
    out=LogData(base.name+" + "+external.name);out.origin=0.;out.times=base.times[:]
    out.columns={k:v[:] for k,v in base.columns.items()};out.channels=base.channels.copy()
    out.sources=base.sources|external.sources|{"external_aligned"}
    times=[x+offset for x in external.times];matched=0
    for k in channels:out.columns[k]=[];out.channels[k]=CHANNELS[k]
    for t in base.times:
        j=bisect_left(times,t)
        options=[i for i in (j-1,j) if 0<=i<len(times)]
        i=min(options,key=lambda i:abs(times[i]-t)) if options else None
        ok=i is not None and abs(times[i]-t)<=tolerance
        if ok:matched+=1
        for k in channels:out.columns[k].append(external.columns[k][i] if ok else None)
    return out,matched

def export_log(path,log):
    keys=list(log.columns)
    with Path(path).open("x",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(["elapsed_s","source",*keys])
        for i,t in enumerate(log.times):
            # Preserve explicit provenance; mixed/imported is never real ECU proof.
            w.writerow([t,"simulation" if log.sources=={"simulation"} else "simulation_derived" if any(s.startswith("simulation") for s in log.sources) else "imported_aligned",*(log.columns[k][i] for k in keys)])

@dataclass(frozen=True)
class CanField:
    can_id:int
    start:int
    size:int
    endian:str
    signed:bool
    scale:float
    offset:float
    channel:str
    def __post_init__(self):
        if not 0<=self.can_id<=0x1FFFFFFF or not 0<=self.start<=7 or not 1<=self.size<=8-self.start or self.endian not in ("little","big") or self.channel not in CHANNELS or not math.isfinite(self.scale) or not math.isfinite(self.offset):
            raise ValueError("Invalid CAN field; require explicit verified byte layout")
    def decode(self,payload):
        if self.start+self.size>len(payload):return None
        return num(int.from_bytes(payload[self.start:self.start+self.size],self.endian,signed=self.signed)*self.scale+self.offset)

def decode_can_csv(path,field):
    """Decode only user-supplied classic CAN capture; no driver, bus or requests."""
    p=Path(path)
    if p.stat().st_size>100*1024*1024:raise ValueError("Capture too large")
    out=LogData(p.name+" decoded");last=None
    with p.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or not {"elapsed_s","can_id","data_hex"}.issubset(reader.fieldnames):raise ValueError("Require elapsed_s,can_id,data_hex headers; CAN ID hex")
        for n,row in enumerate(reader):
            if n>=250000:raise ValueError("Capture exceeds 250,000 frames")
            t=num(row["elapsed_s"])
            if t is None or (last is not None and t<last):raise ValueError("Invalid timestamp order")
            last=t
            if out.origin is None:out.origin=t
            try:cid=int(row["can_id"],16);payload=bytes.fromhex(row["data_hex"])
            except (ValueError,TypeError):raise ValueError("Invalid CAN ID or frame bytes")
            if not 0<=cid<=0x1FFFFFFF or not 1<=len(payload)<=8:raise ValueError("Invalid classic CAN frame")
            if cid==field.can_id:out.append({field.channel:field.decode(payload),"source":"decoded_external_can"},t)
    if not out.count:raise ValueError("No matching frames")
    return out

def afr_to_lambda(log,stoich):
    """Convert only explicitly recorded AFR using the operator-supplied fuel basis."""
    stoich=float(stoich)
    if not math.isfinite(stoich) or not 5<=stoich<=25:raise ValueError("Specify a verified AFR stoichiometric basis")
    if "afr" not in log.columns or "lambda" in log.columns:raise ValueError("Require AFR channel and no existing measured Lambda")
    out=LogData(log.name+" (AFR converted)");out.times=log.times[:];out.origin=log.origin
    out.columns={k:v[:] for k,v in log.columns.items()};out.channels=log.channels.copy();out.sources=log.sources|{"afr_conversion"}
    out.columns["lambda"]=[v/stoich if v is not None and v>0 else None for v in log.columns["afr"]];out.channels["lambda"]=CHANNELS["lambda"]
    return out

def suggested_demo_cells(result,m):
    if result.kind!="mixture" or tuple(m.x)!=result.x or tuple(m.y)!=result.y:
        raise ValueError("Analysis axes must exactly match current demo fuel map")
    if not (m.id.startswith("pw") or m.id.startswith("fuel")):raise ValueError("Only demo fuel maps can receive review suggestions")
    out={}
    for i,c in enumerate(result.cells):
        v=num(m.cells[i]);correction=c["suggestion"]
        if v is None or v<=0 or correction is None:continue
        out[i]=v*(1+correction/100)
    return out
