"""Staged appearance/layout edits; no ECU or calibration operations."""
import copy
import appearance
import workspace_layout
from dock_resize import resized
from ui_geometry import tuning_rectangles

FIELDS=("density","theme","heatmap","plot_position","accent","trace_color","font","cell_font",
        "sidebar_width","telemetry_width","trace_delay_ms","trace_hold_ms","sidebar","telemetry","plot",
        "modern_chrome","trace_enabled")
LAYOUT_FIELDS=("sidebar","telemetry","plot","plot_position","sidebar_width","telemetry_width")
TOGGLE_FIELDS=("sidebar","telemetry","plot","modern_chrome","trace_enabled")

def defaults():
    return {k:copy.deepcopy(appearance.DEFAULT[k]) for k in FIELDS}

def staged_preferences(base, edits):
    """Keep unrelated preferences and named layouts; never update them in place."""
    out=copy.deepcopy(base)
    changes={k:edits[k] for k in FIELDS if k in edits}
    out.update(changes)
    changed=any(out[k]!=base[k] for k in LAYOUT_FIELDS)
    if changed:
        current=workspace_layout.normalize(base.get("workspace"))
        if base.get("active_page")=="Custom" and current:
            out["custom_workspace"]=current
            out["active_page"]="Tuning"
        elif base.get("active_page") in ("Logging",*workspace_layout.LOG_FAMILIES):
            # Layout is for tuning only; logging page is unchanged.
            out["active_page"]="Tuning"
        # Width/position controls are for the flexible tuning dock.
        out["workspace"]=None
        for key,flag in (("sidebar","explorer_collapsed"),("telemetry","runtime_collapsed"),("plot","datalog_collapsed")):
            if out[key]!=base[key]:out[flag]=False
    return appearance.normalize(out)

def workspace_rectangles(prefs,width,height):
    return resized(base_rectangles(prefs,width,height),prefs,width,height)

def base_rectangles(prefs,width,height):
    """Use the exact native pane layout math at reference Full HD content size."""
    custom=workspace_layout.normalize(prefs.get("workspace"))
    if custom:
        for flag,panel in (("explorer_collapsed","explorer"),("runtime_collapsed","telemetry"),("datalog_collapsed","graph")):
            if prefs.get(flag):custom=workspace_layout.collapse_panel(custom,panel)
        rects={}
        for key,rect in custom.items():
            if rect:
                x,y,w,h=rect
                rects[key]=(round(x*width/24)+3,round(y*height/12)+3,
                            max(1,round((x+w)*width/24)-round(x*width/24)-6),
                            max(1,round((y+h)*height/12)-round(y*height/12)-6))
            else:rects[key]=None
        if prefs["active_page"] in ("Fuel","Ignition","Lambda") and prefs["workspace"]==workspace_layout.COMPACT_TUNE_PRESET:
            # Keep core values and map names visible even on small laptop displays.
            explorer,table,board=rects["explorer"],rects["map"],rects["telemetry"]
            if table and explorer:
                dx=max(0,min(54,180-explorer[2]))
                rects["explorer"]=(*explorer[:2],explorer[2]+dx,explorer[3])
                for key in ("map","telemetry"):
                    if rects[key]:
                        x,y,rw,rh=rects[key]
                        rects[key]=(x+dx,y,rw-dx,rh)
            if board and table:
                dy=max(0,min(72,154-board[3]))
                x,y,rw,rh=rects["telemetry"]
                rects["telemetry"]=(x,y-dy,rw,rh+dy)
                x,y,rw,rh=rects["map"]
                rects["map"]=(x,y,rw,rh-dy)
        return rects
    return tuning_rectangles(width,height,{**prefs,
        "sidebar":prefs["sidebar"] and not prefs.get("explorer_collapsed",False),
        "telemetry":prefs["telemetry"] and not prefs.get("runtime_collapsed",False),
        "plot":prefs["plot"] and not prefs.get("datalog_collapsed",False)})


def preview_rectangles(prefs,width=1800,height=900):
    return workspace_rectangles(prefs,width,height)
