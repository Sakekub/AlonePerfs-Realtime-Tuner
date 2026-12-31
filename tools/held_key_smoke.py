"""Tk repeat bursts, selection changes and comparison to a fresh 3D projection."""
from pathlib import Path
from unittest.mock import patch
import os, sys, tempfile, tkinter as tk, traceback
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import appearance,desktop
from map_surface import SurfaceMesh

def verify():
    root.update_idletasks()
    assert not errors,errors
    m=app.ws.active
    assert m.cells==app.painted_cells and app.change_count==len(app.ws.changes())
    lo,hi=min(m.cells),max(m.cells)
    assert app.map_limits==(lo,hi)
    c=app.canvas
    # Only missing samples use the card background. Flat maps match the 3D midpoint.
    empty_color=appearance.map_palette(app.prefs).card
    assert empty_color=="#17222d",empty_color
    assert desktop.heat_fill(None,lo,hi,empty_color)==empty_color
    if hi==lo:assert desktop.hex_color(.5)!=empty_color
    for i,(rect,text,dot,fill) in enumerate(app.grid_items):
        v=m.cells[i]
        assert c.itemcget(text,"text")==desktop.fmt(v,m.dp)
        expected=desktop.hex_color((v-lo)/(hi-lo) if hi!=lo else .5)
        assert c.itemcget(rect,"fill")==expected,(i,fill,expected)
        assert bool(dot and c.itemcget(dot,"state")!="hidden")==bool(m.cells[i]!=m.original[i])
    c=app.points.canvas()
    if c is None:return
    layer=c.surface_layer
    assert c.surface_map is m
    assert c.find_withtag("surface")==tuple(layer.faces[i] for i in layer.order)
    mesh=SurfaceMesh(m.cells,m.rows,m.cols,m.x,m.y)
    frame=mesh.project(*layer.size,*app.camera())
    for key,p in frame["points"].items():
        assert max(abs(a-b) for a,b in zip(p,c.surface_points[key]))<1e-8
    for j,(corners,value) in enumerate(mesh.faces):
        item=layer.faces[j]
        assert abs(layer.mesh.faces[j][1]-value)<1e-8
        fill=desktop.hex_color((value-lo)/(hi-lo) if hi!=lo else .5)
        assert c.itemcget(item,"fill")==fill,(j,fill,c.itemcget(item,"fill"))
        coords=[v for k in corners for v in frame["points"][k][:2]]
        assert max(abs(a-b) for a,b in zip(coords,c.coords(item)))<1e-8
    x,y,_=frame["points"][app.ws.sel[2:]]
    assert abs(c.coords(c.surface_marker[0])[1]-(y-6))<1e-8

def failed(t,v,tb):
    traceback.print_exception(t,v,tb)
    errors.append(v)

with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"LOCALAPPDATA":tmp}):
    errors=[]
    root=tk.Tk()
    root.report_callback_exception=failed
    root.tk.call("tk","scaling",96/72)
    app=desktop.Desktop(root,preferences=appearance.track_studio(),auto_updates=False)
    root.geometry("1350x930+0+0")
    try:
        app.reset_demo("RNA-Y330 SD PW")
        app.switch_workspace("Tuning",persist=False)
        app.toggle_map_focus()
        for mode in ("Split","Stack","3D","2D"):
            app.set_view(mode)
            app.choose_map_index(0)
            root.update()
            c=app.canvas
            c.focus_force()
            root.update()
            app.ws.select(10,16,10,16)
            app.draw_map()
            root.update()
            ids=c.find_withtag("map")
            surface=app.points.canvas()
            faces=surface.find_withtag("surface") if surface is not None else ()
            if surface is not None:
                surface.focus_force()
                root.update()
                for yaw,right,down in ((0,(0,1),(1,0)),(90,(-1,0),(0,1)),(180,(0,-1),(-1,0)),
                                        (202,(0,-1),(-1,0)),(270,(1,0),(0,-1)),(360,(0,1),(1,0))):
                    app.surface_yaw=yaw
                    app.flush_surface()
                    for key,opposite,delta in (("Right","Left",right),("Down","Up",down)):
                        surface.event_generate("<KeyPress-"+key+">")
                        assert app.ws.sel[2:]==(10+delta[0],16+delta[1]),(mode,yaw,key,app.ws.sel)
                        surface.event_generate("<KeyPress-"+opposite+">")
                        assert app.ws.sel==(10,16,10,16)
                    if mode!="3D":
                        c.focus_force()
                        root.update()
                        c.event_generate("<KeyPress-Right>")
                        assert app.ws.sel==(10,17,10,17)
                        c.event_generate("<KeyPress-Left>")
                        surface.focus_force()
                        root.update()
                app.reset_surface()
                c.focus_force()
                root.update()
            start=app.ws.active.cells[216]
            with patch.object(app,"draw_map",side_effect=AssertionError("full redraw")),patch.object(app,"paint_values",wraps=app.paint_values) as paint:
                for n in range(45):c.event_generate("<KeyPress-Prior>")
                for n in range(15):c.event_generate("<KeyPress-Next>")
                assert app.ws.active.cells[216]==round(start+3,3)
                assert paint.call_count==0 and app.value_job is not None
                verify()
                assert paint.call_count==1
                for n in range(60):app.keyboard_undo()
                verify()
                assert app.ws.active.cells[216]==start
                assert c.find_withtag("map")==ids
                if surface is not None:assert surface.find_withtag("surface")==faces
            print("PASS",mode,"60 presses, one paint, 60 undos")
        app.set_view("Split")
        root.update()
        app.canvas.focus_force()
        root.update()
        for selection in ((0,0,19,19),(0,0,0,0),(10,10,17,18),(19,19,19,19)):
            app.selection_changed(selection)
            for cmd in ("plus","minus"):
                app.page_key(cmd)
                verify()
        app.surface_yaw=212
        app.flush_surface()
        app.selection_changed((2,3,9,12))
        app.step.set("1.25")
        app.edit("plus")
        verify()
        app.keyboard_undo()
        verify()
        app.selection_changed((0,0,19,19))
        app.step.set("0")
        app.edit("set")
        verify()
        n=len(app.ws.undo)
        for i in range(120):app.page_key("minus")
        assert len(app.ws.undo)==n
        app.page_key("plus")
        verify()
        app.selection_changed((3,3,3,3))
        app.page_key("plus")
        verify()
        app.page_key("minus")
        verify()
        app.page_key("plus")
        app.choose_map_index(2)
        root.update()
        assert app.value_job is None and app.ws.active.id=="ignH"
        app.page_key("plus")
        verify()
        print("PASS 400 cells, partial edits, min/max, rotation, limits, flat map, undo and switch")
    finally:root.destroy()
