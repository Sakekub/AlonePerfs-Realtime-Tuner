"""Real Tk bindings, simulated maps only. No physical device is opened."""
from pathlib import Path
from types import SimpleNamespace as Event
from unittest.mock import patch
import os,sys,tempfile,tkinter as tk,time,traceback
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
import appearance

def pump(seconds=0):
    end=time.monotonic()+seconds
    while True:
        root.update()
        if errors:raise errors[0]
        if time.monotonic()>=end:break
        time.sleep(.006)

def snap(widget,filename):
    if not os.environ.get("DTS_PREVIEWS"):return
    from PIL import ImageGrab
    pump(.07)
    x,y=widget.winfo_rootx(),widget.winfo_rooty()
    ImageGrab.grab(bbox=(x,y,x+widget.winfo_width(),y+widget.winfo_height()),xdisplay=os.environ['DISPLAY']).save(Path(os.environ["DTS_PREVIEWS"])/filename)

def vertex(c,wanted=(10,16)):
    p=c.surface_points
    for key in sorted(p,key=lambda k:abs(k[0]-wanted[0])+abs(k[1]-wanted[1])):
        x,y,_=p[key]
        x,y=round(x),round(y)
        if 8<x<c.winfo_width()-8 and 56<y<c.winfo_height()-25 and c.surface_layer.pick(c,x,y)==key:
            return key,x,y
    raise AssertionError("no visible points")

def press(c,key):
    c.focus_force()
    pump()
    c.event_generate("<KeyPress-"+key+">")
    c.event_generate("<KeyRelease-"+key+">")
    pump()

def report(typ,reason,tb):
    errors.append(reason)
    traceback.print_exception(typ,reason,tb)

with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'LOCALAPPDATA':tmp}):
    root=tk.Tk()
    root.tk.call("tk","scaling",96/72)
    errors=[]
    root.report_callback_exception=report
    app=Desktop(root,preferences=appearance.track_studio(),auto_updates=False)
    root.geometry("1350x930+0+0")
    try:
        app.reset_demo("RNA-Y330 SD PW")
        app.switch_workspace("Tuning",persist=False)
        app.set_view("2D")
        pump(.46)
        ws=app.ws
        assert {float(app.plot.itemcget(i,"width")) for i in app.plot.find_withtag("plot_trace")}=={1.}
        for index,step in [(0,.1),(1,.1),(2,.5),(3,.5),(4,.001)]:
            app.choose_map_index(index)
            pump()
            m=ws.active
            if index!=4:app.step.set("3.2")
            for block in [(2,3,2,3),(5,6,1,2)]:
                app.selection_changed(block)
                original=m.cells[:]
                press(app.canvas,"Prior")
                expected=[round(v+step,m.dp) if i in ws.selected() else v for i,v in enumerate(original)]
                assert m.cells==expected,(index,m.id,m.cells[ws.selected()[0]],expected[ws.selected()[0]])
                press(app.canvas,"Next")
                assert m.cells==original
            print(m.id,"single + range",step,"OK")
        app.choose_map_index(0)
        ws.undo.clear()
        m=ws.active
        ws.select(10,16,10,16)
        ws.edit("set",9.463)
        app.draw_map()
        press(app.canvas,"Prior")
        assert m.cells[216]==9.563
        press(app.canvas,"Next")
        assert m.cells[216]==9.463
        press(app.canvas,"Next")
        assert m.cells[216]==9.363
        press(app.canvas,"Prior")
        print("5000 rpm / 53.2 kPa    9.463 + 0.100 = 9.563    9.463 - 0.100 = 9.363")
        app.toggle_map_focus()
        for mode in ("Split","3D","Stack"):
            app.set_view(mode)
            app.reset_surface()
            pump(.12)
            if mode=="Split":
                app.surface_yaw,app.surface_elevation=202,48
                app.flush_surface()
                pump()
            c=app.canvas if mode=="3D" else app.preview
            c.focus_force()
            pump()
            key,x,y=vertex(c)
            print(mode,key,x,y,c.winfo_width(),c.winfo_height())
            i=key[0]*m.cols+key[1]
            before=m.cells[:]
            n=len(ws.undo)
            c.event_generate("<Motion>",x=x,y=y)
            c.event_generate("<ButtonPress-1>",x=x,y=y,time=1000)
            pump()
            assert app.points.drag and ws.sel==(*key,*key) and c.find_withtag("point_tip")
            c.event_generate("<ButtonRelease-1>",x=x,y=y,time=1010)
            assert n==len(ws.undo) and not app.points.drag
            assert c.surface_value.cget("text")==f"{m.cells[i]:.{m.dp}f} {m.unit}"
            press(c,"Prior")
            assert m.cells[i]==round(before[i]+.1,m.dp)
            if mode=="Split":snap(app.workspace_widgets["map"],"Didis_PageUp_079.png")
            press(c,"Next")
            assert m.cells==before
            n=len(ws.undo)
            key,x,y=vertex(c,key)
            c.event_generate("<ButtonPress-1>",x=x,y=y,time=2000)
            assert app.points.drag
            with patch.object(app,"draw_map",side_effect=AssertionError("full redraw in drag")):
                for step in range(1,26):c.event_generate("<B1-Motion>",x=x,y=y-step,state=256)
                pump()
                assert m.cells==before and app.points.drag.current>before[i]
                assert c.surface_value.cget("text")==f"{app.points.drag.current:.{m.dp}f} {m.unit}"
                if mode!="3D":assert float(app.canvas.itemcget(f"cell_{i}","text"))==app.points.drag.current
                if mode=="Split":snap(app.canvasbox,"Didis_Point_079.png")
            c.event_generate("<ButtonRelease-1>",x=x,y=y-25,time=2100)
            pump()
            assert len(ws.undo)==n+1 and m.cells[i]>before[i] and sum(u!=v for u,v in zip(before,m.cells))==1
            c.event_generate("<Control-z>")
            pump()
            assert m.cells==before and len(ws.undo)==n and ws.sel==(*key,*key)
            c.event_generate("<ButtonPress-1>",x=x,y=y,time=3000)
            c.event_generate("<B1-Motion>",x=x,y=y+21,state=256)
            assert app.points.drag.current<before[i]
            c.event_generate("<Escape>")
            c.event_generate("<ButtonRelease-1>",x=x,y=y+21,time=3100)
            pump()
            assert not app.points.drag and m.cells==before and len(ws.undo)==n
            dst,x1,y1=vertex(c,(8,4))
            c.event_generate("<ButtonPress-1>",x=x,y=y,time=4000,state=1)
            c.event_generate("<B1-Motion>",x=x1,y=y1,state=257)
            c.event_generate("<ButtonRelease-1>",x=x1,y=y1,time=4100)
            assert ws.sel==(*dst,*dst) and m.cells==before and len(ws.undo)==n
            press(c,"Left")
            assert ws.sel[3]==dst[1]+(1 if mode=="Split" else -1)
            # The Split fixture is yaw 202. The table must still obey its own axes.
            if mode!="3D":
                prior=ws.sel
                press(app.canvas,"Left")
                assert ws.sel[3]==prior[3]-1
                press(app.canvas,"Right")
                assert ws.sel==prior
            app.mode="offline"
            c.event_generate("<ButtonPress-1>",x=x,y=y,time=5000)
            c.event_generate("<ButtonRelease-1>",x=x,y=y-32,time=5100)
            press(c,"Next")
            assert m.cells==before and len(ws.undo)==n
            app.mode="demo"
            print("PASS",mode,"point select, step, preview, undo, Esc, browse and lock")
        assert not errors
    finally:root.destroy()
