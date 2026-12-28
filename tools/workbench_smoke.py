"""Native compact workbench verification; simulation only."""
import os,sys,time,tkinter as tk
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
import appearance,workspace_layout
from types import SimpleNamespace
root=tk.Tk();root.tk.call("tk","scaling",96/72);errors=[]
root.report_callback_exception=lambda *a:errors.append(str(a[1]))
app=Desktop(root,preferences=appearance.DEFAULT,auto_updates=False)
root.geometry("1920x1080+0+0")
def pump(t=.3):
    end=time.monotonic()+t
    while time.monotonic()<end:root.update();time.sleep(.003)
def capture(name):
    if os.getenv("CAPTURE_DIR"):
        from PIL import ImageGrab
        ImageGrab.grab(bbox=(0,0,1920,1080),xdisplay=os.environ["DISPLAY"]).save(str(Path(os.environ["CAPTURE_DIR"])/name))
try:
    pump();app.reset_demo("Stock Honda");app.switch_workspace("Ignition");pump(10)
    assert app.view=="Stack" and app.preview.winfo_ismapped()
    assert app.can_edit() and len(app.preview.find_withtag("surface"))>100
    assert app.plot_renderer.stacked and len(app.plot_renderer.lane_rects)==3
    assert app.ws.active.rows==10 and app.ws.active.cols==20
    g=app.map_geom
    assert g[2]<=64 and g[3]<=30,g
    assert app.canvas.winfo_width()>=g[0]+20*g[2],(app.canvas.winfo_width(),g)
    assert app.canvas.winfo_height()>=g[1]+10*g[3],(app.canvas.winfo_height(),g)
    assert app.runtime_board.geometry_ok()
    assert app.canvas.find_withtag("trace_fill")
    assert all(w.cget("bg")=="#000000" for w in (app.canvas,app.preview,app.plot))
    capture("AlonePerfs_Track_Black_FHD.png")
    # Resize does not stretch cells. Numeric input remains editable in Stack.
    root.geometry("1366x768+0+0");pump();assert app.map_geom==g
    assert app.cell_at(g[0]+g[2]/2,g[1]+g[3]/2)==(0,0)
    app.ws.select(0,0,0,0);app.begin_inline("12.5");assert app.inline;app.commit_inline(0,0);assert app.ws.active.cells[0]==12.5;app.keyboard_undo()
    app.set_cell_zoom(125);pump();assert app.map_geom[2]>g[2];app.set_cell_zoom(100)
    app.set_view("2D");pump();assert not app.preview.winfo_ismapped()
    app.set_view("Split");pump();assert app.preview.winfo_ismapped()
    app.set_view("3D");pump();assert not app.can_edit()
    app.set_view("Stack");pump();assert app.can_edit()
    root.geometry("1920x1080+0+0");pump()
    app.reset_demo("RNA-Y330 SD PW");app.switch_workspace("Fuel");pump(2)
    left,top,cw,ch=app.map_geom
    assert app.ws.active.rows==20 and app.ws.active.cols==20
    assert left+20*cw<=app.canvas.winfo_width()+2,(app.canvas.winfo_width(),cw)
    assert top+20*ch<=app.canvas.winfo_height()+2,(app.canvas.winfo_height(),ch)
    assert app.preview.winfo_height()>=140
    assert app.plot_renderer.stacked
    capture("AlonePerfs_Track_Black_SD20x20.png")
    for name in ("telemetry","graph","explorer"):
        app.toggle_panel(name) if name!="explorer" else app.toggle_explorer();pump()
        assert not app.workspace_widgets[name].winfo_ismapped()
        app.toggle_panel(name) if name!="explorer" else app.toggle_explorer();pump()
        assert app.workspace_widgets[name].winfo_ismapped()
    app.prefs["graph_mode"]="Overlay";app.draw_plot();assert not app.plot_renderer.stacked
    app.prefs["graph_mode"]="Stacked";app.draw_plot();assert app.plot_renderer.stacked
    app.open_log_viewer();pump();assert app.log_viewer.canvas.cget("bg")=="#000000";app.log_viewer.close();pump()
    app.apply_preferences({**app.prefs,"theme":"Track Hybrid"});pump()
    assert app.canvas.cget("bg")==appearance.PALETTES["Track Hybrid"][1]
    app.apply_preferences({**app.prefs,"theme":"Track Black"});pump()
    assert app.canvas.cget("bg")=="#000000" and app.plot.cget("bg")=="#000000"
    assert not errors,errors
    print("PASS: fixed compact cells, 20x10 and 20x20 fully visible at FHD, Stack/Split/2D/3D, keyboard, zoom, retained stacked graph, collapsible panels, 1366x768 resize")
finally:root.destroy()
