"""Desktop preferences, no credentials or firmware stored here."""
import json, os, re, tempfile
import workspace_layout
from pathlib import Path
DEFAULT = {"theme":"Light","accent":"#1676d2","font":10,"face":"Segoe UI","heatmap":"Spectrum","sidebar":True,"telemetry":True,"plot":True,"plot_position":"Bottom","sidebar_width":220,"telemetry_width":270,"cell_font":9,"modern_chrome":True,"trace_color":"#FC1688","trace_delay_ms":0,"trace_hold_ms":650,"trace_enabled":True,"workspace":None,"workspace_profiles":{},"telemetry_signals":["rpm","map","tps","ign","stft","ect","ltft","maf","iat","load","speed","loop"],"auto_update":True,"auto_install":False}
PALETTES={
 "Light":("#eaf0f6","#ffffff","#edf3fa","#d8e1ed","#20324a","#687c93","#1676d2","#168173","#b23c32"),
 "Soft Gray":("#dce1e7","#f2f4f7","#e3e8ee","#c4cdd8","#253347","#566478","#1676d2","#168173","#b23c32"),
 "Dark":("#10151a","#192129","#202a33","#35434d","#e3e9ed","#9bacb7","#f5ab57","#5bd1bf","#ff967f"),
}

def settings_path():
    return Path(os.environ.get("LOCALAPPDATA",str(Path.home()/".config")))/"AlonePerfs"/"Realtime Tuner"/"settings.json"

def normalize(data):
    out=dict(DEFAULT)
    for k,choices in {"theme":PALETTES,"heatmap":["Spectrum","Cool","Warm"],"plot_position":["Top","Bottom"],"face":["Segoe UI","Arial","Tahoma"]}.items():
        if data.get(k) in choices:out[k]=data[k]
    for k in ("accent","trace_color"):
        if isinstance(data.get(k),str) and re.fullmatch(r"#[0-9a-fA-F]{6}",data[k]):out[k]=data[k]
    for k,lo,hi in [("font",9,13),("cell_font",7,13),("sidebar_width",170,360),("telemetry_width",220,380),("trace_delay_ms",0,2000),("trace_hold_ms",100,5000)]:
        if type(data.get(k)) is int:out[k]=max(lo,min(hi,data[k]))
    for k in ["sidebar","telemetry","plot","modern_chrome","trace_enabled","auto_update","auto_install"]:
        if type(data.get(k)) is bool:out[k]=data[k]
    out["workspace"]=workspace_layout.normalize(data.get("workspace"))
    profiles=data.get("workspace_profiles")
    if isinstance(profiles,dict):
        out["workspace_profiles"]={k:workspace_layout.normalize(v) for k,v in list(profiles.items())[:20] if isinstance(k,str) and 0<len(k)<=40 and workspace_layout.normalize(v)}
    signals=data.get("telemetry_signals")
    if isinstance(signals,list):
        selected=[k for k in DEFAULT["telemetry_signals"] if k in signals]
        if selected:out["telemetry_signals"]=selected
    if out["workspace"]:
        for flag,panel in (("sidebar","explorer"),("telemetry","telemetry"),("plot","graph")):out[flag]=out["workspace"][panel] is not None
    return out

def load(path=None):
    try:return normalize(json.loads((path or settings_path()).read_text(encoding="utf-8")))
    except (OSError,ValueError,TypeError,AttributeError):return dict(DEFAULT)

def save(data,path=None):
    path=path or settings_path();path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as f:
        temp=Path(f.name);json.dump(normalize(data),f,indent=2)
    try:os.replace(temp,path)
    finally:
        if temp.exists():temp.unlink()
