"""Native simulation GUI checks for staging, preview, font roles and rebranding."""
import time,sys,os,tkinter as tk
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import appearance,settings_model,font_style
from desktop import Desktop
from build_info import PRODUCT_NAME
root=tk.Tk();root.tk.call("tk","scaling",96/72)
errors=[]
root.report_callback_exception=lambda *e:errors.append(str(e[1]))
app=Desktop(root,preferences={**appearance.DEFAULT,"theme":"Track Hybrid","cell_font":11},auto_updates=False)
root.geometry("1920x1080+0+0")
def pump(t=.3):
    end=time.monotonic()+t
    while time.monotonic()<end:root.update();time.sleep(.004)
def capture(name,win=None):
    if os.getenv("CAPTURE_DIR"):
        from PIL import ImageGrab
        if win:
            x,y=win.winfo_rootx(),win.winfo_rooty();bbox=(x,y,x+win.winfo_width(),y+win.winfo_height())
        else:bbox=(0,0,1920,1080)
        ImageGrab.grab(bbox=bbox,xdisplay=os.environ["DISPLAY"]).save(Path(os.environ["CAPTURE_DIR"])/name)
try:
    pump();app.reset_demo("Stock Honda");app.switch_workspace("Ignition");pump(1.1)
    assert PRODUCT_NAME=="DidisTuningSuite" and PRODUCT_NAME in root.title()
    assert app.map_font.actual()["weight"]=="normal" and app.map_font.actual()["slant"]=="italic"
    assert app.axis_font.actual()["weight"]=="normal";assert app.map_font.actual()["family"]==font_style.SPORT
    from tkinter import font as tkfont
    f=tkfont.Font(font=app.map_title.cget("font")).actual();assert f["weight"]=="bold" and f["family"]==font_style.SPORT
    capture("DidisTuningSuite_v068_Tuning.png")
    original=app.prefs.copy();map_original=list(app.ws.active.cells)
    app.open_settings();pump();s=app.settings_controller;assert PRODUCT_NAME in s.win.title()
    assert set(s.vars)==set(settings_model.FIELDS);assert len(s.nav)==4
    capture("DidisTuningSuite_v068_Settings_Appearance.png",s.win)
    s.show("Layout");pump();assert s.last_rects["map"]
    capture("DidisTuningSuite_v068_Settings_Layout.png",s.win)
    s.vars["sidebar"].set(False);s.vars["telemetry_width"].set(338);s.vars["plot_position"].set("Top");pump()
    assert s.last_rects["explorer"] is None and s.last_rects["telemetry"][2]==338 and s.last_rects["graph"][1]==0
    assert app.prefs==original
    s.preview_mode.set("Logging");pump();assert not s.last_rects
    s.preview_mode.set("Tuning");s.show("Map trace");pump()
    capture("DidisTuningSuite_v068_Settings_Map_Trace.png",s.win)
    s.vars["trace_delay_ms"].set(230);s.vars["trace_enabled"].set(False);pump()
    s.show("Window style");pump();s.cancel();pump();assert app.prefs==original
    app.open_settings();pump();s=app.settings_controller;s.show("Layout");s.vars["sidebar"].set(False);s.vars["telemetry_width"].set(335);s.vars["plot_position"].set("Top");s.vars["cell_font"].set(10);pump()
    s.apply();pump();assert not app.prefs["sidebar"] and app.prefs["telemetry_width"]==335 and app.prefs["plot_position"]=="Top"
    assert app.map_font.actual()["weight"]=="normal" and not app.workspace_widgets["explorer"].winfo_ismapped()
    assert list(app.ws.active.cells)==map_original and not app.ws.changes()
    app.open_settings();pump();s=app.settings_controller;s.restore();assert s.vars["sidebar"].get();s.cancel();pump()
    assert not errors,errors
    print("PASS: rebrand; normal italic calibration cells/axes; all native settings pages; live preview staging; cancel, restore & apply; unchanged calibration")
finally:root.destroy()
