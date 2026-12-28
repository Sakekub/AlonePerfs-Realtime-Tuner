"""Desktop preferences, no credentials or firmware stored here."""
import json, os, re, tempfile
import workspace_layout
from pathlib import Path
DEFAULT = {"theme":"Light","accent":"#1676d2","font":10,"face":"Segoe UI","heatmap":"Spectrum","sidebar":True,"telemetry":True,"plot":True,"plot_position":"Bottom","sidebar_width":208,"telemetry_width":300,"cell_font":10,"modern_chrome":True,"trace_color":"#F7FF36","trace_delay_ms":0,"trace_hold_ms":650,"trace_enabled":True,"workspace":None,"custom_workspace":None,"explorer_collapsed":False,"workspace_profiles":{},"telemetry_signals":["rpm","map","tps","ign","stft","ect","ltft","maf","iat","load","speed","loop"],"auto_update":True,"auto_install":False,"layout_revision":2,"active_page":"Tuning","plot_fps":60,"plot_window_s":10}
PALETTES={
 "Light":("#e9eef5","#ffffff","#f3f6fa","#d7e0ec","#14263c","#596c82","#1676d2","#087c69","#b23c32"),
 "Soft Gray":("#dce1e7","#f2f4f7","#e3e8ee","#c4cdd8","#253347","#566478","#1676d2","#168173","#b23c32"),
 "Dark":("#101720","#1b2634","#233244","#3a4b60","#edf4fb","#a1b2c6","#f5ab57","#5bd1bf","#ff967f"),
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
    out["explorer_collapsed"]=False
    for k in ["sidebar","telemetry","plot","modern_chrome","trace_enabled","auto_update","auto_install","explorer_collapsed"]:
        if type(data.get(k)) is bool:out[k]=data[k]
    out["workspace"]=workspace_layout.normalize(data.get("workspace"))
    out["custom_workspace"]=workspace_layout.normalize(data.get("custom_workspace"))
    profiles=data.get("workspace_profiles")
    if isinstance(profiles,dict):
        out["workspace_profiles"]={k:workspace_layout.normalize(v) for k,v in list(profiles.items())[:20] if isinstance(k,str) and 0<len(k)<=40 and workspace_layout.normalize(v)}
        if "Custom" in out["workspace_profiles"]:
            # Prior builds allowed a named profile called Custom. Keep it under a unique name.
            name="Custom (saved)";i=2
            while name in out["workspace_profiles"]:name=f"Custom (saved {i})";i+=1
            out["workspace_profiles"][name]=out["workspace_profiles"].pop("Custom")
    # Old custom layouts remain available, but a fresh tuning workspace is shown
    # after updating from v0.5.0 (which could squeeze full-width telemetry).
    if data.get("layout_revision")!=2 and out["workspace"]:
        if len(out["workspace_profiles"])<20:
            name="Previous layout";i=2
            while name in out["workspace_profiles"]:name=f"Previous layout {i}";i+=1
            out["workspace_profiles"][name]=out["workspace"]
        out.update(workspace=None,sidebar=True,telemetry=True,plot=True,plot_position="Bottom")
    elif isinstance(data.get("active_page"),str):
        page=data["active_page"]
        out["active_page"]=page if page in ("Tuning","Datalog","Dyno","Wide map","Full table","Custom") or page in out["workspace_profiles"] else "Custom"
    if out["active_page"]=="Custom":
        if out["workspace"]:out["custom_workspace"]=workspace_layout.normalize(out["workspace"])
        else:out["active_page"]="Tuning"
    signals=data.get("telemetry_signals")
    if isinstance(signals,list):
        selected=[k for k in DEFAULT["telemetry_signals"] if k in signals]
        if selected:out["telemetry_signals"]=selected
    if out["workspace"]:
        for flag,panel in (("sidebar","explorer"),("telemetry","telemetry"),("plot","graph")):out[flag]=out["workspace"][panel] is not None
    for k,allowed in (("plot_fps",(30,45,60)),("plot_window_s",(5,10,20))):
        if type(data.get(k)) is int and data[k] in allowed:out[k]=data[k]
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
