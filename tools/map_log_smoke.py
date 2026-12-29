"""Real Tk navigation and synthetic log. No CAN hardware or user settings."""
import os,sys,tempfile,time,traceback,tkinter as tk
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
from map_log import CHANNEL_SETS,trace_cell
import appearance

def pump(delay=.10):
    stop=time.monotonic()+delay
    while time.monotonic()<stop:
        root.update()
        assert not errors,errors
        time.sleep(.004)

def verify():
    table=app.ws.active
    cell=trace_cell((table.x,table.y),p.value("rpm"),p.value("map"))
    assert app.last_cursor==cell,(app.last_cursor,cell)
    assert set(app.trace_cells)==({cell} if cell is not None else set())
    assert app.preview.log_point==app.preview.surface_points.get(cell)
    assert not app.ws.changes() and not app.ws.undo

with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"LOCALAPPDATA":tmp}):
    root=tk.Tk();errors=[]
    root.report_callback_exception=lambda *e:errors.append("".join(traceback.format_exception(*e)))
    root.tk.call("tk","scaling",96/72)
    try:
        app=Desktop(root,preferences=appearance.track_studio(),auto_updates=False)
        root.geometry("1350x928+0+0");pump()
        app.reset_demo("RNA-Y330 SD PW");app.switch_workspace("Fuel Log");pump(.35)
        p=app.map_log;c=p.canvas
        assert p.source=="live" and p.data.count>0 and app.view=="Split"
        assert tuple(p.items)==CHANNEL_SETS["Fuel Log"]
        assert p.winfo_rooty()>app.canvas.winfo_rooty()
        path=Path(tmp)/"map.csv"
        path.write_text("time,rpm,map,ign,lambda,afr\n0,500,20,30,1,14.7\n1,1000,45,26,1,14.7\n2,4913,91.5533,23.1,0.866,12.71\n3,,45,22,,\n4,5000,140,17,,\n")
        with patch("log_viewer.filedialog.askopenfilename",return_value=str(path)):p.open_csv()
        for _ in range(50):
            pump(.08)
            if p.source=="file":break
        assert p.data.count==5
        original=app.ws.sel
        left,right=p.rect;x=(left+right)//2
        c.event_generate("<Motion>",x=left+4,y=10);pump();assert p.index==0
        c.event_generate("<ButtonPress-1>",x=left+4,y=10)
        c.event_generate("<B1-Motion>",x=x,y=10,state=256)
        pump();assert p.index==2;verify()
        c.event_generate("<ButtonRelease-1>",x=x,y=10);pump()
        assert app.last_cursor==(17,16) and app.ws.sel==original
        app.surface_yaw+=90;app.flush_surface();pump();verify()
        app.toggle_trace();pump();assert app.last_cursor is None and app.preview.log_point is None
        app.toggle_trace();pump();verify()
        c.focus_force();pump();c.event_generate("<Right>");pump()
        assert p.index==3 and p.value("lambda") is None;verify()
        c.event_generate("<MouseWheel>",delta=-120,x=x,y=12);pump()
        assert p.index==4 and app.last_cursor is None;verify()
        c.event_generate("<Left>");c.event_generate("<Left>");pump()
        assert p.index==2 and app.ws.sel==original;verify()
        app.choose_map_index(app.family_indices("Fuel")[-1]);pump()
        assert "high" in app.ws.active.id.lower();verify()
        app.switch_workspace("Ignition Log");pump()
        assert tuple(p.items)==CHANNEL_SETS["Ignition Log"]
        assert p.index==2 and app.last_cursor==(7,14);verify()
        app.open_log_viewer();pump()
        assert app.log_viewer.cursor==2 and app.log_viewer.visible
        app.log_viewer.seek(1)
        app.switch_workspace("Fuel Log");pump()
        assert p.index==1 and not app.log_viewer.visible;verify()
        app.apply_preferences(dict(app.prefs));pump()
        p=app.map_log
        assert p.source=="file" and p.index==1;verify()
        p.live();pump(.3);assert p.source=="live"
        app.record();pump(.3);app.stop_record();p.recorded();pump()
        assert p.data.count and p.source=="recording" and p.value("lambda") is not None
        p.select(1);pump()
        app.switch_workspace("Logging");pump()
        assert app.log_viewer.data is p.data and app.log_viewer.cursor==p.data.times[1]
        app.switch_workspace("Fuel Log");pump()
        assert p.index==1
        app.switch_workspace("Fuel");pump()
        assert not p.winfo_ismapped() and app.view==app.prefs["family_view"]
        print("PASS 2D/3D, drag, wheel, keys, cam, rotation, trace toggle, CSV, logging handoff, missing data, live and recorded")
    finally:root.destroy()
