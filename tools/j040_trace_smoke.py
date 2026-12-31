"""Exercise the real Windows views with a synthetic J2534 port only."""
from pathlib import Path
import os,sys,tempfile,time,tkinter as tk,traceback
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import appearance
import j040_trace as j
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
        assert app.message.cget("text")=="37805-RNA-J040"
        assert "18DA10F1" in app.session.snapshot()["message"]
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
        app.switch_workspace("Ignition",persist=False)
        app.set_view("Split")
        live=j.maps()
        tables=[live[0],j.ignition(0,list(range(100,300)),0),j.ignition(1,list(range(200,400)),400),*live[1:]]
        with patch.object(j,"maps",return_value=tables):
            app.attach_j040_original(b"fixture")
        wait_for(lambda:app.last_cursor==(3,3) and app.can_edit())
        assert app.ws.active.name=="Ignition Low" and float(app.step.get())==.1
        for i in (1,2):
            app.choose_map_index(i)
            wait_for(lambda:app.last_cursor==(3,3))
            app.selection_changed((3,3,3,3))
            before=app.ws.active.cells[63]
            app.page_key("plus")
            wait_for(lambda:app.ws.active.cells[63]==round(before+.1,1) and app.value_job is None)
            Fake.rpm,Fake.pressure=3000,80
            wait_for(lambda:app.last_cursor==(6,11))
            Fake.rpm,Fake.pressure=1000,40
            wait_for(lambda:app.last_cursor==(3,3))
            assert app.ws.active.cells[63]==round(before+.1,1) and "RAM OFF" in app.map_sub.cget("text")
            app.page_key("minus")
            wait_for(lambda:app.ws.active.cells[63]==before and app.value_job is None)
            print("J040 ignition draft PASS",app.ws.active.name)
        app.toggle_connection()
        wait_for(lambda:app.phase=="idle" and app.last_cursor is None)
        assert not app.ws.unsaved()
        import j040_sim as sim
        wait_for(lambda:app.adapter_idle() and not app.ori_queue)
        raw=b"".join(sim.encode(m.original) for m in app.ws.maps if getattr(m,"file_ignition",False))
        app.choose_map_index(1)
        app.set_view("2D")
        app.refresh_controls()
        assert app.sim_button.winfo_manager()
        with patch.object(sim.IgnitionSim,"from_workspace",return_value=sim.IgnitionSim(raw)),patch("desktop.messagebox.showerror",side_effect=AssertionError):
            app.sim_action("start")
            assert app.ws.ram_sim and app.mode=="offline"
            trace=Path(d)/"fixture.csv"
            trace.write_text("time,rpm,map\n0,1000,40\n30,3000,80\n")
            with patch("desktop.filedialog.askopenfilename",return_value=str(trace)):
                app.sim_action("load")
            wait_for(lambda:app.last_cursor==(3,3))
            app.sim_action("pause")
            for i,counts in [(1,(1,0)),(2,(1,1))]:
                app.choose_map_index(i)
                wait_for(lambda:app.can_edit() and app.last_cursor==(3,3))
                app.selection_changed((3,3,3,3))
                app.page_key("plus")
                wait_for(lambda:app.ws.ram_sim.edited==counts and app.value_job is None)
            with patch("desktop.messagebox.showinfo") as notice,patch.object(app.session,"start") as blocked:
                app.toggle_connection()
                blocked.assert_not_called()
                app.sim_action("verify")
                assert notice.call_count==2
            with patch("desktop.ask_dark",return_value=True):app.sim_action("reset")
            assert app.ws.ram_sim.edited==(0,0)
            app.keyboard_undo()
            assert app.ws.ram_sim.edited==(1,1)
            app.sim_action("stop")
            assert not app.ws.ram_sim and len(app.ws.changes())==2
            wait_for(lambda:app.last_cursor is None)
        print("J040 offline RAM, CSV replay and SW header PASS")
        from desktop_model import Workspace,DEFS,PROFILE_HASHES,Y730_HASH
        import struct
        for profile in (PROFILE_HASHES["RNA-Y330"],Y730_HASH):
            raw=bytearray(1048576)
            for offset,word in zip(DEFS[profile][1],(290,370)):
                struct.pack_into(">H",raw,offset,word)
            ws=Workspace()
            ws._load_tables(bytes(raw),profile,profile,"Fresh ORI")
            app.enter_tuning(ws)
            app.set_view("2D")
            for i,first in enumerate((29.0,37.0)):
                app.choose_map_index(i)
                wait_for(lambda:app.can_edit() and app.canvas.itemcget("cell_0","text")==f"{first:.1f}")
                assert not app.sim_button.winfo_manager()
                assert float(app.step.get())==.1
                app.page_key("plus")
                wait_for(lambda:app.canvas.itemcget("cell_0","text")==f"{first+.1:.1f}")
                app.keyboard_undo()
                wait_for(lambda:app.canvas.itemcget("cell_0","text")==f"{first:.1f}")
            print("Indexed ignition 0.1 degree PASS",ws.name)
        from test_ascii_sw import example
        for cal in ("Y330","Y730"):
            candidate=Path(d)/"unrelated.bin"
            candidate.write_bytes(example(cal))
            with patch("desktop.filedialog.askopenfilename",return_value=str(candidate)),patch("desktop.messagebox.showerror",side_effect=AssertionError):
                app.open_bin()
            app.set_view("2D")
            wait_for(lambda:app.can_edit() and app.canvas.itemcget("cell_0","text")=="29.3")
            assert app.ws.name=="37805-RNA-"+cal and app.ws.indexed_sw
            wait_for(lambda:app.features.itemcget("bin_badge","text")=="MOD BIN")
            assert app.features.itemcget("bin_sw","text")==app.ws.name
            assert app.ori.reference is None and app.features.features.source=="SW MATCH"
            assert not app.sim_button.winfo_manager()
            app.page_key("plus")
            wait_for(lambda:app.canvas.itemcget("cell_0","text")=="29.4")
            app.keyboard_undo()
            wait_for(lambda:not app.ws.unsaved() and app.canvas.itemcget("cell_0","text")=="29.3")
            print("ASCII SW Ctrl+O PASS",cal)
        from test_rna_axes import fixture
        for cal in ("Y330","Y730"):
            candidate.write_bytes(fixture(cal))
            with patch("desktop.filedialog.askopenfilename",return_value=str(candidate)),patch("desktop.messagebox.showerror",side_effect=AssertionError):
                app.open_bin()
            app.set_view("2D")
            for idx,first in enumerate((500,550,550,500,550,500,500,550)):
                app.choose_map_index(idx)
                wait_for(lambda:app.canvas.itemcget("axis_corner","text")=="kPa / rpm")
                horizontal=[app.canvas.itemcget(k,"text") for k in app.canvas.find_withtag("axis_rpm")]
                vertical=[app.canvas.itemcget(k,"text") for k in app.canvas.find_withtag("axis_load")]
                assert len(horizontal)==20 and horizontal[0]==str(first)
                assert len(vertical)==10 and vertical[-1]=="133"
            print("RNA RPM and MAP headers PASS",cal)
        # Switch identity without changing the filename, table count or window size.
        import ori_library as lib
        sw="37805-RNA-Y330"
        stock=bytes(example("Y330"))
        digest=lib.f.sha(stock)
        layout=lib.DEFS[lib.CATALOG[sw]]
        changed=stock[:-1]+b"x"
        unknown=bytearray(stock)
        unknown[0x1ca74:0x1ca82]=b"37805-RNA-Z999"
        with patch.dict(lib.DEFS,{digest:layout}),patch.dict(lib.CATALOG,{sw:digest}):
            candidate.write_bytes(stock)
            lib.import_originals(app.ori_root,candidate)
            for data,badge in ((stock,"ORI BIN"),(changed,"MOD BIN"),(unknown,"NO ORI"),(stock,"ORI BIN")):
                candidate.write_bytes(data)
                with patch("desktop.filedialog.askopenfilename",return_value=str(candidate)),patch("desktop.messagebox.showerror",side_effect=AssertionError):
                    app.open_bin()
                wait_for(lambda:app.features.itemcget("bin_badge","text")==badge)
                assert app.features.itemcget("bin_sw","text")==app.ws.name
                assert app.ws.raw==data
                if badge=="MOD BIN":assert app.ori.report["changed_bytes"]==1
                if badge=="NO ORI":assert not app.ws.maps
                print("Windows BIN badge PASS",badge,app.ws.name)
    finally:
        app.session.disconnect()
        if app.session.worker:app.session.worker.join(2)
        root.destroy()
