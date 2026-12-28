"""Native group switch regression, with optional actual UI captures."""
import sys,time,os,tkinter as tk
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
from display_editor import GraphGroupEditor
from modern_ui import ChannelSwitch
import appearance,display_config as dc
root=tk.Tk();root.tk.call("tk","scaling",96/72);errors=[]
root.report_callback_exception=lambda *a:errors.append(str(a[1]))
app=Desktop(root,preferences=appearance.normalize({}),auto_updates=False)
root.geometry("1920x1080+0+0")
def pump(t=.2):
    end=time.monotonic()+t
    while time.monotonic()<end:root.update();time.sleep(.003)
def descendants(w):
    for child in w.winfo_children():
        yield child
        yield from descendants(child)
def capture(g):
    if os.getenv("CAPTURE_DIR"):
        from PIL import ImageGrab
        out=Path(os.environ["CAPTURE_DIR"])
        coords=(g.win.winfo_rootx(),g.win.winfo_rooty())
        ImageGrab.grab(bbox=(*coords,coords[0]+g.win.winfo_width(),coords[1]+g.win.winfo_height()),xdisplay=os.environ["DISPLAY"]).save(out/"AlonePerfs_CAN_Graph_Groups_Core.png")
        ImageGrab.grab(bbox=(0,0,1920,1080),xdisplay=os.environ["DISPLAY"]).save(out/"AlonePerfs_CAN_Graph_Groups_Core_FHD.png")
try:
    pump();app.reset_demo("Stock Honda");app.switch_workspace("Ignition")
    app.configure_graph_groups(dc.groups(None));app.configure_runtime_tabs(dc.tabs(None),0);pump(3)
    g=GraphGroupEditor(app);g.fill(1);pump()
    assert len(g.switches)==11 and all(isinstance(w,ChannelSwitch) for w in g.switches.values())
    assert not any(w.winfo_class() in ("Checkbutton","TCheckbutton") for w in descendants(g.win))
    assert g.selected_count.cget("text")=="2 selected · max 24"
    assert g.checks["map"].get() and g.checks["tps"].get()
    rpm=g.switches["rpm"];rpm.event_generate("<Button-1>",x=20,y=25);pump()
    assert g.checks["rpm"].get() and g.selected_count.cget("text")=="3 selected · max 24"
    rpm.focus_force();pump();rpm.event_generate("<space>");pump()
    assert not g.checks["rpm"].get() and g.selected_count.cget("text")=="2 selected · max 24"
    assert g.select_all_button.winfo_ismapped() and g.clear_button.winfo_ismapped()
    g.select_all_button.invoke();pump();assert g.selected_count.cget("text")=="11 selected · max 24"
    g.clear_button.invoke();pump();assert g.selected_count.cget("text")=="0 selected · max 24"
    g.switches["map"].invoke();g.switches["tps"].invoke();pump()
    g.select(g.lst,2);g.selected();pump();assert g.checks["ign"].get() and not g.checks["map"].get()
    g.select(g.lst,1);g.selected();pump();assert g.checks["map"].get() and g.checks["tps"].get()
    assert g.selected_count.cget("text")=="2 selected · max 24"
    g.win.focus_force();pump();capture(g)
    g.apply();pump();assert app.prefs["graph_groups"]==dc.groups(None)
    # 125% DPI: all channel cards and action buttons remain mapped and within modal.
    root.tk.call("tk","scaling",120/72);g=GraphGroupEditor(app);pump()
    for w in g.switches.values():
        assert w.winfo_ismapped() and w.winfo_height()>30
        assert w.winfo_width()>100
    assert g.select_all_button.winfo_ismapped() and g.clear_button.winfo_ismapped()
    assert not errors,errors
    g.win.destroy();pump();assert not errors,errors
    print("PASS: modern canvas switches, click, Space, select all/clear, counts, group switching, apply, 100%/125% DPI")
finally:root.destroy()
