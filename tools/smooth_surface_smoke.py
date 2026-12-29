"""Native event bursts: retain depth, colors and markers through view changes."""
from pathlib import Path
from types import SimpleNamespace as E
from unittest.mock import patch
import os, sys, tempfile, tkinter as tk
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
import appearance

with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"LOCALAPPDATA":tmp}):
    root=tk.Tk()
    errors=[]
    root.report_callback_exception=lambda *a:errors.append(a[1])
    try:
        app=Desktop(root,preferences=appearance.track_studio(),auto_updates=False)
        app.reset_demo("RNA-Y330 SD PW")
        for mode in ("3D","Stack","Split"):
            app.set_view(mode);root.update();app.reset_surface()
            full=mode=="3D"
            c=app.canvas if full else app.preview
            layer=c.surface_layer
            ids=c.find_withtag("surface")
            assert len(ids)==361
            before={k:c.itemcget(k,"fill") for k in ids}
            start=app.select_cell if full else app.begin_preview_drag
            move=app.drag_cell if full else app.drag_preview
            finish=app.end_map_drag if full else app.end_preview_drag
            start(E(x=5,y=20))
            with patch.object(app,"draw_map",side_effect=AssertionError("full repaint")),patch.object(layer,"move",wraps=layer.move) as motion:
                for n in range(800):move(E(x=n,y=n%105))
                assert motion.call_count==1 and app.surface_job is not None
                finish()
                assert motion.call_count==2 and app.surface_job is None
                assert layer.camera==app.camera() and (full or app.preview_drag is None)
                assert tuple(layer.faces[i] for i in layer.order)==c.find_withtag("surface")
                assert all(c.itemcget(k,"fill")==before[k] for k in ids)
                for n in range(20):app.zoom_preview(1)
                app.flush_surface()
                assert layer.camera[2]==1.8
                app.reset_surface()
                assert layer.camera==(36.,32.,1.) and c.find_withtag("surface")==ids
                x,y,_=c.surface_points[app.ws.sel[2:]]
                assert abs(c.coords(c.surface_marker[0])[0]-(x-6))<1e-6
            if not full:
                app.edit("plus");app.flush_values();assert c.surface_layer is layer and c.find_withtag("surface")==ids
            app.zoom_preview(-1);app.set_view("2D");root.update()
            assert app.surface_job is None and not app.canvas.find_withtag("surface")
        assert not errors,errors
        print("PASS retained 3D, stack and split, 800 events, release, reset, color/depth, edit and switch")
    finally:root.destroy()
