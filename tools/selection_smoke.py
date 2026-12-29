"""Real Tk 20x20 motion events. Ensure data, mesh and grid objects are retained."""
import sys,time,statistics,tkinter as tk
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop

root=tk.Tk()
root.tk.call("tk","scaling",96/72)
app=Desktop(root,preferences={},auto_updates=False)
root.geometry("1920x1080+0+0")
errors=[]
root.report_callback_exception=lambda *e:errors.append(str(e[1]))

def event(row,col,shift=0):
    x,y,w,h=app.map_geom
    # This benchmark targets exact cell centers. A hidden center is not a
    # mouse position: an out-of-window drag now requests timed edge scrolling.
    c=app.canvas
    tx,ty=int(x+(col+.5)*w),int(y+(row+.5)*h)
    _,_,width,height=map(int,c.cget("scrollregion").split())
    if not 18<=tx-c.canvasx(0)<c.winfo_width()-18:
        c.xview_moveto(max(0,tx-c.winfo_width()//2)/width)
    if not 18<=ty-c.canvasy(0)<c.winfo_height()-18:
        c.yview_moveto(max(0,ty-c.winfo_height()//2)/height)
    point=SimpleNamespace(x=int(tx-c.canvasx(0)),y=int(ty-c.canvasy(0)),state=shift)
    assert 0<=point.x<c.winfo_width() and 0<=point.y<c.winfo_height(),point
    return point

def pump():
    end=time.monotonic()+.25
    while time.monotonic()<end:root.update();time.sleep(.005)
    assert not errors,errors

try:
    pump()
    app.reset_demo("RNA-Y330 SD PW")
    app.switch_workspace("Fuel")
    pump()
    assert app.ws.active.rows==app.ws.active.cols==20
    for mode in ("2D","Stack","Split"):
        app.set_view(mode);pump()
        app.select_cell(event(0,0));root.update()
        ids=app.canvas.find_withtag("map")
        mesh=app.preview.find_withtag("surface")
        assert len(ids)==400 and (mode=="2D" or len(mesh)==361)
        times=[]
        for step in range(80):
            col=19-abs(19-step%38)
            row=col//2
            start=time.perf_counter()
            app.drag_cell(event(row,col))
            root.update()
            times.append((time.perf_counter()-start)*1000)
        app.end_map_drag()
        assert app.ws.sel==app.painted_selection==(0,0,row,col),(mode,app.ws.sel,app.painted_selection,row,col)
        assert app.canvas.find_withtag("map")==ids and app.preview.find_withtag("surface")==mesh
        app.select_cell(event(19,19))
        for i in range(18,-1,-1):app.drag_cell(event(i,i))
        app.end_map_drag()
        assert len(app.ws.selected())==400 and app.painted_selection==(19,19,0,0)
        assert app.inspector.payload[-1]==400
        app.select_cell(event(17,17,1));app.end_map_drag()
        assert len(app.ws.selected())==9
        app.key_cell(-1,0,True)
        assert len(app.ws.selected())==12
        assert not errors,errors
        print(mode,"Full HD, drag + update median/p95 ms",round(statistics.median(times),2),round(sorted(times)[75],2))
    app.select_cell(event(0,0));app.end_map_drag()
    app.begin_inline("2.555");app.commit_inline(0,1)
    assert app.ws.sel==(0,1,0,1) and app.ws.active.cells[0]==2.555
    assert "1 changed" in app.selection.cget("text")
    app.keyboard_undo()
    assert not app.ws.changes()
    print("PASS retained grid, 3D points, fast release, reverse range, Shift and edit")
finally:root.destroy()
