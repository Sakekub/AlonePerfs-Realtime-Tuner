"""Exercise the real Windows views with a synthetic J2534 port only."""
from pathlib import Path
import os,sys,tempfile,time,tkinter as tk,traceback
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import appearance
from desktop import Desktop

class Fake:
    path="synthetic"
    rpm=1000
    pressure=40
    def __init__(self,t):pass
    def read_calids(self,stop):return ()
    def read_software_id(self,stop):return "37805-RNA-J040",""
    def read_pid(self,p,n):
        if p in (0,32):
            return sum(1<<(32-i+p) for i in (11,12,14,32,52) if p<i<=p+32).to_bytes(4,"big")
        if p==12:return (self.rpm*4).to_bytes(2,"big")
        if p==11:return bytes([self.pressure])
        if p==14:return bytes([148])
        if p==52:return bytes.fromhex("80008000")
    def configure_honda(self,profiles):pass
    def read_honda(self,module,did):
        b=bytearray(54)
        if did==0x2610:
            b[6:8]=(self.rpm*4).to_bytes(2,"big")
            b[15]=self.pressure
            b[24:26]=(750).to_bytes(2,"big")
        return bytes(b)
    def close(self):pass

def wait_for(check):
    end=time.monotonic()+8
    while time.monotonic()<end:
        root.update()
        assert not errors,errors
        if check():return
        time.sleep(.01)
    raise AssertionError((app.phase,app.session.snapshot()["message"],app.ws.name,app.prefs["active_page"],app.last_cursor,app.map_sub.cget("text")))

with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"LOCALAPPDATA":d}),patch.object(appearance,"program_directory",return_value=Path(d)),patch("logger_session.J2534",Fake):
    errors=[]
    root=tk.Tk()
    root.report_callback_exception=lambda *args:errors.append("".join(traceback.format_exception(*args)))
    app=Desktop(root,preferences=appearance.normalize({"trace_enabled":True,"family_view":"2D"}),auto_updates=False)
    try:
        root.update()
        app.transport.set("can29")
        app.toggle_connection()
        wait_for(lambda:app.phase=="live" and app.last_cursor==(3,3) and all(m.cells[63] is not None for m in app.ws.maps))
        for page,signal in (("Fuel","injector_pw"),("Ignition","ign"),("Lambda","lambda")):
            app.switch_workspace(page,persist=False)
            app.set_view("2D")
            wait_for(lambda:app.last_cursor==(3,3) and app.canvas.find_withtag("trace_fill"))
            assert app.ws.active.observed==signal
            Fake.rpm,Fake.pressure=3000,80
            wait_for(lambda:app.last_cursor==(6,11) and app.canvas.find_withtag("trace_fill"))
            app.set_view("3D")
            wait_for(lambda:app.canvas.itemcget(app.canvas.log_marker,"state")=="normal")
            Fake.rpm,Fake.pressure=1000,40
            wait_for(lambda:app.last_cursor==(3,3))
            app.set_view("Split")
            wait_for(lambda:app.last_cursor==(3,3) and app.canvas.find_withtag("trace_fill"))
            print("J040 live trace PASS",page)
        app.toggle_trace()
        wait_for(lambda:app.last_cursor is None and not app.canvas.find_withtag("trace_fill"))
        app.toggle_trace()
        wait_for(lambda:app.last_cursor==(3,3))
        app.toggle_connection()
        wait_for(lambda:app.phase=="idle" and app.last_cursor is None)
        assert not app.ws.unsaved()
    finally:
        app.session.disconnect()
        if app.session.worker:app.session.worker.join(2)
        root.destroy()
