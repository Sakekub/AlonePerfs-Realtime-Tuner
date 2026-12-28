"""Exercise native Log Analysis context actions without hardware."""
import os,sys,time,tkinter as tk
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
from modern_ui import FlatButton
import appearance
root=tk.Tk();root.tk.call("tk","scaling",96/72);errors=[]
root.report_callback_exception=lambda *e:errors.append(str(e[1]))
app=Desktop(root,preferences=appearance.normalize({}),auto_updates=False)
root.geometry("1920x1080+0+0")
def pump(t=.25):
    end=time.monotonic()+t
    while time.monotonic()<end:root.update();time.sleep(.004)
def descendants(w):
    for c in w.winfo_children():
        yield c
        yield from descendants(c)
def capture(filename,bbox=(0,0,1920,1080)):
    if os.getenv("CAPTURE_DIR"):
        from PIL import ImageGrab
        ImageGrab.grab(bbox=bbox,xdisplay=os.environ["DISPLAY"]).save(Path(os.environ["CAPTURE_DIR"])/filename)
def invoke(menu,label):
    assert menu.entrycget(label,"state")=="normal"
    menu.invoke(label)
try:
    pump();app.reset_demo("Stock Honda");app.switch_workspace("Ignition");app.record()
    pump(8);app.record();app.open_log_viewer();pump()
    v=app.log_viewer;v.follow.set(False);v.change_follow();v.fit();v.seek(v.data.duration*.6);pump()
    assert len(v.parameter_rows)>=10
    assert not any(w.winfo_class() in ("Checkbutton","TCheckbutton") for w in descendants(v.win))
    assert v.follow_btn.cget("text")=="Follow: OFF"
    # All parameters continue to show cursor values even when their graph is hidden.
    before=set(v.parameter_rows);values={k:w.cget("text") for k,w in v.parameter_labels.items()}
    assert "rpm" in v.selected
    menu=v.build_parameter_menu("rpm")
    assert all(menu.type(i) not in ("checkbutton","radiobutton") for i in range(menu.index("end")+1))
    invoke(menu,"Hide from graph");pump()
    assert "rpm" not in v.selected and set(v.parameter_rows)==before and v.parameter_labels["rpm"].cget("text")==values["rpm"]
    menu=v.build_parameter_menu("rpm");invoke(menu,"Show on graph");pump();assert "rpm" in v.selected
    # Left click only reads values, never toggles a graph.
    snapshot=v.selected[:];v.parameter_rows["rpm"].event_generate("<Button-1>",x=10,y=10);pump();assert v.selected==snapshot
    menu=v.build_parameter_menu("map");invoke(menu,"Show only this parameter");pump();assert v.selected==["map"]
    menu=v.build_parameter_menu();invoke(menu,"Hide all graphs");pump();assert v.selected==[] and set(v.parameter_rows)==before
    v.data.append({"_t":v.data.duration+1+v.data.origin,"battery_v":14.1,"source":"simulation"},v.data.origin+v.data.duration+1)
    v.rebuild_channels();v.draw();pump();assert v.selected==[] and "battery_v" in v.parameter_rows
    # Searchable chooser, via context menu; exercise actual Show/Hide controls.
    menu=v.build_parameter_menu();invoke(menu,"Choose graph channels…");pump()
    w=v.channel_dialog;assert w and w.winfo_exists()
    assert not any(x.winfo_class() in ("Checkbutton","TCheckbutton") for x in descendants(w))
    lists=[x for x in descendants(w) if isinstance(x,tk.Listbox)];assert len(lists)==2
    av,shown=lists;assert av.size()==len(v.choices) and shown.size()==0
    for i,item in enumerate(av.get(0,"end")):
        if item.startswith("Engine speed") or item.startswith("Manifold pressure"):av.selection_set(i)
    buttons={x.cget("text"):x for x in descendants(w) if isinstance(x,FlatButton)}
    buttons["Show on graph →"].invoke();pump();assert set(v.selected)=={"rpm","map"} and shown.size()==2
    shown.selection_set(0);buttons["← Hide from graph"].invoke();pump();assert len(v.selected)==1 and shown.size()==1
    buttons["Done"].invoke();pump();assert v.channel_dialog is None
    # Follow is a button, not a checkbox; cursor seek still switches it off.
    v.follow_btn.invoke();pump();assert v.follow.get();v.seek(v.data.duration*.55);pump();assert not v.follow.get()
    v.set_graph_channels(["rpm","map","tps","ign","stft","ect"]);v.fit();v.seek(v.data.duration*.64);pump()
    capture("AlonePerfs_v065_Log_Analysis_FullHD.png")
    # Dispatch a real Tk right-click event. On Windows the native menu
    # can enter a modal OS loop requiring a human click, so intercept only
    # the actual post call in unattended CI. The menu construction and event
    # binding are still exercised, and its commands were invoked above.
    row=v.parameter_rows["maf"]
    coords={"x":12,"y":12,"rootx":row.winfo_rootx()+12,"rooty":row.winfo_rooty()+12}
    if sys.platform=="win32":
        from unittest.mock import patch
        with patch.object(tk.Menu,"tk_popup",autospec=True) as post:
            row.event_generate("<Button-3>",**coords);pump()
            menu=v.parameter_menu
            post.assert_called_once_with(menu,coords["rootx"],coords["rooty"])
            assert menu.index("Show on graph") is not None
    else:
        row.event_generate("<Button-3>",**coords);pump()
        menu=v.parameter_menu;assert menu.winfo_ismapped()
        assert menu.index("Show on graph") is not None
        capture("AlonePerfs_v065_Log_Right_Click_FullHD.png")
        capture("AlonePerfs_v065_Log_Right_Click_Detail.png",(1400,125,1920,720))
        menu.unpost();pump()
    assert not errors,errors
    print("PASS: no visible ticks; row right-click show/hide, graph-only, hide all, visible values, new channel, chooser, follow, fullscreen")
finally:root.destroy()
