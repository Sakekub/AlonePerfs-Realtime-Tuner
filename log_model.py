"""Read-only recorded-log data and display geometry. Never contacts the ECU."""
from bisect import bisect_left,bisect_right
from dataclasses import dataclass
from datetime import datetime
import csv, math, re
from pathlib import Path
from zipfile import ZipFile
from io import TextIOWrapper
from can_parameters import ALL_FIELDS,ARCHIVED_FIELDS
from display_config import SERIES_BY_KEY
from tuning_channels import EXTRA,LOG_NAMES,duty_estimate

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
    "maf_voltage":Channel("MAF Voltage (AFM)","V","#bb67ff",3),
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
for _k,(_label,_unit,_dp,_,_,_color) in EXTRA.items():
    CHANNELS.setdefault(_k,Channel(_label,_unit,_color,_dp))
for _k,_f in {**ARCHIVED_FIELDS,**ALL_FIELDS}.items():
    if _k!="loop":CHANNELS.setdefault(_k,Channel(_f.label,_f.unit,_f.color,_f.dp))
PREFERRED=("rpm","tps","map","ign","fuel_pressure","injector_duty","injector_pw","lambda","lambda2","afr","stft","ltft")
ALIASES={
    "rpmrpm":"rpm","enginerpmne":"rpm","throttlepositionabsth":"tps","timing":"ign",
    "ignitiontimingig":"ign","injectorpulsetout":"injector_pw","injectorpulsetoutms":"injector_pw",
    "tout":"injector_pw","injectordutyduty":"injector_duty","targetlambdacmdeqrat":"lambda_target",
    "targetlambda":"lambda_target","lambdalambda":"lambda","mafvoltageafm":"maf_voltage",
    "mafvoltageafmv":"maf_voltage","afm":"maf_voltage","mapmap":"map","vehiclespeedvsp":"speed",
    "coolanttempect":"ect","coolant":"ect","volt":"battery_v","airflow":"maf",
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
ALIASES.update(LOG_NAMES)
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
    return _HEADERS.get(normalized)

_HEADERS={**ALIASES,**{key.replace("_",""):key for key in CHANNELS}}

DUTY_SOURCE="Estimated from RPM and PW, one injection per 720°"

class LogData:
    def __init__(self,name="Current recording"):
        self._bins=None;self._spans={};self.origins={};self.name=name;self.times=[];self.columns={};self.channels={};self.origin=None;self.sources=set()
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
        # Extend any already indexed channels without rescanning the entire recording.
        i=len(self.times)
        for key,spans in self._spans.items():
            if self.columns[key][-1] is None:continue
            if spans and spans[-1][1]==i and elapsed-self.times[-1]<=3.5:
                spans[-1]=(spans[-1][0],i+1)
            else:spans.append((i,i+1))
        self._bins=None
        self.times.append(elapsed)
        if row.get("source"):self.sources.add(str(row["source"]).strip().lower())
    def append_record(self,row):
        # Live append must also work after the initial snapshot. Never fill
        # missing samples in the measured channel or modify the source event.
        if ("injector_pw" in row and "injector_duty" not in self.columns
                and numeric(row.get("injector_duty")) is None and "injector_duty_est" not in row):
            value=duty_estimate(numeric(row.get("rpm")),numeric(row["injector_pw"]))
            if value is not None:
                row=dict(row,injector_duty_est=value)
                self.origins["injector_duty_est"]=DUTY_SOURCE
        self.append(row,row.get("_t"))
    @classmethod
    def from_records(cls,rows,name="Current recording"):
        result=cls(name)
        for row in rows:result.append(row,row.get("_t"))
        result.estimate_duty()
        return result
    @classmethod
    def from_csv(cls,path):
        path=Path(path)
        if path.stat().st_size>MAX_FILE:raise ValueError("CSV exceeds 100 MB.")
        with path.open("r",encoding="utf-8-sig",newline="") as handle:
            return cls.from_stream(handle,path.name)

    @classmethod
    def from_zip(cls,path,member):
        # Stream exactly one chosen CSV. Never use archive member names as filesystem paths.
        if Path(path).stat().st_size>MAX_FILE:raise ValueError("Log archive exceeds 100 MB.")
        with ZipFile(path) as archive:
            item=archive.getinfo(member)
            if item.is_dir() or not member.lower().endswith(".csv") or item.file_size>MAX_FILE:
                raise ValueError("Choose a CSV smaller than 100 MB.")
            with archive.open(item) as raw,TextIOWrapper(raw,encoding="utf-8-sig",newline="") as handle:
                return cls.from_stream(handle,member.rsplit("/",1)[-1])

    @classmethod
    def from_stream(cls,handle,name):
        result=cls(name)
        reader=csv.DictReader(handle)
        if not reader.fieldnames:raise ValueError("CSV has no header.")
        headers={h.strip().lower():h for h in reader.fieldnames if h}
        time_header=next((headers[k] for k in ("elapsed_s","time_s","time [s]","time (s)","time","time_ms","time [ms]","timestamp","stamp") if k in headers),None)
        if not time_header:raise ValueError("CSV must have elapsed_s, time or stamp.")
        columns={}
        for header in reader.fieldnames:
            key=canonical(header or "")
            if key:columns.setdefault(key,[]).append(header)
        # Prefer the Honda group from the logger, then the native key, then other
        # labels. Pick an entire source column, never fill its dropouts from a
        # different sensor. Empty template columns must not mask a real channel.
        for key,choices in columns.items():
            choices.sort(key=lambda h:0 if h.strip().upper().startswith("H.") else 1 if h.strip().lower()==key else 2)
        pending={key:choices for key,choices in columns.items() if len(choices)>1}
        fallback={key:{} for key in pending}
        best={key:opts[0] for key,opts in columns.items()}
        if not columns:raise ValueError("No supported numeric data channels in CSV.")
        for i,row in enumerate(reader):
            if i>=MAX_ROWS:raise ValueError(f"CSV exceeds {MAX_ROWS:,} rows.")
            values={key:row.get(header) for key,header in best.items()}
            for key,options in tuple(pending.items()):
                if numeric(values[key]) is not None:
                    pending.pop(key);fallback.pop(key)
                    continue
                for alt in options[1:]:
                    value=numeric(row.get(alt))
                    if value is not None:fallback[key].setdefault(alt,[]).append((i,value))
            if "source" in headers:values["source"]=row.get(headers["source"])
            t=time_value(row.get(time_header))
            result.append(values,t/1000 if time_header.strip().lower() in ("time_ms","time [ms]") else t)
        for key,options in pending.items():
            alt=next((h for h in options if h in fallback[key]),None)
            if not alt:continue
            best[key]=alt
            result.channels[key]=CHANNELS[key]
            result.columns[key]=[None]*result.count
            for i,v in fallback[key][alt]:result.columns[key][i]=v
        result.origins={k:best[k] for k in result.columns}
        result.estimate_duty()
        if not result.count or not result.channels:raise ValueError("CSV contains no usable data samples.")
        return result
    def estimate_duty(self):
        if "injector_duty" in self.columns or "injector_duty_est" in self.columns:return
        if not {"rpm","injector_pw"}<=self.columns.keys():return
        duty=[duty_estimate(r,p) for r,p in zip(self.columns["rpm"],self.columns["injector_pw"])]
        if any(v is not None for v in duty):
            self.columns["injector_duty_est"]=duty
            self.channels["injector_duty_est"]=CHANNELS["injector_duty_est"]
            self.origins["injector_duty_est"]=DUTY_SOURCE

    def nearest(self,t):
        if not self.times:return None
        i=bisect_left(self.times,t)
        if i==0:return 0
        if i==len(self.times):return i-1
        return i-1 if t-self.times[i-1]<=self.times[i]-t else i
    def bounds(self,start,end):
        return bisect_left(self.times,start),bisect_right(self.times,end)
    def plot_runs(self,key,start,end,rect,low,high):
        # Reuse gap boundaries as the view pans. Preserve sparse log holes.
        if key not in self._spans:
            spans=[]
            first=None
            for i,v in enumerate(self.columns[key]):
                if first is not None and (v is None or self.times[i]-self.times[i-1]>3.5):
                    spans.append((first,i));first=None
                if v is not None and first is None:first=i
            if first is not None:spans.append((first,self.count))
            self._spans[key]=spans
        width=max(1,rect[2]-rect[0])
        token=(start,end,width)
        if self._bins is None or self._bins[0]!=token:
            self._bins=(token,time_bins(self.times,start,end,width))
        return reduced_paths(self.times,self.columns[key],self._spans[key],start,end,rect,low,high,self._bins[1])

    def stats(self,key,start,end):
        if key not in self.columns:return None
        i,j=self.bounds(start,end)
        values=self.columns[key][i:j]
        if None in values:values=[v for v in values if v is not None]
        if not values:return None
        return min(values),max(values),sum(values)/len(values)

def view_range(duration,start,span):
    total=max(.001,duration)
    span=max(min(.25,total),min(total,span))
    start=max(0.,min(total-span,start))
    return start,start+span

def reveal_time(duration,start,end,t):
    """Keep the cursor visible when stepping, without jumping half a screen."""
    span=end-start
    if t<start:return view_range(duration,t,span)
    if t>end:return view_range(duration,t-span,span)
    return start,end


def time_jump(data,index,span,direction):
    """Move about a tenth of the visible range, at least one recorded sample."""
    if not data.count:return None
    if index is None:index=data.count-1
    target=data.nearest(data.times[index]+direction*span*.1)
    if direction<0:return max(0,min(index-1,target))
    return min(data.count-1,max(index+1,target))


def time_bins(times,start,end,width):
    """All channels in a viewport share these chronological pixel boundaries."""
    i=bisect_left(times,start);j=bisect_right(times,end)
    stops=[]
    if end>start and j-i>width:
        a=i;sx=width/(end-start)
        while a<j:
            column=int((times[a]-start)*sx/2)
            a=bisect_left(times,start+(column+1)*2/sx,a+1,j)
            stops.append(a)
    return i,j,stops

def reduced_paths(times,values,spans,start,end,rect,low,high,bins=None):
    """Keep first, last, min and max samples per two pixels in time order."""
    if end<=start or high<=low or not times:return []
    left,top,right,bottom=rect
    width=max(1,right-left);height=max(1,bottom-top)
    sx=width/(end-start);sy=height/(high-low)
    i,j,stops=bins or time_bins(times,start,end,width)
    paths=[]
    first=max(0,bisect_right(spans,(i,len(times)+1))-1)
    for index in range(first,len(spans)):
        begin,stop=spans[index]
        if begin>=j:break
        a=max(i,begin);b=min(j,stop)
        if a>=b:continue
        if b-a<=width:
            ids=range(a,b)
        else:
            ids=[]
            pos=bisect_right(stops,a)
            while a<b:
                after=min(b,stops[pos]);pos+=1
                if after-a<=4:ids.extend(range(a,after))
                else:
                    vals=values[a:after]
                    lo=a+vals.index(min(vals));hi=a+vals.index(max(vals))
                    ids.append(a)
                    if lo>hi:lo,hi=hi,lo
                    if a<lo<after-1:ids.append(lo)
                    if lo!=hi and a<hi<after-1:ids.append(hi)
                    ids.append(after-1)
                a=after
        run=[]
        for n in ids:
            v=values[n]
            y=bottom if v<=low else top if v>=high else bottom-(v-low)*sy
            run.append((left+(times[n]-start)*sx,y))
        if run:paths.append(tuple(run))
    return paths

def pixel_runs(times,values,start,end,rect,gap=3.5,low=0.,high=1.):
    """One-shot trace reduction including missing values and time gaps."""
    spans=[]
    first=None
    for i,v in enumerate(values):
        if first is not None and (v is None or times[i]-times[i-1]>gap):
            spans.append((first,i));first=None
        if v is not None and first is None:first=i
    if first is not None:spans.append((first,len(values)))
    return reduced_paths(times,values,spans,start,end,rect,low,high)
