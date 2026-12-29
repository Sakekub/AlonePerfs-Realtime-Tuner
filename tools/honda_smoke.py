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
    def select_ecm(self,key):
        from j2534 import TRANSPORTS
        self.t=TRANSPORTS[key]
    def read_pid(self,pid,length):
        if self.t.tx!=0x18DA11F1:return None
        if pid==12:return bytes(2)
        if pid==0:return (1<<(32-12)).to_bytes(4,"big")
    def read_calids(self,stop):return ("37805-RNA-Y330",)
    def close(self):pass

with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"LOCALAPPDATA":d}),patch("appearance.program_directory",return_value=Path(d)/"Installed"),patch("logger_session.J2534",Adapter),patch("desktop.messagebox.askyesno",side_effect=AssertionError("Unexpected confirmation")):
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
        def f3(w=root):
            w.event_generate("<KeyPress-F3>")
            w.event_generate("<KeyRelease-F3>")
        def check(label):
            assert app.ecu_notice.title.cget("text")==label and app.status.cget("text")==label
        with patch("logger_session.J2534",side_effect=OSError("Mock adapter unavailable")):
            f3()
            until(lambda:app.phase=="error")
            check("Error")
            assert "unavailable" in app.ecu_notice.detail.cget("text")
        root.event_generate("<KeyPress-F3>")
        root.event_generate("<KeyPress-F3>")
        root.event_generate("<KeyRelease-F3>")
        assert app.phase=="connecting"
        check("Connecting…")
        until(lambda:app.phase=="live" and app.data.get("rpm")==0)
        check("ECU Connect")
        assert app.session.snapshot()["scan"]["hint"]=="MT"
        panel=CanParameterWindow(app)
        root.update()
        assert panel.tree.get_children()==("rpm",)
        state=app.session.snapshot()
        assert state["scan"]["gear"]=="AT" and len(state["probes"])==3
        assert "2 / 2" in panel.probe_labels["can29_11"].cget("text")
        assert panel.picker.cget("state")=="disabled"
        with patch.object(app,"export_csv") as export:
            panel.export_scan()
            assert export.call_args.args[1][2][3:]==["18DAF111","AT","37805-RNA-Y330","MT",True,"","CALID",""]
        assert "mismatch" in panel.scan_status.cget("text")
        panel.close()
        root.focus_force();root.update()
        root.event_generate("<r>")
        until(lambda:len(app.log)>2)
        f3()
        until(lambda:app.phase=="idle")
        check("Disconnect")
        assert not app.recording
        assert LogData.from_csv(app.last_saved_log).count==len(app.log)
        panel=CanParameterWindow(app)
        panel.win.focus_force();root.update()
        f3(panel.win)
        until(lambda:app.phase=="live")
        panel.refresh()
        assert panel.scan_status.cget("text").startswith("ECU Connect")
        f3(panel.win)
        until(lambda:app.phase=="idle")
        panel.refresh()
        assert panel.scan_status.cget("text").startswith("Disconnect")
        panel.close()
        root.focus_force();root.update()
        f3();f3()
        until(lambda:app.phase=="idle")
        check("Disconnect")
        print("PASS F3 scan, zero RPM, CALID mismatch, R record, disconnect and local CSV")
    finally:
        app.session.disconnect()
        root.destroy()
