"""Native GUI regression for Track Hybrid. No hardware or external writes."""
import sys,time,tempfile,tkinter as tk,math,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
import appearance
from log_model import LogData
from axis_ui import open_axes
root=tk.Tk();errors=[]
root.report_callback_exception=lambda *args:errors.append(str(args[1]))
app=Desktop(root,preferences=appearance.DEFAULT,auto_updates=False)
root.geometry("1440x900+0+0")
def pump(t=.25):
    end=time.monotonic()+t
    while time.monotonic()<end:root.update();time.sleep(.005)
def capture(name):
    if os.getenv("CAPTURE_DIR") and os.getenv("TRACK_CAPTURE"):
        from PIL import ImageGrab
        pump(.25);ImageGrab.grab(bbox=(0,0,1440,900),xdisplay=os.environ["DISPLAY"]).save(str(Path(os.environ["CAPTURE_DIR"])/name))
try:
    pump()
    app.reset_demo("Stock Honda");app.switch_workspace("Fuel");pump()
    assert app.ws.active.id=="fuelL"
    assert app.workspace_widgets["map"].winfo_ismapped()
    # Actual simulation data displayed by app, no calibration claims.
    pump(5.0);capture("AlonePerfs_Track_Hybrid_Fuel.png")
    app.choose_map_index(0);app.switch_workspace("Ignition");pump();assert app.ws.active.id=="ignL"
    app.switch_workspace("Fuel");assert app.ws.active.id=="fuelH"
    old=app.ws.active.x[:];new=old[:];new[1]=775
    app.ws.edit_axes(new,app.ws.active.y);app.refresh_workspace();assert app.ws.changes() and app.ws.active.x[1]==775
    app.keyboard_undo();assert app.ws.active.x==old
    app.configure_runtime(["rpm","map","tps","ign","ect","loop"],"Hybrid");pump()
    assert set(app.metric)=={"rpm","map","tps","ign","ect","loop"}
    # Wide Hybrid now draws strip indicators. Narrow panels retain the bar renderer.
    board=app.runtime_board
    if board.canvas.winfo_width()>=400 and board.canvas.winfo_height()>=73:
        assert set(board.strips)==set(app.metric)
        assert all(board.canvas.type(row[3])=="line" for row in board.strips.values())
    else:assert board.bars
    app.toggle_panel("telemetry");pump();assert not app.workspace_widgets["telemetry"].winfo_ismapped()
    app.toggle_panel("telemetry");pump();assert app.workspace_widgets["telemetry"].winfo_ismapped()
    app.toggle_panel("graph");pump();assert not app.workspace_widgets["graph"].winfo_ismapped()
    app.toggle_panel("graph");pump();assert app.workspace_widgets["graph"].winfo_ismapped()
    app.record();pump(.45);app.record()
    app.open_log_viewer();pump()
    viewer=app.log_viewer
    assert viewer.win.master==app.body and viewer.visible and viewer.data.count>2
    # Import-like synthetic fixture used exclusively for rendering and tests.
    demo=LogData("Synthetic review example")
    for i in range(1800):
        t=i*.025;phase=t*.6
        demo.append({"source":"simulation","rpm":4000+2200*math.sin(phase),"tps":55+35*math.sin(phase+.2),"map":74+38*math.sin(phase+.1),
                     "ign":22+8*math.cos(phase),"lambda":1+.08*math.sin(phase*.9),"lambda_target":.95+0.04*math.sin(phase*.85),
                     "fuel_pressure":400+10*math.sin(phase*2),"ect":85+3*math.sin(phase*.12)},t)
    viewer.data=demo;viewer.current=False;viewer.follow.set(False);viewer.new_dataset();pump()
    for k,v in viewer.choices.items():v.set(k in ("rpm","tps","map","ign","lambda","lambda_target"))
    viewer.choose();viewer.seek(25);pump()
    capture("AlonePerfs_Track_Hybrid_Logging.png")
    app.switch_workspace("Ignition");pump();assert not viewer.visible
    app.switch_workspace("Logging");pump();assert app.log_viewer is viewer and viewer.data is demo and viewer.cursor==25
    app.apply_preferences({**app.prefs,"runtime_style":"Parameter List"});pump()
    assert app.log_viewer.data is demo and app.log_viewer.visible
    app.switch_workspace("Fuel");pump()
    app.set_view("Split");pump();assert app.preview.find_withtag("surface") and app.can_edit()
    app.surface_yaw=-35;app.surface_elevation=46;app.draw_preview();pump(3.0)
    capture("AlonePerfs_Track_Hybrid_3D.png")
    app.set_view("3D");pump();assert app.canvas.find_withtag("surface") and not app.can_edit()
    app.set_view("2D")
    app.open_programming();pump();assert app.programming.buttons["write"].cget("state")=="disabled"
    app.programming.close()
    assert not errors,errors
    print("PASS: family navigation, retained embedded log, axes undo, runtime selection and bar, panel collapse, 3D, locked programming, appearance rebuild")
finally:
    if app.log_viewer:app.log_viewer.close(navigate=False)
    root.destroy()
