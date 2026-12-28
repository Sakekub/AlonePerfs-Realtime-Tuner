"""Exercise the native F3, R, scan status and CSV path. Mock adapter only."""
from pathlib import Path
import sys,time,os,tempfile,tkinter as tk
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
from parameter_ui import CanParameterWindow
from log_model import LogData

class Adapter:
    path="test"
    def __init__(self,t):self.t=t
    def read_pid(self,pid,length):
        if pid==12:return bytes(2)
        if pid==0:return (1<<(32-12)).to_bytes(4,"big")
    def read_calids(self,stop):return ("37805-RNA-Y330",)
    def close(self):pass

with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"LOCALAPPDATA":d}),patch("logger_session.J2534",Adapter),patch("desktop.messagebox.askyesno",return_value=True):
    root=tk.Tk()
    root.tk.call("tk","scaling",96/72)
    errors=[]
    root.report_callback_exception=lambda *e:errors.append(str(e[1]))
    app=Desktop(root,auto_updates=False)
    def until(condition):
        end=time.monotonic()+4
        while time.monotonic()<end:
            root.update()
            assert not errors,errors
            if condition():return
            time.sleep(.01)
        raise AssertionError((app.phase,app.session.snapshot()["message"]))
    try:
        root.update()
        root.focus_force()
        root.update()
        root.event_generate("<F3>")
        until(lambda:app.phase=="live" and app.data.get("rpm")==0)
        assert app.session.snapshot()["scan"]["hint"]=="MT"
        panel=CanParameterWindow(app)
        root.update()
        assert panel.tree.get_children()==("rpm",)
        panel.gear.set("AT");panel.set_gear()
        assert "mismatch" in panel.scan_status.cget("text")
        panel.close()
        root.focus_force();root.update()
        root.event_generate("<r>")
        until(lambda:len(app.log)>2)
        root.event_generate("<F3>")
        until(lambda:app.phase=="idle")
        assert not app.recording and app.gear_override=="Auto"
        assert LogData.from_csv(app.last_saved_log).count==len(app.log)
        print("PASS F3 scan, zero RPM, CALID mismatch, R record, disconnect and local CSV")
    finally:
        app.session.disconnect()
        root.destroy()
