"""Real Tk UI, isolated preferences and demo signals only."""
import os,sys,shutil,tempfile,time,tkinter as tk
from pathlib import Path
from tkinter import ttk
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
from modern_ui import ChannelSwitch,FlatButton
import appearance,workspace_layout

def children(widget):
    for child in widget.winfo_children():
        yield child
        yield from children(child)

def run(reopen=False):
    root=tk.Tk()
    root.tk.call("tk","scaling",96/72)
    errors=[]
    root.report_callback_exception=lambda *e:errors.append(str(e[1]))
    def pump():
        until=time.monotonic()+.15
        while time.monotonic()<until:
            root.update()
            assert not errors,errors
            time.sleep(.01)
    try:
        app=Desktop(root,auto_updates=False)
        root.geometry("1920x1080+0+0")
        pump()
        if reopen:
            assert app.prefs["active_page"]=="Fuel"
            assert len(app.metric)==7 and "rpm" not in app.metric
            assert app.workspace_widgets["explorer"].winfo_ismapped()
            assert app.prefs["workspace_profiles"]["Saved"]==workspace_layout.PRESETS["Wide map"]
            assert app.plot_keys=={"map","tps"}
            print("PASS restored display, graph signals, channels, explorer and saved workspace")
            return
        assert app.prefs["active_page"]=="Ignition" and app.view=="Stack"
        assert app.prefs["graph_mode"]=="Groups" and len(app.metric)==8
        for size in ("1920x1080","1366x768"):
            root.geometry(size+"+0+0")
            pump()
            board=app.runtime_board
            # The compact family workspace reserves space for the datalog at
            # the right. Runtime wraps when its actual canvas is too narrow.
            import math
            rects=list(board.rects.values())
            assert set(board.rects)==set(app.metric) and len(rects)==8
            assert board.geometry_ok(),board.rects
            width=board.canvas.winfo_width()
            height=board.canvas.winfo_height()
            assert all(x>=0 and y>=0 and w>0 and h>0 and x+w<=width for x,y,w,h in rects),rects
            assert not any(workspace_layout.overlap(a,b) for i,a in enumerate(rects) for b in rects[i+1:]),rects
            if board.style=="Hybrid" and width>=400 and height>=73:
                max_cols=min(len(rects),max(1,int(width/(108*board.scale))))
                expected_rows=math.ceil(len(rects)/max_cols)
                assert len({r[1] for r in rects})==expected_rows,rects
            bottom=max(y+h for x,y,w,h in rects)
            scrollregion=tuple(map(float,board.canvas.cget("scrollregion").split()))
            assert scrollregion[3]>=bottom-1,scrollregion
            if bottom>height:assert board.scrollbar.winfo_manager()=="place"
            assert not app.workspace_widgets["explorer"].winfo_ismapped()
            print("PASS",size,len(board.rects),"runtime parameters, adaptive rows",len({r[1] for r in rects}))
        panel=app.runtime_select()
        pump()
        win=root.grab_current()
        combo=next(w for w in children(win) if isinstance(w,ttk.Combobox))
        def switches():
            return [w for w in children(win) if isinstance(w,ChannelSwitch)]
        assert len(switches())==12
        assert panel.count.cget("text")=="8 selected"
        assert switches()[0].title_font.cget("size")==10
        assert win.winfo_width()<=782 and win.winfo_height()<=682
        assert len({w.winfo_x() for w in switches()})==2
        win.geometry("540x650+0+0")
        pump()
        assert len({w.winfo_x() for w in switches()})==1
        assert panel.picker.canvas.yview()[1]<1
        panel.picker.tab_buttons["Ignition"].invoke()
        assert len(switches())==10
        assert combo.get()=="By group"
        panel.picker.search.set("VTEC")
        pump()
        assert switches() and all("VTEC" in w.title for w in switches())
        panel.picker.search.set("")
        win.geometry("1120x860+0+0")
        combo.set("Selected")
        combo.event_generate("<<ComboboxSelected>>")
        pump()
        assert len(switches())==8 and len({w.winfo_x() for w in switches()})==2
        switches()[0].event_generate("<Button-1>",x=20,y=10)
        assert panel.count.cget("text")=="7 selected"
        next(w for w in children(win) if isinstance(w,FlatButton) and w.cget("text")=="Apply & save").invoke()
        pump()
        assert "rpm" not in app.metric and len(app.metric)==7
        app.choose_signals()
        pump()
        win=root.grab_current()
        switches()[0].event_generate("<Button-1>",x=20,y=10)
        next(w for w in children(win) if isinstance(w,FlatButton) and w.cget("text")=="Apply & save").invoke()
        pump()
        assert app.plot_keys=={"map","tps"}
        app.prefs["workspace_profiles"]={"Saved":workspace_layout.PRESETS["Wide map"]}
        app.switch_workspace("Lambda")
        pump()
        assert not app.workspace_widgets["explorer"].winfo_ismapped()
        app.toggle_explorer()
        app.switch_workspace("Fuel")
        pump()
        assert "rpm" not in appearance.load()["telemetry_signals"]
    finally:
        for job in root.tk.call("after","info"):root.after_cancel(job)
        root.destroy()

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as directory:
        os.environ["LOCALAPPDATA"]=directory
        appearance.program_directory=lambda:Path(directory)/"Installed"
        scratch=Path(directory)/"Temp"
        scratch.mkdir()
        os.environ["TEMP"]=os.environ["TMP"]=str(scratch)
        run()
        config=Path(directory)/"Installed"/"Settings"/"settings.json"
        backup=config.with_name("settings.backup.json")
        assert config.read_bytes()==backup.read_bytes()
        shutil.rmtree(scratch)
        run(reopen=True)
        config.write_bytes(b"truncated")
        run(reopen=True)
        assert config.read_bytes()==backup.read_bytes()
        print("PASS Temp removal and restoring a broken local settings file")
