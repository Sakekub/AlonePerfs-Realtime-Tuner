"""Native GUI regression for expanded CAN catalog (no hardware)."""
import sys,time,os,tkinter as tk
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
from display_editor import GraphGroupEditor,RuntimeDesigner
from parameter_ui import CanParameterWindow
from can_parameters import ALL_FIELDS
import display_config as dc,appearance
root=tk.Tk();root.tk.call("tk","scaling",96/72);errors=[]
root.report_callback_exception=lambda *e:errors.append(str(e[1]))
app=Desktop(root,preferences=appearance.normalize({}),auto_updates=False)
root.geometry("1920x1080+0+0")
def pump(t=.25):
    end=time.monotonic()+t
    while time.monotonic()<end:root.update();time.sleep(.004)
def capture(win,file):
    if not os.getenv("CAPTURE_DIR"):return
    from PIL import ImageGrab
    x,y=win.winfo_rootx(),win.winfo_rooty()
    ImageGrab.grab(bbox=(x,y,x+win.winfo_width(),y+win.winfo_height()),xdisplay=os.environ["DISPLAY"]).save(Path(os.environ["CAPTURE_DIR"])/file)
try:
    pump();app.reset_demo("Stock Honda");app.switch_workspace("Ignition");pump()
    w=CanParameterWindow(app);pump();assert len(w.rows)==len(ALL_FIELDS)
    assert app.transport.get()=="auto" and "Auto scan" in w.picker.cget("text")
    app.transport.set("can29_0e");assert "18DA0EF1 (CVT)" in w.picker.cget("text")
    app.transport.set("auto")
    assert len(w.tree.get_children())==12 and not w.controls.winfo_ismapped()
    assert not w.profile_btn.winfo_ismapped()
    w.search.set("MAP sensor voltage");pump();assert w.tree.get_children()==("map_voltage",)
    w.search.set("VTEC");pump()
    assert set(w.tree.get_children())=={"vtec_solenoid","vtec_pressure","vtec_active"}
    w.search.set("")
    w.mode.set("OBD2 PIDs");pump();assert len(w.tree.get_children())==21 and w.controls.winfo_ismapped()
    assert w.profile_btn.winfo_ismapped()
    w.mode.set("Honda REF");pump();assert len(w.tree.get_children())==37
    w.search.set("knock");pump();assert len(w.tree.get_children())==3
    w.search.set("");pump()
    capture(w.win,"AlonePerfs_Honda_CAN_Parameter_Catalog.png")
    w.close();pump()
    g=GraphGroupEditor(app);g.fill(1);pump()
    g.picker.filter.set("Tuning");g.picker.search.set("battery");pump();assert "battery_v" in g.switches
    g.switches["battery_v"].invoke();pump()
    g.picker.filter.set("Advanced");g.picker.search.set("knock");pump();assert len(g.switches)==3
    g.switches["h_fd_da11_knock_control"].invoke();pump()
    capture(g.win,"AlonePerfs_Honda_CAN_Graph_Channels.png")
    g.apply();pump();assert "battery_v" in app.prefs["graph_groups"][1]["channels"]
    assert "h_fd_da11_knock_control" in app.prefs["graph_groups"][1]["channels"]
    app.configure_runtime_tabs([{"name":"CAN values","widgets":[dc.widget("battery_v","Gauge"),dc.widget("h_fd_da11_knock_control","Digital")]}])
    pump();assert set(app.metric)=={"battery_v","h_fd_da11_knock_control"}
    # No fake data is displayed for expanded live-only fields in simulation.
    assert "battery_v" not in app.data
    app.log=[{"_t":1,"stamp":"2026-12-28T12:00:00+00:00","source":"ecu_obd","rpm":750,"battery_v":14.01,"h_fd_da11_knock_control":.99,"sample_request":"226662_DA11","sample_fields":"h_fd_da11_knock_control","response_raw":"AA"},{"_t":2,"stamp":"2026-12-28T12:00:01+00:00","source":"ecu_obd","rpm":800,"battery_v":14.02,"h_fd_da11_knock_control":1.01,"sample_request":"0177","sample_fields":"","response_raw":"ABCD"}]
    exported=[];app.export_csv=lambda name,rows:exported.extend(rows)
    app.export_log();assert all(k in exported[0] for k in ("battery_v","h_fd_da11_knock_control","sample_request","response_raw"))
    app.open_log_viewer();pump();assert "h_fd_da11_knock_control" in app.log_viewer.data.channels
    r=RuntimeDesigner(app);pump();assert any("Knock control" in name for name in r.channel_options)
    r.win.destroy();pump()
    assert not errors,errors
    print("PASS: Honda catalog, searchable modern switches, Honda REF filters, group persistence, runtime, expanded CSV, integrated log viewer")
finally:root.destroy()
