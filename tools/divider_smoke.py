"""Native docking, keyboard and edge selection. No adapter or network required."""
import os,sys,tempfile,time,tkinter as tk
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import appearance
from desktop import Desktop

errors=[]
temp=tempfile.TemporaryDirectory()
os.environ["LOCALAPPDATA"]=temp.name
appearance.program_directory=lambda:Path(temp.name)/"Installed"
root=tk.Tk()
root.tk.call("tk","scaling",96/72)
root.report_callback_exception=lambda *e:errors.append(str(e[1]))
app=Desktop(root,auto_updates=False)
root.geometry("1280x760+0+0")

def wait(condition=lambda:False,seconds=.22,required=False):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        root.update()
        assert not errors,errors
        if condition():return
        time.sleep(.005)
    if required:raise AssertionError((app.ws.sel,c.xview(),c.yview(),app.edge_pointer))

def hot(letter):
    c.focus_force();root.update()
    c.event_generate("<Control-"+letter+">")
    root.update()

def drag_divider(dx=0,dy=0,cancel=False):
    d=app.divider
    x,y=d.winfo_rootx()+2,d.winfo_rooty()+2
    before=app.workspace_widgets["graph"].winfo_geometry()
    d.begin(SimpleNamespace(x_root=x,y_root=y))
    assert d.drag
    endpoint=SimpleNamespace(x_root=x+dx,y_root=y+dy)
    d.move(endpoint)
    wait(seconds=.09)
    assert d.badge.winfo_ismapped() and d.guide.winfo_ismapped()
    assert app.workspace_widgets["graph"].winfo_geometry()==before
    if cancel:d.cancel()
    else:d.finish(endpoint)
    wait()
    assert not d.drag and not d.badge.winfo_ismapped() and not d.guide.winfo_ismapped()

def select_screen(x,y):
    c.event_generate("<ButtonPress-1>",x=x,y=y)
    assert app.drag is not None

try:
    wait()
    app.reset_demo("RNA-Y330 SD PW");app.switch_workspace("Fuel")
    app.set_view("Stack");app.set_cell_zoom(150)
    wait()
    c=app.canvas
    panes=app.workspace_widgets
    before=panes["graph"].winfo_width()
    assert app.divider.winfo_ismapped()
    drag_divider(-100,0)
    wide=panes["graph"].winfo_width()
    assert wide==before+100,(before,wide)
    assert panes["map"].winfo_width()==panes["telemetry"].winfo_width()
    assert appearance.load()["graph_splits"]==app.prefs["graph_splits"]
    drag_divider(50,0,True)
    assert panes["graph"].winfo_width()==wide
    app.toggle_panel("graph");wait();assert not app.divider.winfo_ismapped()
    app.toggle_panel("graph");wait();assert panes["graph"].winfo_width()==wide
    app.toggle_map_focus();wait();assert not app.divider.winfo_ismapped()
    app.toggle_map_focus();wait()
    # Y330 125%: the horizontal scrollbar, wheel and drag must agree.
    app.set_cell_zoom(125)
    for view in ("Stack","Split","2D"):
        app.set_view(view);wait()
        left,top,cw,ch=app.map_geom
        original=(app.ws.sel,app.ws.active.cells[:],app.camera())
        assert c.xview()[1]<1,(view,c.xview())
        def wheel(w,delta,shift=False,y=100):
            w.event_generate("<MouseWheel>",x=55,y=y,delta=delta,state=int(shift))
            root.update()
        wheel(c,-120,True)
        assert abs(c.canvasx(0)-cw)<=1 and c.canvasy(0)==0,(view,c.xview(),cw)
        wheel(c,120,True)
        assert c.canvasx(0)==0
        wheel(c,-30,y=4)
        assert 0<c.canvasx(0)<cw and c.canvasy(0)==0
        wheel(app.xscroll,120,y=3)
        assert c.canvasx(0)==0
        for button,y in ((1,top//2),(2,100)):
            c.event_generate(f"<ButtonPress-{button}>",x=230,y=y)
            assert app.table_pan
            c.event_generate(f"<B{button}-Motion>",x=140,y=y+20)
            c.event_generate(f"<ButtonRelease-{button}>",x=140,y=y+20)
            root.update()
            assert abs(c.canvasx(0)-90)<=1 and not app.table_pan,(view,c.canvasx(0))
            c.xview_moveto(0);root.update()
        bar=app.xscroll
        bx,by=bar.winfo_width()//6,bar.winfo_height()//2
        print("Horizontal bar",view,bar.winfo_geometry(),bar.get(),bar.identify(bx,by))
        assert bar.winfo_height()>=12 and bar.identify(bx,by).endswith("thumb")
        bar.event_generate("<ButtonPress-1>",x=bx,y=by)
        bar.event_generate("<B1-Motion>",x=bx+64,y=by)
        bar.event_generate("<ButtonRelease-1>",x=bx+64,y=by)
        root.update()
        assert c.canvasx(0)>0
        c.xview_moveto(0);root.update()
        vertical=c.yview()[1]<1
        wheel(c,-120)
        assert (c.canvasy(0)>0 and c.canvasx(0)==0) if vertical else c.canvasx(0)>0
        for i in range(24):wheel(c,-120,True)
        assert c.xview()[1]==1
        for i in range(24):wheel(c,120,True)
        assert c.xview()[0]==0
        assert original==(app.ws.sel,app.ws.active.cells,app.camera())
    app.set_view("3D");wait()
    wheel(c,120)
    assert app.surface_zoom>original[2][2]
    app.reset_surface()
    print("PASS Y330 125% horizontal wheel, Shift, RPM drag, middle pan, thumb, selection and 3D zoom")
    app.set_cell_zoom(150)
    # Real mouse events, held still at viewport edges until the hidden cells arrive.
    for view in ("Stack","Split"):
        app.set_view(view);wait()
        c.xview_moveto(0);c.yview_moveto(0)
        x,y,w,h=app.map_geom
        assert c.xview()[1]<1 and c.yview()[1]<1,(c.xview(),c.yview())
        select_screen(x+w//2,y+h//2)
        ex,ey=c.winfo_width()-1,c.winfo_height()-1
        c.event_generate("<B1-Motion>",x=ex,y=ey)
        wait(lambda:app.ws.sel==(0,0,19,19) and app.edge_job is None,6,True)
        c.event_generate("<ButtonRelease-1>",x=ex,y=ey)
        assert app.painted_selection==(0,0,19,19)
        assert c.xview()[1]==1 and c.yview()[1]==1
        select_screen(ex-10,ey-10)
        c.event_generate("<B1-Motion>",x=-16,y=-16)
        wait(lambda:app.ws.sel==(19,19,0,0) and app.edge_job is None,6,True)
        c.event_generate("<ButtonRelease-1>",x=0,y=0)
        assert c.xview()[0]==0 and c.yview()[0]==0
    app.set_view("Stack");wait()
    x,y,w,h=app.map_geom
    ex,ey=c.winfo_width()-1,c.winfo_height()-1
    select_screen(x+w//2,y+h//2)
    c.event_generate("<B1-Motion>",x=ex+36,y=ey+36)
    wait(lambda:c.xview()[0]>0,3,True)
    c.event_generate("<ButtonRelease-1>",x=ex+36,y=ey+36)
    stopped=(c.xview(),c.yview(),app.ws.sel)
    wait()
    assert stopped==(c.xview(),c.yview(),app.ws.sel) and app.edge_job is None
    # Returning to the interior or changing focus must cancel even the initial timer.
    c.xview_moveto(0);c.yview_moveto(0)
    c.focus_force();root.update()
    select_screen(x+w*3,y+h*2)
    c.event_generate("<B1-Motion>",x=ex,y=h*2)
    assert app.edge_job is not None
    c.event_generate("<B1-Motion>",x=ex//2,y=ey//2)
    wait()
    assert c.xview()[0]==0 and app.edge_job is None
    c.event_generate("<B1-Motion>",x=ex,y=h*2)
    assert app.edge_job is not None
    root.focus_force();root.update()
    assert app.edge_job is None and app.drag is None
    c.event_generate("<ButtonRelease-1>",x=ex,y=h*2)
    hot("a");assert app.ws.sel==(0,0,19,19) and len(app.ws.selected())==400
    hot("c");block=root.clipboard_get()
    assert len(block.splitlines())==20 and all(len(row.split("\t"))==20 for row in block.splitlines())
    root.clipboard_clear();root.clipboard_append("1.250")
    hot("v");assert app.ws.active.cells==[1.25]*400
    hot("z");assert not app.ws.changes()
    app.selection_changed((0,0,0,0))
    root.clipboard_clear();root.clipboard_append("1.000\t2.000\r\n3.000\t4.000\r\n")
    hot("v");assert app.ws.sel==(0,0,1,1)
    hot("c")
    app.selection_changed((3,4,3,4))
    hot("v");assert app.ws.sel==(3,4,4,5)
    assert app.ws.copy_text()=="1.000\t2.000\n3.000\t4.000"
    hot("z");hot("z")
    assert not app.ws.changes()
    app.begin_inline("1.23")
    app.inline.focus_force();root.update()
    selected=app.ws.sel
    app.inline.event_generate("<Control-a>");root.update()
    assert app.ws.sel==selected and app.inline
    app.cancel_inline()
    app.switch_workspace("Ignition");wait()
    assert panes["graph"].winfo_width()==wide
    hot("a");assert len(app.ws.selected())==200
    app.divider.reset();wait()
    assert panes["graph"].winfo_width()==before
    app.switch_workspace("Tuning");wait()
    assert app.divider.split.axis==1
    height=panes["graph"].winfo_height()
    drag_divider(0,-65)
    assert panes["graph"].winfo_height()==height+65
    assert not errors,errors
    print("PASS both divider axes, save, cancel, reset, hidden cells, edge scrolling, Ctrl+A/C/V/Z")
finally:
    root.destroy();temp.cleanup()
