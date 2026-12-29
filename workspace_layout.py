"""Validated, grid-snapped workspace geometry. Rectangles are x, y, width, height."""
COLS,ROWS=24,12
NAMES={"explorer":"Calibration explorer","map":"Calibration table","telemetry":"Telemetry","graph":"Datalog graph"}
MIN={"explorer":(3,3),"map":(10,4),"telemetry":(4,2),"graph":(6,2)}
PREVIOUS_TUNE_PRESET={"explorer":None,"map":[0,3,24,6],"telemetry":[0,0,24,3],"graph":[0,9,24,3]}
V059_TUNE_PRESET={"explorer":None,"map":[0,2,24,8],"telemetry":[0,0,24,2],"graph":[0,10,24,2]}
COMPACT_TUNE_PRESET={"explorer":[0,0,3,12],"map":[3,0,14,10],"telemetry":[3,10,14,2],"graph":[17,0,7,12]}
LOG_FAMILIES={"Fuel Log":"Fuel","Ignition Log":"Ignition"}
TABS=("Fuel","Ignition","Lambda","Logging",*LOG_FAMILIES)
def family(page):
    return LOG_FAMILIES.get(page,page if page in ("Fuel","Ignition","Lambda") else None)

PRESETS={
    "Tuning":{"explorer":[0,0,4,12],"map":[4,0,15,8],"telemetry":[19,0,5,12],"graph":[4,8,15,4]},
    "Datalog":{"explorer":[0,0,4,12],"map":[4,5,15,7],"telemetry":[19,0,5,12],"graph":[4,0,15,5]},
    "Fuel":{k:(v[:] if v else None) for k,v in COMPACT_TUNE_PRESET.items()},
    "Ignition":{k:(v[:] if v else None) for k,v in COMPACT_TUNE_PRESET.items()},
    "Lambda":{k:(v[:] if v else None) for k,v in COMPACT_TUNE_PRESET.items()},
    "Logging":{"explorer":None,"map":[0,0,24,12],"telemetry":None,"graph":None},
    **{name:{"explorer":None,"map":[0,0,24,8],"telemetry":None,"graph":[0,8,24,4]} for name in LOG_FAMILIES},
    "Dyno":{"explorer":None,"map":[0,3,14,9],"telemetry":[0,0,24,3],"graph":[14,3,10,9]},
    "Wide map":{"explorer":None,"map":[0,0,19,9],"telemetry":[19,0,5,12],"graph":[0,9,19,3]},
    "Full table":{"explorer":None,"map":[0,0,24,12],"telemetry":None,"graph":None},
}

def overlap(a,b):
    return a[0]<b[0]+b[2] and a[0]+a[2]>b[0] and a[1]<b[1]+b[3] and a[1]+a[3]>b[1]

def normalize(layout):
    if not isinstance(layout,dict) or set(layout)!=set(NAMES):return None
    out={}
    for k,r in layout.items():
        if r is None and k!="map":out[k]=None;continue
        if not isinstance(r,(list,tuple)) or len(r)!=4 or any(type(v) is not int for v in r):return None
        x,y,w,h=r
        if not (x>=0 and y>=0 and MIN[k][0]<=w<=COLS-x and MIN[k][1]<=h<=ROWS-y):return None
        out[k]=list(r)
    rects=[r for r in out.values() if r]
    if any(overlap(a,b) for i,a in enumerate(rects) for b in rects[i+1:]):return None
    return out

def move(layout,key,rect):
    return normalize({**layout,key:rect})

def initial(prefs):
    if prefs.get("workspace"):return normalize(prefs["workspace"])
    p=PRESETS["Datalog" if prefs["plot_position"]=="Top" else "Tuning"]
    rects={k:(v[:] if v else None) for k,v in p.items()}
    for k,flag in (("explorer","sidebar"),("telemetry","telemetry"),("graph","plot")):
        if not prefs[flag]:rects[k]=None
    return rects


def drop(layout,key,rect,target=None):
    """Exchange compatible dock slots, or move into free grid space."""
    source=normalize(layout)
    if source is None or key not in NAMES or source[key] is None:return None
    if target and target!=key and target in source and source[target] is not None:
        return normalize({**source,key:source[target],target:source[key]})
    return move(source,key,rect)


def all_pages(prefs):
    """Complete catalog including layouts hidden from normal navigation."""
    names=list(PRESETS)
    if normalize(prefs.get("custom_workspace")) or (prefs.get("active_page")=="Custom" and normalize(prefs.get("workspace"))):
        names.append("Custom")
    for name,rects in prefs.get("workspace_profiles",{}).items():
        if name not in names and name!="Custom" and normalize(rects):
            names.append(name)
    return names


def hidden_pages(prefs,hidden):
    """Keep known names in stable order and recover from stale settings."""
    names=all_pages(prefs)
    keys={v for v in hidden if isinstance(v,str)} if isinstance(hidden,list) else set()
    if all(name in keys for name in names):keys.discard("Tuning")
    return [name for name in names if name in keys]


def page_names(prefs):
    hidden=hidden_pages(prefs,prefs.get("hidden_workspaces"))
    return [name for name in all_pages(prefs) if name not in hidden]


def cycle_page(prefs,direction,available=None):
    """Walk past hidden or unavailable pages, including from a direct tool view."""
    names=all_pages(prefs)
    shown=page_names(prefs)
    current=prefs.get("active_page")
    index=names.index(current) if current in names else 0
    for step in range(1,len(names)+1):
        name=names[(index+(step if direction>0 else -step))%len(names)]
        if name in shown and (available is None or available(name)):return name
    return None


def page_preferences(prefs,name):
    """Direct tool access is independent of shortcuts and menu visibility."""
    if name not in all_pages(prefs):return None
    saved=normalize(prefs.get("custom_workspace"))
    if prefs.get("active_page")=="Custom":
        saved=normalize(prefs.get("workspace")) or saved
    if name=="Tuning":rects=None
    elif name=="Custom":rects=saved
    elif name in PRESETS:rects=normalize(PRESETS[name])
    else:rects=normalize(prefs["workspace_profiles"][name])
    collapsed=name in ("Fuel","Ignition","Lambda") and prefs.get("family_explorer_collapsed",False)
    return {**prefs,"active_page":name,"workspace":rects,"custom_workspace":saved,
            "sidebar":True,"telemetry":True,"plot":True,"plot_position":"Bottom",
            "runtime_collapsed":False,"datalog_collapsed":False,"explorer_collapsed":collapsed}


def collapse_explorer(layout):
    return collapse_panel(layout,"explorer")

def collapse_panel(layout,panel):
    """Hide the explorer temporarily, expanding abutting panes into its free space."""
    out=normalize(layout)
    if panel not in ("explorer","telemetry","graph") or not out or not out[panel]:return out
    x,y,w,h=out[panel];out[panel]=None
    for key,r in list(out.items()):
        if r is None:continue
        a,b,c,d=r;expanded=None
        if b>=y and b+d<=y+h:
            if a==x+w:expanded=[x,b,c+w,d]
            elif a+c==x:expanded=[a,b,c+w,d]
        if expanded is None and a>=x and a+c<=x+w:
            if b==y+h:expanded=[a,y,c,d+h]
            elif b+d==y:expanded=[a,b,c,d+h]
        if expanded is not None:
            candidate=move(out,key,expanded)
            if candidate is not None:out=candidate
    return out
