"""Native screen and runtime geometry checks; all data are synthetic."""
import os,sys,time,tkinter as tk
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
import appearance
from ui_geometry import runtime_layout
root=tk.Tk();root.tk.call("tk","scaling",1.3333333333);errors=[]
root.report_callback_exception=lambda *a:errors.append(str(a[1]))
prefs={**appearance.DEFAULT,"runtime_style":"Parameter List"}
app=Desktop(root,preferences=prefs,auto_updates=False)
root.geometry("1920x1080+0+0")
def pump(t=.35):
    end=time.monotonic()+t
    while time.monotonic()<end:root.update();time.sleep(.004)
def capture(name):
    if os.getenv("CAPTURE_DIR"):
        from PIL import ImageGrab
        pump(.6);ImageGrab.grab(bbox=(0,0,1920,1080),xdisplay=os.environ["DISPLAY"]).save(str(Path(os.environ["CAPTURE_DIR"])/name))
sample={"rpm":7450,"map":105.3,"tps":99.9,"ign":-12.5,"stft":-25.0,"ltft":-12.5,"ect":105,"iat":50,"maf":198.4,"load":100.,"speed":240,"loop":"CLOSED"}
def assert_runtime(style):
    app.configure_runtime(appearance.DEFAULT["telemetry_signals"],style);pump()
    app.update_metrics(sample);root.update_idletasks()
    assert len(app.runtime_board.rects)==12 and app.runtime_board.geometry_ok(),f"clipping {root.geometry()} {style} {app.runtime_board.rects}"
try:
    pump();app.reset_demo("Stock Honda");app.switch_workspace("Fuel");pump(4)
    for style in ("Parameter List","Hybrid"):
        assert_runtime(style)
        pump(2.2);capture("AlonePerfs_FHD_"+("Parameter_List" if style=="Parameter List" else "Hybrid")+".png")
    # Stock demo screenshot above has synthetic tune values. The 20x20 direct-PW
    # demo has sample TOUT values. Verify all 400 cells fit vertically and horizontally.
    app.reset_demo("RNA-Y330 SD PW");app.switch_workspace("Fuel");pump()
    assert app.ws.active.rows==20 and app.ws.active.cols==20
    assert app.map_geom
    left,top,cw,ch=app.map_geom
    assert left+20*cw<=app.canvas.winfo_width()+2
    assert top+20*ch<=app.canvas.winfo_height()+2
    assert app.workspace_widgets["map"].winfo_height()>app.body.winfo_height()*.63
    pump(2);capture("AlonePerfs_FHD_SD_20x20.png")
    for geometry in ("1920x1040","1366x768","1150x690"):
        root.geometry(geometry);pump()
        for page in ("Fuel","Tuning"):
            app.switch_workspace(page);pump()
            for style in ("Parameter List","Hybrid"):assert_runtime(style)
    assert set(app.runtime_board.STYLES)=={"Parameter List","Hybrid","Custom"}
    # Higher Windows-style display scaling (simulated via Tk scaling, not Windows).
    root.geometry("1920x1040+0+0");root.tk.call("tk","scaling",1.6666666667)
    app.apply_preferences({**app.prefs,"runtime_style":"Hybrid"});pump()
    for page in ("Fuel","Tuning"):
        app.switch_workspace(page);pump()
        for style in ("Parameter List","Hybrid"):assert_runtime(style)
    assert not errors,errors
    print("PASS: compact runtime both styles, Full HD all 400 SD cells, 1040/768/690 height, 125% Tk scale, no text overlap")
finally:root.destroy()
