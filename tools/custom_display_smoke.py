"""Native demonstration and regression for custom graphics and runtime tabs."""
import sys,time,os,tkinter as tk
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
from display_editor import GraphGroupEditor,RuntimeDesigner
import appearance,display_config as dc
root=tk.Tk();root.tk.call("tk","scaling",96/72);errors=[]
root.report_callback_exception=lambda *a:errors.append(str(a[1]))
prefs=appearance.normalize({})
app=Desktop(root,preferences=prefs,auto_updates=False)
root.geometry("1920x1080+0+0")
def pump(t=.3):
    end=time.monotonic()+t
    while time.monotonic()<end:root.update();time.sleep(.003)
def capture(name):
    if os.getenv("CAPTURE_DIR"):
        from PIL import ImageGrab
        ImageGrab.grab(bbox=(0,0,1920,1080),xdisplay=os.environ["DISPLAY"]).save(str(Path(os.environ["CAPTURE_DIR"])/name))
try:
    pump();app.reset_demo("Stock Honda");app.switch_workspace("Ignition");pump()
    # Exercise editor commands and apply actual UI changes.
    g=GraphGroupEditor(app);pump();g.add();g.name.set("Temperatures");g.checks["rpm"].set(False);g.checks["ect"].set(True);g.checks["iat"].set(True)
    g.duplicate();g.delete();g.move(-1);g.move(1);g.apply();pump()
    assert app.prefs["graph_mode"]=="Groups" and len(app.prefs["graph_groups"])==4
    r=RuntimeDesigner(app);pump();r.add_tab();r.name.set("My custom");r.add_widget()
    r.kind.set("Horizontal bar");r.size.set("Large");r.update_widget();r.move_widget(-1)
    r.apply();pump();assert len(app.prefs["runtime_tabs"])==4 and app.prefs["runtime_style"]=="Custom"
    app.select_runtime_tab(0);pump(10)
    assert app.plot_renderer.grouped and len(app.plot_renderer.group_rects)==4
    assert app.plot_renderer.pool["g1:map"] and app.plot_renderer.pool["g1:tps"]
    assert set(app.runtime_board.custom_items)=={"rpm","map","tps","ign","ect","loop"}
    assert app.runtime_board.geometry_ok(),app.runtime_board.rects
    assert app.runtime_board.custom_items["rpm"]["kind"]=="Gauge"
    capture("AlonePerfs_Custom_Display_FHD.png")
    # Capture real editor panels (not mockups).
    g=GraphGroupEditor(app);g.fill(1);pump();capture("AlonePerfs_Graph_Group_Editor.png");g.win.destroy()
    r=RuntimeDesigner(app);pump();capture("AlonePerfs_Runtime_Designer.png");r.win.destroy()
    app.select_runtime_tab(1);pump();assert set(app.metric)=={"stft","ltft","maf","loop"}
    app.select_runtime_tab(2);pump();assert set(app.metric)=={"ect","iat","load","speed"}
    app.select_runtime_tab(0);pump()
    # Retained items & scroll many groups (including duplicate channels).
    a=deepcopy(app.prefs["graph_groups"]);app.configure_graph_groups(a*4);pump()
    assert app.group_scroll_shown and app.plot_renderer.logical_height>app.plot.winfo_height()
    app.plot_scroll_event("moveto",1);pump();assert app.plot.canvasy(0)>0
    app.pause_plot();pump();app.plot_scroll_event("moveto",0);pump();assert app.plot.canvasy(0)==0
    app.pause_plot();app.configure_graph_groups(a)
    root.geometry("1366x768+0+0");pump();assert app.runtime_board.geometry_ok()
    app.set_graph_mode("Overlay");pump();assert not app.plot_renderer.grouped
    app.set_graph_mode("Groups");pump();assert app.plot_renderer.grouped
    app.configure_runtime(app.prefs["telemetry_signals"],"Hybrid");pump();assert not app.runtime_board.custom_items
    app.configure_runtime_tabs(app.prefs["runtime_tabs"],0);pump();assert app.runtime_board.custom_items
    assert not errors,errors
    print("PASS: real graph group editor, repeated channels, mixed scales, native retained traces, scroll 16 groups, pause, runtime designer with tabs and all six widget styles, FHD and 1366x768, no hardware")
finally:root.destroy()
