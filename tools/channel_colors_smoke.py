"""Exercise shared Runtime / Datalog colors, simulated signals, isolated settings."""
import os,sys,tempfile,time,tkinter as tk
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import appearance
from desktop import Desktop
from channel_colors import SWATCHES

def verify(restart=False):
    root=tk.Tk()
    root.tk.call("tk","scaling",96/72)
    errors=[]
    root.report_callback_exception=lambda *exc:errors.append(str(exc[1]))
    def pump():
        until=time.monotonic()+.10
        while time.monotonic()<until:
            root.update()
            assert not errors,errors
            time.sleep(.006)
    app=Desktop(root,auto_updates=False)
    root.geometry("1920x1080+0+0")
    def check_runtime(key,tone):
        c=app.runtime_board.canvas
        texts=[c.itemcget(i,"fill") for i in c.find_withtag(key) if c.type(i)=="text"]
        assert texts and set(texts)=={tone},(key,texts,tone)
        if key in app.runtime_board.strips:
            assert c.itemcget(app.runtime_board.strips[key][3],"fill")==tone
    white="#ffffff"
    blue=SWATCHES[7]
    try:
        pump()
        if restart:
            check_runtime("rpm",blue)
            assert app.channel_color("loop")=="#ffaabb"
            d=app.open_channel_colors("rpm");pump()
            d.reset();d.apply();pump()
            check_runtime("rpm",white)
            assert not appearance.load()["channel_colors"]
            print("PASS: restart, reset to white, saved settings")
            return
        check_runtime("rpm",white)
        check_runtime("loop",white)
        app.pause_plot()
        app.draw_plot()
        state=list(app.review)
        r=app.plot_renderer
        assert app.plot.itemcget(r.pool["g0:rpm"][0],"fill")==white
        c=app.runtime_board.canvas
        x,y,w,h=app.runtime_board.rects["map"]
        c.event_generate("<Button-3>",x=x+5,y=y+5)
        pump()
        assert app.runtime_popup.color_key=="map"
        app.runtime_popup.choose(5)
        pump()
        root.grab_current().destroy()
        d=app.open_channel_colors("rpm");pump()
        d.hex.set("bad")
        d.apply()
        assert d.win.winfo_exists() and not d.valid
        d.buttons[7].event_generate("<Button-1>",x=5,y=5);pump()
        assert d.pending["rpm"]==blue
        d.channel.current(d.keys.index("loop"))
        d.channel.event_generate("<<ComboboxSelected>>")
        d.hex.set("#FFAABB")
        d.apply();pump()
        check_runtime("rpm",blue)
        check_runtime("loop","#ffaabb")
        assert app.plot_frozen and app.review==state
        assert app.plot.itemcget(r.pool["g0:rpm"][0],"fill")==blue
        for mode in ("Stacked","Overlay","Groups"):
            app.set_graph_mode(mode);pump()
            token="g0:rpm" if mode=="Groups" else "rpm"
            assert app.plot.itemcget(r.pool[token][0],"fill")==blue
            if mode=="Stacked":assert all(app.plot.itemcget(item,"fill")==blue for item in r.readouts["rpm"])
            if mode=="Overlay":assert app.plot_legend.winfo_children()[0].cget("fg")==blue
        for style in ("Parameter List","Custom","Hybrid"):
            app.configure_runtime(app.prefs["telemetry_signals"],style)
            pump()
            check_runtime("rpm",blue)
            if style=="Custom":
                m=app.runtime_board.custom_items["rpm"]
                assert c.itemcget(m["needle"],"fill")==blue
        app.log=[dict(r,source="simulation") for r in state]
        app.open_log_viewer();pump()
        v=app.log_viewer
        assert v.cards["rpm"].cget("fg")==blue
        assert v.parameter_labels["rpm"].cget("fg")==blue
        assert v.value_canvas.itemcget(v.cursor_labels["rpm"],"fill")==blue
        d=app.open_channel_colors("rpm");pump()
        d.reset()
        d.win.destroy()
        assert app.channel_color("rpm")==blue
        d=app.open_channel_colors("rpm");pump()
        d.hex.set("#ffbbaa");d.apply();pump()
        assert v.cards["rpm"].cget("fg")=="#ffbbaa"
        check_runtime("rpm","#ffbbaa")
        app.back_to_tune()
        app.configure_channel_colors({**app.prefs["channel_colors"],"rpm":blue})
        pump()
        print("PASS: hardware-independent color menu, paused graph, labels, all layouts, logging, cancel")
    finally:
        if app.log_viewer:app.log_viewer.close(navigate=False)
        for job in root.tk.call("after","info"):root.after_cancel(job)
        root.destroy()
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp:
        os.environ["LOCALAPPDATA"]=temp
        appearance.program_directory=lambda:Path(temp)/"Installed"
        verify()
        verify(True)
