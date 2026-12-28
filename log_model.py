"""Read-only recorded-log data and display geometry. Never contacts the ECU."""
from bisect import bisect_left,bisect_right
from dataclasses import dataclass
from datetime import datetime
import csv, math, re
from pathlib import Path
from can_parameters import ALL_FIELDS,ARCHIVED_FIELDS
from display_config import SERIES_BY_KEY

@dataclass(frozen=True)
class Channel:
    label:str
    unit:str
    color:str
    dp:int=1

CHANNELS={
    "rpm":Channel("Engine speed","rpm",SERIES_BY_KEY["rpm"][3],0),
    "tps":Channel("Throttle position","%",SERIES_BY_KEY["tps"][3]),
    "map":Channel("Manifold pressure","kPa",SERIES_BY_KEY["map"][3]),
    "ign":Channel("Ignition timing","°",SERIES_BY_KEY["ign"][3]),
    "stft":Channel("Short fuel trim","%",SERIES_BY_KEY["stft"][3]),
    "ltft":Channel("Long fuel trim","%",SERIES_BY_KEY["ltft"][3]),
    "ect":Channel("Coolant temperature","°C",SERIES_BY_KEY["ect"][3],0),
    "iat":Channel("Intake temperature","°C",SERIES_BY_KEY["iat"][3],0),
    "maf":Channel("Mass air flow","g/s",SERIES_BY_KEY["maf"][3]),
    "load":Channel("Engine load","%",SERIES_BY_KEY["load"][3]),
    "speed":Channel("Vehicle speed","km/h",SERIES_BY_KEY["speed"][3],0),
    "fuel_pressure":Channel("Fuel pressure","kPa","#e38cce"),
    "injector_duty":Channel("Injector duty cycle","%","#a7de76"),
    "injector_pw":Channel("Injector pulse width","ms","#e5ab70",3),
    "lambda":Channel("Lambda","λ","#b6ec85",3),
    "lambda2":Channel("Lambda bank 2","λ","#6cb8d4",3),
    "afr":Channel("Air/fuel ratio","AFR","#d9a7f2",2),
    "knock":Channel("Knock retard","°","#ef9a8a"),
    "lambda_target":Channel("Target Lambda","λ","#96af63",3),
    "oil_pressure":Channel("Oil pressure","kPa","#eaa14e"),
    "oil_temp":Channel("Oil temperature","°C","#f0ad80"),
    "egt":Channel("Exhaust gas temperature","°C","#d97d80",0),
    "ethanol":Channel("Ethanol content","%","#b4b9f4"),
    "torque_nm":Channel("Dyno torque","Nm","#ffac66"),
    "power_kw":Channel("Dyno power","kW","#7bd4bf"),
    "power_hp":Channel("Dyno power","hp","#81cfde"),
    "dyno_rpm":Channel("Dyno RPM","rpm","#90a4fa",0),
}
for _k,_f in {**ARCHIVED_FIELDS,**ALL_FIELDS}.items():
    if _k!="loop":CHANNELS.setdefault(_k,Channel(_f.label,_f.unit,_f.color,_f.dp))
PREFERRED=("rpm","tps","map","ign","fuel_pressure","injector_duty","injector_pw","lambda","lambda2","afr","stft","ltft")
ALIASES={
    "enginespeed":"rpm","enginerpm":"rpm","enginespeedrpm":"rpm",
    "throttleposition":"tps","throttlepositionpercent":"tps","throttle":"tps",
    "inletmanifoldpressure":"map","manifoldpressure":"map","mapkpa":"map","inletmanifoldpressurekpa":"map",
    "ignition":"ign","ignitiontiming":"ign","ignitiontimingbtdc":"ign",
    "fuelpressurekpa":"fuel_pressure","fuelpressure":"fuel_pressure",
    "fuelinjectorprimarydutycycle":"injector_duty","injectordutycycle":"injector_duty",
    "injectorpulsewidth":"injector_pw","exhaustlambdabank1":"lambda","exhaustlambdabank2":"lambda2",
    "lam":"lambda","lambdabank1":"lambda","lambdabank2":"lambda2",
    "coolanttemperature":"ect","intaketemperature":"iat","vehiclespeed":"speed",
}
MAX_ROWS=250_000
MAX_CHANNELS=256
MAX_FILE=100*1024*1024

def numeric(value):
    if isinstance(value,bool) or value is None:return None
    try:v=float(value)
    except (ValueError,TypeError,OverflowError):return None
    return v if math.isfinite(v) else None

def time_value(value):
    number=numeric(value)
    if number is not None:return number
    try:
        stamp=datetime.fromisoformat(str(value).strip().replace("Z","+00:00"))
        if stamp.tzinfo is None:
            # Naive time: differences must not depend on machine time zone.
            from datetime import timezone
            stamp=stamp.replace(tzinfo=timezone.utc)
        return stamp.timestamp()
    except (ValueError,TypeError,OverflowError,OSError):raise ValueError("Invalid or missing log timestamp.")

def canonical(header):
    normalized=re.sub(r"[^a-z0-9]","",header.lower())
    return next((key for key in CHANNELS if normalized==key.replace("_","")),ALIASES.get(normalized))

class LogData:
    def __init__(self,name="Current recording"):
        self.name=name;self.times=[];self.columns={};self.channels={};self.origin=None;self.sources=set()
    @property
    def duration(self):return self.times[-1] if self.times else 0.
    @property
    def count(self):return len(self.times)
    @property
    def source(self):
        if self.sources=={"simulation"}:return "Simulation"
        if any(s.startswith("simulation") for s in self.sources):return "Simulation / derived or mixed"
        if self.sources=={"ecu_obd"}:return "CAN read-only / Honda REF" if any(k.startswith("h_") for k in self.columns) else "OBD-II read-only"
        if self.sources:return "Mixed / imported sources"
        return "Imported / unlabelled"
    def append(self,row,t):
        t=numeric(t)
        if t is None:raise ValueError("Invalid log timestamp.")
        if self.origin is None:self.origin=t
        elapsed=t-self.origin
        if self.times and elapsed<self.times[-1]-1e-6:raise ValueError("Log timestamps must be chronological.")
        elapsed=max(0.,self.times[-1] if self.times else 0.,elapsed)
        for key,value in row.items():
            if key not in CHANNELS or key in self.columns or numeric(value) is None:continue
            self.columns[key]=[None]*len(self.times);self.channels[key]=CHANNELS[key]
        for key,values in self.columns.items():values.append(numeric(row.get(key)))
        self.times.append(elapsed)
        if row.get("source"):self.sources.add(str(row["source"]).strip().lower())
    def append_record(self,row):
        self.append(row,row.get("_t"))
    @classmethod
    def from_records(cls,rows,name="Current recording"):
        result=cls(name)
        for row in rows:result.append_record(row)
        return result
    @classmethod
    def from_csv(cls,path):
        path=Path(path)
        if path.stat().st_size>MAX_FILE:raise ValueError("CSV exceeds 100 MB.")
        result=cls(path.name)
        with path.open("r",encoding="utf-8-sig",newline="") as handle:
            reader=csv.DictReader(handle)
            if not reader.fieldnames:raise ValueError("CSV has no header.")
            headers={h.strip().lower():h for h in reader.fieldnames if h}
            time_header=next((headers[k] for k in ("elapsed_s","time_s","time [s]","time (s)","time","timestamp","stamp") if k in headers),None)
            if not time_header:raise ValueError("CSV must have elapsed_s, time or stamp.")
            columns={}
            for header in reader.fieldnames:
                key=canonical(header or "")
                if key and key not in columns:columns[key]=header
            if not columns:raise ValueError("No supported numeric data channels in CSV.")
            for i,row in enumerate(reader):
                if i>=MAX_ROWS:raise ValueError(f"CSV exceeds {MAX_ROWS:,} rows.")
                values={key:row.get(header) for key,header in columns.items()}
                if "source" in headers:values["source"]=row.get(headers["source"])
                result.append(values,time_value(row.get(time_header)))
        if not result.count or not result.channels:raise ValueError("CSV contains no usable data samples.")
        return result
    def nearest(self,t):
        if not self.times:return None
        i=bisect_left(self.times,t)
        if i==0:return 0
        if i==len(self.times):return i-1
        return i-1 if t-self.times[i-1]<=self.times[i]-t else i
    def bounds(self,start,end):
        return bisect_left(self.times,start),bisect_right(self.times,end)
    def stats(self,key,start,end):
        if key not in self.columns:return None
        i,j=self.bounds(start,end);values=[v for v in self.columns[key][i:j] if v is not None]
        if not values:return None
        return min(values),max(values),sum(values)/len(values)

def view_range(duration,start,span):
    total=max(.001,duration)
    span=max(min(.25,total),min(total,span))
    start=max(0.,min(total-span,start))
    return start,start+span

def pixel_runs(times,values,start,end,rect,gap=3.5,low=0.,high=1.):
    """Peak-preserving display reduction. Missing samples and gaps are not connected.
    Returns x/y point sequences only; does not alter or interpolate recorded values."""
    if end<=start or high<=low or not times:return []
    left,top,right,bottom=rect
    i=bisect_left(times,start);j=bisect_right(times,end)
    width=max(1,right-left);height=max(1,bottom-top)
    runs=[];points=[];bucket=[];last_column=None;previous=None
    def flush_bucket():
        if not bucket:return
        indices={0,len(bucket)-1,min(range(len(bucket)),key=lambda n:bucket[n][1]),max(range(len(bucket)),key=lambda n:bucket[n][1])}
        points.extend(bucket[n] for n in sorted(indices));bucket.clear()
    def flush_run():
        flush_bucket()
        if points:runs.append(tuple(points));points.clear()
    for n in range(i,j):
        value=values[n];t=times[n]
        if value is None or (previous is not None and t-previous>gap):
            flush_run();last_column=None
        if value is None:previous=None;continue
        x=left+(t-start)/(end-start)*width
        y=bottom-max(0.,min(1.,(value-low)/(high-low)))*height
        column=int((x-left)/2)
        if last_column is not None and column!=last_column:flush_bucket()
        bucket.append((x,y));last_column=column;previous=t
    flush_run()
    return runs
