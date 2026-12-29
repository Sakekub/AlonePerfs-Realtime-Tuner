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
        # The table initially has focus. P pins a hover, even if the mouse leaves.
        now=time.monotonic()
        app.history.clear()
        for j in range(201):
            app.history.append({"_t":now-20+j*.1,"rpm":1000+20*j,"map":42.+j*.2})
        p.live()
        pump()
        app.canvas.focus_force()
        pump()
        left,right=p.rect
        c.event_generate("<Motion>",x=(left+right)//2,y=12)
        pump()
        assert p.hovering and p.source=="live" and p.index is not None
        selected=p.value("rpm")
        app.canvas.event_generate("<KeyPress-p>")
        pump()
        c.event_generate("<Leave>")
        pump()
        assert p.source=="paused" and p.pinned and root.focus_get() is c
        assert p.value("rpm")==selected and p.start>0
        index=p.index
        sel=app.ws.sel
        c.event_generate("<Left>");pump()
        assert p.index==index-1 and app.ws.sel==sel
        verify()
        c.event_generate("<Right>");pump()
        assert p.index==index
        span=p.end-p.start
        c.event_generate("<Down>");pump()
        assert p.end-p.start>span
        c.event_generate("<Up>");pump()
        assert abs(p.end-p.start-span)<1e-5 and p.index==index
        c.event_generate("<Shift-Left>");pump()
        assert p.index<index-1 and p.start<=p.data.times[p.index]<=p.end
        verify()
        c.event_generate("<Home>");pump()
        assert p.index==0 and p.start==0
        c.event_generate("<End>");pump()
        assert p.index==p.data.count-1
        c.event_generate("<KeyPress-p>");pump()
        assert p.source=="live" and not p.pinned
        app.canvas.focus_force();pump()
        app.canvas.event_generate("<KeyPress-P>");pump()
        assert p.source=="paused" and root.focus_get() is c
        saved=p.index
        left,top,cw,ch=app.map_geom
        x,y=round(left+cw*1.5),round(top+ch*1.5)
        app.canvas.event_generate("<Button-1>",x=x,y=y)
        app.canvas.event_generate("<ButtonRelease-1>",x=x,y=y)
        pump()
        assert root.focus_get() is app.canvas
        old=app.ws.sel
        app.canvas.event_generate("<Right>");pump()
        assert app.ws.sel!=old and p.index==saved
        app.canvas.event_generate("<KeyPress-p>");pump()
        assert p.source=="live"
        print("PASS P pins hover, arrow movement, zoom, fast seek, fit boundaries, table focus")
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
        viewer=app.log_viewer
        assert viewer.canvas is root.focus_get()
        span=viewer.end-viewer.start
        viewer.canvas.event_generate("<Up>");pump()
        assert viewer.end-viewer.start<span
        viewer.canvas.event_generate("<Down>");pump()
        assert abs(viewer.end-viewer.start-span)<1e-5
        viewer.canvas.event_generate("<Left>");pump()
        assert viewer.cursor==1
        viewer.canvas.event_generate("<Right>");pump()
        assert viewer.cursor==2
        viewer.toggle_play()
        viewer.canvas.event_generate("<KeyPress-p>");pump()
        assert not viewer.playing
        app.log_viewer.seek(1)
        app.switch_workspace("Fuel Log");pump()
        assert p.index==1 and not app.log_viewer.visible;verify()
        app.apply_preferences(dict(app.prefs));pump()
        p=app.map_log
        assert p.source=="file" and p.index==1;verify()
        p.live();pump(.3);assert p.source=="live"
        app.record();pump(.3)
        app.canvas.focus_force();pump()
        app.canvas.event_generate("<KeyPress-p>");pump()
        before=len(app.log)
        snap=p.data
        pump(.25)
        assert p.source=="paused" and p.data is snap and app.recording and len(app.log)>before
        p.canvas.event_generate("<KeyPress-p>");pump()
        assert p.source=="live" and app.recording
        app.stop_record();p.recorded();pump()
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
