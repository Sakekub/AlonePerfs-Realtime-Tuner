"""Desktop preferences, no credentials or firmware stored here."""
import json, os, re, sys, tempfile
from collections import namedtuple
import studio_colors as theme_ui
import workspace_layout
import display_config
from timeplot import normalize_layouts
from log_model import CHANNELS as LOG_CHANNELS
from font_style import SPORT
from can_parameters import profile_list
from build_info import DRAFT
from pathlib import Path
DEFAULT = {"plot_signals":["rpm","map","tps"],"log_layouts":{},"log_layout":"Auto","channel_colors":{},"family_explorer_collapsed":False,"hidden_workspaces":[],"show_workspace_button":True,"graph_splits":{},"theme":"Track Black","accent":theme_ui.PRIMARY,"map_accent":"#187db5","font":9,"face":SPORT,"heatmap":"Spectrum","sidebar":True,"telemetry":True,"plot":True,"plot_position":"Bottom","sidebar_width":208,"telemetry_width":300,"cell_font":11,"modern_chrome":False,"trace_color":"#F7FF36","trace_delay_ms":0,"trace_hold_ms":650,"trace_enabled":True,"workspace":None,"custom_workspace":None,"explorer_collapsed":False,"workspace_profiles":{},"telemetry_signals":["rpm","map","tps","ign","stft","ect","ltft","maf","iat","load","speed","loop"],"auto_update":True,"auto_install":False,"layout_revision":2,"runtime_style":"Hybrid","density":"Compact FHD","runtime_collapsed":False,"datalog_collapsed":False,"active_page":"Tuning","plot_fps":60,"plot_window_s":10,"cell_zoom":100,"graph_mode":"Auto","family_view":"Stack","graph_groups":display_config.DEFAULT_GROUPS,"runtime_tabs":display_config.DEFAULT_TABS,"runtime_tab":0,"j040_auto":True,"engine_ref_auto":False,"honda_profiles":[]}
MAP_TRACK_BLACK=("#000000","#0c1117","#17222d","#273341","#edf5fd","#9fb1c4","#187db5","#43e1c0","#ff9985")
PALETTES={
 "Track Black":theme_ui.TRACK_BLACK,
 "Track Hybrid":("#0b1119","#141e29","#202f3d","#304354","#f2f6fa","#a0b3c3","#187db5","#54dab4","#ffa38f"),
 "Light":("#e9eef5","#ffffff","#f3f6fa","#d7e0ec","#14263c","#596c82","#1676d2","#087c69","#b23c32"),
 "Soft Gray":("#dce1e7","#f2f4f7","#e3e8ee","#c4cdd8","#253347","#566478","#1676d2","#168173","#b23c32"),
 "Dark":("#101720","#1b2634","#233244","#3a4b60","#edf4fb","#a1b2c6","#f5ab57","#5bd1bf","#ff967f"),
}

# Map colors do not follow the new dashboard. Both the table and the surface
# keep their original backgrounds, axes, trace, mesh, and selection colors.
MapPalette = namedtuple("MapPalette","bg panel card line fg muted accent readout error")

def map_palette(cfg):
    base=MAP_TRACK_BLACK if cfg["theme"]=="Track Black" else PALETTES[cfg["theme"]]
    return MapPalette(*base)._replace(accent=cfg.get("map_accent",cfg["accent"]))

def program_directory():
    # A bundled module can live in _internal or a temporary extraction folder.
    # The executable stays in the install directory, even when the updater launches it.
    entry = sys.executable if getattr(sys, "frozen", False) else __file__
    return Path(entry).resolve().parent

def settings_path():
    return program_directory() / "Settings" / "settings.json"

def user_data_dir():
    """Keep the existing log, workshop and recovery locations independent of settings."""
    local = Path(os.environ.get("LOCALAPPDATA", str(Path.home()/".config")))
    return local / "AlonePerfs" / ("Realtime Studio Draft" if DRAFT else "Realtime Tuner")

def normalize(data):
    out=dict(DEFAULT)
    out["log_layouts"]=normalize_layouts(data.get("log_layouts"))
    active=data.get("log_layout")
    if isinstance(active,str) and active in out["log_layouts"]:out["log_layout"]=active
    colors=data.get("channel_colors")
    # Store just overrides, keyed by the stable channel ID (including log-only signals).
    out["channel_colors"]={k:v.lower() for k,v in colors.items()
                           if (k in display_config.METRIC_BY_KEY or k in LOG_CHANNELS)
                           and isinstance(v,str) and re.fullmatch(r"#[0-9a-fA-F]{6}",v)
                           and v.lower()!=display_config.DEFAULT_CHANNEL_COLOR} if isinstance(colors,dict) else {}
    splits=data.get("graph_splits")
    out["graph_splits"]={k:v for k,v in splits.items() if isinstance(k,str) and len(k)<=120
                         and k.startswith(("width/","height/")) and type(v) in (int,float) and 0<v<1} if isinstance(splits,dict) else {}
    for k,choices in {"theme":PALETTES,"heatmap":["Spectrum","Cool","Warm"],"plot_position":["Top","Bottom"],"runtime_style":["Parameter List","Hybrid","Custom"],"density":["Compact FHD","Comfort"],"graph_mode":["Auto","Stacked","Overlay","Groups"],"family_view":["2D","Stack","Split","3D"]}.items():
        if data.get(k) in choices:out[k]=data[k]
    # Migrate the retired tile formats without changing saved channel choices.
    old_style={"Digital":"Parameter List","Compact":"Parameter List","Bar":"Hybrid"}
    if data.get("runtime_style") in old_style:out["runtime_style"]=old_style[data["runtime_style"]]
    for k in ("accent","trace_color","map_accent"):
        if isinstance(data.get(k),str) and re.fullmatch(r"#[0-9a-fA-F]{6}",data[k]):out[k]=data[k]
    # Previous versions stored one accent for both the controls and the map.
    # Preserve that value on the map, including user-defined colors.
    if "map_accent" not in data and isinstance(data.get("accent"),str) and re.fullmatch(r"#[0-9a-fA-F]{6}",data["accent"]):
        out["map_accent"]=out["accent"]
        if out["theme"]=="Track Black" and out["accent"].lower() in ("#187db5","#1369bf"):
            out["accent"]=theme_ui.PRIMARY
    for k,lo,hi in [("font",9,13),("cell_font",7,13),("sidebar_width",170,360),("telemetry_width",220,380),("trace_delay_ms",0,2000),("trace_hold_ms",100,5000)]:
        if type(data.get(k)) is int:out[k]=max(lo,min(hi,data[k]))
    if "density" not in data:
        if data.get("font")==10:out["font"]=9
        if data.get("cell_font")==10:out["cell_font"]=9
    for k in ["show_workspace_button","engine_ref_auto","j040_auto","sidebar","telemetry","plot","modern_chrome","trace_enabled","auto_update","auto_install","explorer_collapsed","family_explorer_collapsed","runtime_collapsed","datalog_collapsed"]:
        if type(data.get(k)) is bool:out[k]=data[k]
    # Migrate old borderless settings to a normal Windows taskbar window.
    out["modern_chrome"]=False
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
        out["active_page"]=page if page in (*workspace_layout.PRESETS,"Custom") or page in out["workspace_profiles"] else "Custom"
    if out["active_page"] in ("Fuel","Ignition","Lambda") and out["workspace"] in (workspace_layout.PREVIOUS_TUNE_PRESET,workspace_layout.V059_TUNE_PRESET):
        out["workspace"]=workspace_layout.normalize(workspace_layout.PRESETS[out["active_page"]])
    if out["active_page"]=="Custom":
        if out["workspace"]:out["custom_workspace"]=workspace_layout.normalize(out["workspace"])
        else:out["active_page"]="Tuning"
    out["hidden_workspaces"]=workspace_layout.hidden_pages(out,data.get("hidden_workspaces"))
    plots=data.get("plot_signals")
    if isinstance(plots,list):
        keys=list(dict.fromkeys(k for k in plots if isinstance(k,str) and k in display_config.SERIES_BY_KEY))
        if keys or not plots:out["plot_signals"]=keys[:display_config.MAX_GRAPH_CHANNELS]
    signals=data.get("telemetry_signals")
    if isinstance(signals,list):
        selected=list(dict.fromkeys(k for k in signals if isinstance(k,str) and k in display_config.METRIC_BY_KEY))
        if selected:out["telemetry_signals"]=selected
    if out["workspace"]:
        for flag,panel in (("sidebar","explorer"),("telemetry","telemetry"),("plot","graph")):out[flag]=out["workspace"][panel] is not None
    for k,allowed in (("plot_fps",(30,45,60)),("plot_window_s",(5,10,20)),("cell_zoom",(75,100,125,150))):
        if type(data.get(k)) is int and data[k] in allowed:out[k]=data[k]
    out["graph_groups"]=display_config.groups(data.get("graph_groups"))
    out["runtime_tabs"]=display_config.tabs(data.get("runtime_tabs"))
    tab=data.get("runtime_tab");out["runtime_tab"]=max(0,min(len(out["runtime_tabs"])-1,tab)) if type(tab) is int else 0
    try:out["honda_profiles"]=profile_list(data.get("honda_profiles")) if isinstance(data.get("honda_profiles"),list) and all(isinstance(x,str) for x in data["honda_profiles"]) else []
    except ValueError:out["honda_profiles"]=[]
    return out

def track_studio():
    """First-run layout for the simulator. Existing profiles load independently."""
    prefs={**DEFAULT,"font":10,"cell_font":12,"map_accent":"#1369bf",
           "telemetry_signals":["rpm","map","tps","ign","ect","iat","stft","loop"],
           "family_explorer_collapsed":True,"family_view":"Stack",
           "graph_mode":"Groups","graph_groups":[
               {"name":"Engine speed","channels":["rpm"]},
               {"name":"Pressure & throttle","channels":["map","tps"]},
               {"name":"Ignition","channels":["ign"]},
               {"name":"Air flow","channels":["maf"]}]}
    return normalize(workspace_layout.page_preferences(prefs,"Ignition"))


def _read_preferences(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not data.keys() & DEFAULT.keys():
        raise ValueError("No recognizable preferences")
    return normalize(data)


def _replace(path, payload):
    # Stage next to the destination. A failed save cannot truncate a working file.
    try:
        if path.stat().st_size == len(payload) and path.read_bytes() == payload:
            return
    except FileNotFoundError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".settings-", suffix=".tmp",
                                         delete=False) as stream:
            staged = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(staged, path)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def save(data, path=None):
    target = settings_path() if path is None else Path(path)
    payload = json.dumps(normalize(data), indent=2, allow_nan=False).encode("utf-8")
    _replace(target, payload)
    if path is None:
        _replace(target.with_name("settings.backup.json"), payload)


def load(path=None, *, first_run=None, warn=None):
    """Prefer this installation, restore its mirror, then import an older profile.

    Explicit paths are independent. They never import or modify program settings.
    """
    target = settings_path() if path is None else Path(path)
    backup = target.with_name("settings.backup.json")
    candidates = [target] if path is not None else [target, backup, user_data_dir()/"settings.json"]
    failures = []
    for source in candidates:
        try:
            prefs = _read_preferences(source)
        except FileNotFoundError:
            continue
        except (OSError, ValueError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
            failures.append(f"{source} — {exc}")
            continue
        if path is None and source != target:
            try:
                if source == backup:
                    _replace(target, json.dumps(prefs, indent=2, allow_nan=False).encode("utf-8"))
                else:
                    save(prefs)
            except OSError as exc:
                if warn:warn(f"Loaded settings from {source}. Could not restore {target}. {exc}")
        return prefs

    if failures and warn:
        warn("Cannot read saved settings. Using defaults.\n" + "\n".join(failures))
    prefs = first_run() if first_run else normalize({})
    if path is None and first_run and not failures:
        try:
            save(prefs)
        except OSError as exc:
            if warn:warn(f"Could not create settings in {target.parent}. {exc}")
    return prefs
