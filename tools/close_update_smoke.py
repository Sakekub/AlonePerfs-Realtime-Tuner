"""Exercise blank workspace, offline backups and update handoff without hardware."""
import os,sys,tempfile,time,traceback,tkinter as tk
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import appearance,desktop,recovery,updater
from desktop_model import Workspace,DEFS,PROFILE_HASHES

def pump(delay=.12):
    end=time.monotonic()+delay
    while time.monotonic()<end:
        root.update()
        assert not errors,errors
        time.sleep(.006)

def blank():
    pump()
    assert app.ws.empty and app.ws.active is None and app.ws.sha is None
    assert app.bin_path is None and app.tune_review is None and not app.ws.undo
    assert not app.map_geom and not app.grid_items and not app.trace_cells
    assert not app.canvas.find_all() and not app.preview.find_all()
    assert not any(p.winfo_ismapped() for p in app.workspace_widgets.values())
    assert not app.divider.winfo_ismapped()
    assert app.empty_workspace.winfo_ismapped()
    assert app.empty_workspace.prompt.cget("text")=="Connect ECU to start"
    app.refresh_menu_states()
    for key in ("close_bin","save_btn","save_as_btn","edit_set","edit_undo","edit_copy","edit_paste"):
        m,i=app.menu_entries[key]
        assert str(m.entrycget(i,"state"))=="disabled",key
    assert not app.can_edit() and not app.ws.selected()
    assert not errors,errors

with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{"LOCALAPPDATA":directory}):
    errors=[]
    root=tk.Tk()
    root.report_callback_exception=lambda *e:errors.append("".join(traceback.format_exception(*e)))
    try:
        app=desktop.Desktop(root,preferences=appearance.track_studio(),auto_updates=False)
        pump()
        app.reset_demo("RNA-Y330 SD PW")
        app.set_view("Split")
        pump()
        app.ws.edit("plus",.1)
        m=app.ws.active
        app.ws.edit_axes([m.x[0]-5,*m.x[1:]],m.y)
        expected=app.ws.changes()
        assert len(expected)==2
        app.canvas.focus_force();pump()
        app.canvas.event_generate("<Control-w>")
        blank()
        app.switch_workspace("Ignition");blank()
        app.switch_workspace("Logging");pump()
        assert app.log_viewer.visible
        assert not app.empty_workspace.winfo_ismapped()
        app.back_to_tune();blank()
        backup=next(recovery.folder().glob("*.demo.json"))
        with patch("desktop.filedialog.askopenfilename",return_value=str(backup)):
            app.open_demo_backup()
        pump()
        assert app.ws.changes()==expected and app.canvas.winfo_ismapped()
        assert not app.empty_workspace.winfo_ismapped()
        app.record();pump()
        assert app.recording and app.log
        link=app.session
        file_menu,i=app.menu_entries["close_bin"]
        app.refresh_menu_states()
        file_menu.invoke(i)
        blank()
        assert app.session is link and app.recording and app.log
        app.stop_record()
        print("PASS Close BIN, Ctrl+W, blank table and 3D, recovery of demo axes and values, retained log")
        # Synthetic source for offline editing only.
        ws=Workspace()
        ws._load_tables(bytes(1048576),"mock-source",PROFILE_HASHES["RNA-Y330"],"Fresh ORI")
        app.enter_tuning(ws)
        pump()
        ws.edit("set",12,app.mode,app.phase)
        assert ws.unsaved()
        with patch("recovery.backup",side_effect=OSError("disk full")),patch("desktop.messagebox.showerror") as error:
            app.close_bin()
            assert error.called and app.ws.active and app.ws.unsaved()
        app.close_bin()
        blank()
        draft=next(recovery.folder().glob("*.dts.json"))
        ws=Workspace()
        ws._load_tables(bytes(1048576),"mock-source",PROFILE_HASHES["RNA-Y330"],"Fresh ORI")
        app.enter_tuning(ws)
        with patch("desktop.filedialog.askopenfilename",return_value=str(draft)):
            app.tuning_draft(True)
        assert ws.active.cells[0]==12
        ws.edit("set",13,app.mode,app.phase)
        pump()
        print("PASS draft recovery, disk failure preserves active source")
        with patch.object(updater,"launch_install") as launch,patch.object(updater,"exit_for_update") as force,patch("desktop.messagebox.showerror") as err:
            app.pending_update=Path(directory)/"installer.exe"
            assert app.update_safe_restart()
            for field,value in (("recording",True),("phase","live"),("programming",True),("bench",True),("inline",True)):
                with patch.object(app,field,value):
                    app.install_update(False)
                    assert not launch.called and not force.called
            with patch("recovery.backup",side_effect=OSError("disk full")):
                app.install_update(False)
                assert err.called and not force.called and not launch.called and not app.closing
            launch.side_effect=RuntimeError("Bad manifest")
            app.install_update(False)
            assert launch.called and not force.called and not app.closing
            launch.reset_mock();launch.side_effect=None
            if desktop.DRAFT:
                with patch.object(app,"open_update_settings") as notice:
                    app.check_updates(True)
                    assert notice.called and not launch.called and not force.called
            # Simulate a release locally with the installer and termination mocked.
            with patch.object(desktop,"DRAFT",False):
                app.check_updates(True)
            assert launch.call_count==1 and force.called and app.closing
            assert app.last_saved_log.is_file()
            assert any('"value": 13' in p.read_text() for p in recovery.folder().glob("*.dts.json"))
            print("PASS backup before forced exit, active I/O guards and installer failure")
    finally:root.destroy()
