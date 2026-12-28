"""Validated, grid-snapped workspace geometry. Rectangles are x, y, width, height."""
COLS,ROWS=24,12
NAMES={"explorer":"Calibration explorer","map":"Calibration table","telemetry":"Telemetry","graph":"Datalog graph"}
MIN={"explorer":(3,3),"map":(10,4),"telemetry":(4,3),"graph":(8,3)}
PRESETS={
    "Tuning":{"explorer":[0,0,4,12],"map":[4,0,15,8],"telemetry":[19,0,5,12],"graph":[4,8,15,4]},
    "Datalog":{"explorer":[0,0,4,12],"map":[4,5,15,7],"telemetry":[19,0,5,12],"graph":[4,0,15,5]},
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
