"""Safe, JSON-friendly display definitions. No ECU or calibration settings."""
from copy import deepcopy
from math import isfinite
from can_parameters import ALL_FIELDS
from tuning_channels import EXTRA

DEFAULT_CHANNEL_COLOR="#ffffff"
TRACE_WIDTH=1

def channel_color(colors,key):
    return colors.get(key,DEFAULT_CHANNEL_COLOR)

METRICS=[("rpm","Engine RPM","rpm",0),("map","MAP","kPa",1),("tps","Throttle","%",1),
         ("ign","Ignition","°",1),("stft","STFT","%",1),("ect","Coolant","°C",0),
         ("ltft","LTFT","%",1),("maf","Air flow","g/s",1),("iat","Intake temp","°C",0),
         ("load","Engine load","%",1),("speed","Speed","km/h",0),("loop","Fuel loop","",0)]
SERIES=[("rpm","RPM",8000,"#f6b14e"),("map","MAP",255,"#38d1cd"),("tps","TPS",100,"#af92ff"),
        ("ign","Ignition",64,"#f17b9c"),("stft","STFT",100,"#62b0ff"),("ltft","LTFT",100,"#79d68b"),
        ("ect","ECT",150,"#ff886e"),("iat","IAT",100,"#f4cc70"),("maf","MAF",150,"#a395ff"),
        ("load","Load",100,"#a4dc7d"),("speed","Speed",250,"#5dc6fc")]
# Core widgets remain the default; all catalog fields are available in selectors.
BASE_METRICS=tuple(METRICS)
BASE_SERIES=tuple(SERIES)
BASE_SERIES_KEYS={s[0] for s in BASE_SERIES}
for k,f in ALL_FIELDS.items():
    if not any(m[0]==k for m in METRICS):
        METRICS.append((k,f.label,f.unit,f.dp))
        SERIES.append((k,f.label,max(abs(f.low),abs(f.high)),f.color))
for k,(title,unit,dp,low,high,color) in EXTRA.items():
    METRICS.append((k,title,unit,dp))
    SERIES.append((k,title,max(abs(low),abs(high)),color))
METRIC_BY_KEY={m[0]:m for m in METRICS}
SERIES_BY_KEY={s[0]:s for s in SERIES}
MAX_GROUPS=24;MAX_TABS=12;MAX_GRAPH_CHANNELS=24
KINDS=("Gauge","Horizontal bar","Vertical bar","Digital","Parameter","Status")
SIZES=("Small","Medium","Large")
SIGNED={"stft","ltft","ign"}
DEFAULT_GROUPS=[
    {"name":"Engine speed","channels":["rpm"]},
    {"name":"Air & load","channels":["map","tps"]},
    {"name":"Ignition & trims","channels":["ign","stft","ltft"]},
]
def widget(key,kind="Digital",size="Medium"):
    return {"key":key,"kind":kind,"size":size}
DEFAULT_TABS=[
    {"name":"Engine","widgets":[widget("rpm","Gauge","Large"),widget("map","Gauge"),widget("tps","Vertical bar"),widget("ign","Digital"),widget("ect","Horizontal bar"),widget("loop","Status","Small")]},
    {"name":"Fuel","widgets":[widget("stft","Horizontal bar"),widget("ltft","Horizontal bar"),widget("maf","Digital"),widget("loop","Status")]},
    {"name":"Temps","widgets":[widget("ect","Gauge"),widget("iat","Gauge"),widget("load","Horizontal bar"),widget("speed","Digital")]},
]
def name(value,fallback):
    return value.strip()[:40] if isinstance(value,str) and value.strip() else fallback
def groups(value):
    if not isinstance(value,list):return deepcopy(DEFAULT_GROUPS)
    out=[]
    for item in value[:MAX_GROUPS]:
        if not isinstance(item,dict):continue
        src=item.get("channels")
        if not isinstance(src,list):continue
        keys=list(dict.fromkeys(k for k in src if isinstance(k,str) and k in SERIES_BY_KEY))
        if keys:out.append({"name":name(item.get("name"),f"Group {len(out)+1}"),"channels":keys[:MAX_GRAPH_CHANNELS]})
    return out or deepcopy(DEFAULT_GROUPS)
def tabs(value):
    if not isinstance(value,list):return deepcopy(DEFAULT_TABS)
    out=[]
    for item in value[:MAX_TABS]:
        if not isinstance(item,dict) or not isinstance(item.get("widgets"),list):continue
        vals=[];seen=set()
        for w in item["widgets"][:len(METRICS)]:
            if not isinstance(w,dict):continue
            k=w.get("key")
            if not isinstance(k,str) or k not in METRIC_BY_KEY or k in seen:continue
            seen.add(k)
            kind=w.get("kind");kind=kind if kind in KINDS else "Digital"
            if k=="loop" and kind not in ("Digital","Parameter","Status"):kind="Status"
            if k!="loop" and kind=="Status":kind="Digital"
            size=w.get("size");size=size if size in SIZES else "Medium"
            vals.append(widget(k,kind,size))
        if vals:out.append({"name":name(item.get("name"),f"Tab {len(out)+1}"),"widgets":vals})
    return out or deepcopy(DEFAULT_TABS)
def limits(key):
    """Display scales, not ECU safety limits."""
    if key not in SERIES_BY_KEY:return None
    if key in EXTRA:return EXTRA[key][3:5]
    if key not in BASE_SERIES_KEYS:
        f=ALL_FIELDS[key];return (f.low,f.high)
    high=SERIES_BY_KEY[key][2]
    return (-high if key in SIGNED else 0,high)
def fraction(key,text):
    lim=limits(key)
    if not lim:return None
    try:v=float(text)
    except (ValueError,TypeError):return None
    if not isfinite(v):return None
    low,high=lim
    return max(0.,min(1.,(v-low)/(high-low)))
def scale_label(key):
    low,high=limits(key);unit=METRIC_BY_KEY[key][2]
    return f"{low:g}…{high:g} {unit}"
def native_group(keys):
    return bool(keys) and all((limits(k),METRIC_BY_KEY[k][2])==(limits(keys[0]),METRIC_BY_KEY[keys[0]][2]) for k in keys)
