"""Desktop preferences, no credentials or firmware stored here."""
import json, os, re, tempfile
from pathlib import Path
DEFAULT = {"theme":"Light","accent":"#1676d2","font":10,"face":"Segoe UI","heatmap":"Spectrum","sidebar":True,"telemetry":True,"plot":True,"plot_position":"Bottom","sidebar_width":220,"telemetry_width":270,"cell_font":9}
PALETTES={
 "Light":("#edf1f6","#ffffff","#f0f4f9","#d4dce7","#253347","#65758a","#1676d2","#168173","#b23c32"),
 "Soft Gray":("#dce1e7","#f2f4f7","#e3e8ee","#c4cdd8","#253347","#566478","#1676d2","#168173","#b23c32"),
 "Dark":("#10151a","#192129","#202a33","#35434d","#e3e9ed","#9bacb7","#f5ab57","#5bd1bf","#ff967f"),
}

def settings_path():
    return Path(os.environ.get("LOCALAPPDATA",str(Path.home()/".config")))/"AlonePerfs"/"Realtime Tuner"/"settings.json"

def normalize(data):
    out=dict(DEFAULT)
    for k,choices in {"theme":PALETTES,"heatmap":["Spectrum","Cool","Warm"],"plot_position":["Top","Bottom"],"face":["Segoe UI","Arial","Tahoma"]}.items():
        if data.get(k) in choices:out[k]=data[k]
    if isinstance(data.get("accent"),str) and re.fullmatch(r"#[0-9a-fA-F]{6}",data['accent']):out['accent']=data['accent']
    for k,lo,hi in [("font",9,13),("cell_font",7,13),("sidebar_width",170,360),("telemetry_width",220,380)]:
        if type(data.get(k)) is int:out[k]=max(lo,min(hi,data[k]))
    for k in ["sidebar","telemetry","plot"]:
        if type(data.get(k)) is bool:out[k]=data[k]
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
