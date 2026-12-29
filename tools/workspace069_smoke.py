"""Exercise the real native desktop with simulation and a disposable settings path."""
import os,sys,time,tkinter as tk,tempfile,traceback
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
import appearance
from build_info import PRODUCT_NAME,VERSION,DRAFT

temp=tempfile.TemporaryDirectory()
os.environ["LOCALAPPDATA"]=temp.name
appearance.program_directory=lambda:Path(temp.name)/"Installed"
root=tk.Tk()
root.tk.call("tk","scaling",96/72)
errors=[]
def fail(*err):
    errors.append(str(err[1]))
    traceback.print_exception(*err)
root.report_callback_exception=fail
app=Desktop(root,auto_updates=False)
root.geometry("1920x1080+0+0")
def pump(t=.18):
    stop=time.monotonic()+t
    while time.monotonic()<stop:
        root.update()
        time.sleep(.004)
    assert not errors,errors
def capture(name,win=root):
    if not os.getenv("CAPTURE_DIR"):return
    from PIL import ImageGrab
    x,y=win.winfo_rootx(),win.winfo_rooty()
    bounds=(x,y,x+win.winfo_width(),y+win.winfo_height())
    out=Path(os.environ["CAPTURE_DIR"])
    out.mkdir(parents=True,exist_ok=True)
    ImageGrab.grab(bbox=bounds,xdisplay=os.environ["DISPLAY"]).save(out/(PRODUCT_NAME+"_v"+VERSION.replace(".","")+"_"+name+".png"))
try:
    pump()
    assert not DRAFT and app.prefs["active_page"]=="Ignition" and app.view=="Stack"
    assert app.ws.active.id=="ignL"
    app.canvas.focus_force()
    app.canvas.event_generate("<Control-f>");pump()
    assert root.focus_get()==app.finder.entry
    app.finder.query.set("fake entries")
    pump()
    assert app.nav.get_children()==("empty",)
    app.finder.query.set("target 4");app.finder.entry.event_generate("<Return>");pump()
    assert app.ws.active.id=="lambda4" and app.prefs["active_page"]=="Lambda"
    assert app.ws.sel==(0,0,0,0)
    app.focus_search();pump()
    app.finder.entry.event_generate("<Escape>");pump()
    assert not app.finder.query.get() and app.nav.exists("m0")
    app.switch_workspace("Ignition");pump()
    for view in ("2D","Split","Stack"):
        app.set_view(view);app.canvas.focus_force()
        app.ws.select(1,1,1,1);pump()
        app.canvas.event_generate("<Right>");app.canvas.event_generate("<Shift-Down>");pump()
        assert app.ws.sel==(1,2,2,2),app.ws.sel
        if view!="2D":assert app.preview.find_withtag("selected_point")
        prev=deepcopy(app.prefs);g=app.map_geom
        app.canvas.event_generate("<F11>");pump()
        assert app.map_focus and not app.plot.winfo_ismapped() and app.map_geom[2]>=g[2]
        app.canvas.event_generate("<Escape>");pump()
        assert not app.map_focus and app.plot.winfo_ismapped()
        assert app.prefs==prev and app.map_geom==g
    app.ws.select(4,9,4,9);app.draw_map();pump()
    assert app.inspector.payload[1]=="28.5"
    app.record();pump(10.5 if os.getenv("CAPTURE_DIR") else 1.2)
    app.record()
    assert len(app.log)>15 and app.plot_renderer.readouts
    pump()
    capture("Tuning")
    app.pause_plot();pump()
    app.plot.event_generate("<Motion>",x=app.plot.winfo_width()-20,y=80);pump()
    assert app.plot_renderer.values["_hover"]
    assert app.plot_renderer.caption_text.startswith("Cursor")
    app.plot.event_generate("<Leave>");pump()
    assert not app.plot_renderer.values["_hover"]
    app.pause_plot();pump()
    app.toggle_panel("telemetry");pump()
    app.open_log_viewer();pump();v=app.log_viewer
    v.fit();v.seek(v.data.duration*.65);pump();capture("Logging")
    app.back_to_tune();pump()
    assert not v.visible and app.prefs["active_page"]=="Ignition"
    assert app.prefs["runtime_collapsed"] and app.ws.sel==(4,9,4,9)
    app.toggle_panel("telemetry");pump()
    base=deepcopy(app.prefs)
    app.open_settings();pump();s=app.settings_controller
    assert len(s.sample.find_withtag("sample_cell"))==9
    s.vars["cell_font"].set(12);pump()
    assert "1 unsaved change" in s.dirty.cget("text")
    assert app.prefs==base
    capture("Appearance",s.win)
    s.show("Layout");pump();capture("Layout",s.win);s.cancel();pump()
    assert base==app.prefs and not app.ws.changes()
    for size in ("1366x768","1150x690"):
        root.geometry(size+"+0+0");pump()
        assert app.workspace_widgets["explorer"].winfo_width()>=175
        assert app.runtime_board.geometry_ok()
        assert app.runtime_board.rects["rpm"][3]<=app.runtime_board.canvas.winfo_height()
        assert app.focus_button.winfo_width()==app.focus_button.winfo_reqwidth()
    print("PASS: isolated first launch, map search and family, keyboard navigation, selection, focus without preference changes, retained cursor, log return, settings preview, compact laptop sizes")
finally:
    root.destroy();temp.cleanup()
