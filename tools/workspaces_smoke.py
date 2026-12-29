"""Native workspace switches and navigation, with isolated settings and no ECU."""
import os,sys,time,tempfile,tkinter as tk
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import appearance,workspace_layout as layout
from desktop import Desktop

temp=tempfile.TemporaryDirectory()
os.environ["LOCALAPPDATA"]=temp.name
appearance.program_directory=lambda:Path(temp.name)/"Installed"
root=tk.Tk()
root.tk.call("tk","scaling",96/72)
errors=[]
root.report_callback_exception=lambda *e:errors.append(str(e[1]))
app=Desktop(root,auto_updates=False)
root.geometry("1280x760+0+0")

def pump():
    until=time.monotonic()+.12
    while time.monotonic()<until:
        root.update()
        assert not errors,errors
        time.sleep(.004)

def dialog():
    win=app.open_workspace_visibility()
    pump()
    assert win.win.winfo_ismapped()
    return win

def press(key):
    app.canvas.focus_force()
    root.update()
    app.canvas.event_generate("<"+key+">")
    pump()

try:
    pump()
    assert "workspace_visibility" in app.menu_entries
    assert app.prefs["active_page"]=="Ignition"
    app.ws.select(2,2,3,4);app.draw_map()
    before=app.ws.sel
    d=dialog()
    d.switches["Datalog"].toggle()
    d.toolbar_switch.toggle()
    d.cancel();pump()
    assert not app.prefs["hidden_workspaces"] and app.workspace_button.winfo_ismapped()
    d=dialog()
    for name in ("Datalog","Fuel","Logging","Lambda"):d.switches[name].toggle()
    d.toolbar_switch.toggle()
    with patch("appearance.save",side_effect=OSError("Save failed")):
        d.save.invoke()
    assert d.win.winfo_exists() and not app.prefs["hidden_workspaces"]
    d.save.invoke();pump()
    assert app.ws.sel==before and not app.workspace_button.winfo_ismapped()
    assert appearance.load()["hidden_workspaces"]==["Datalog","Fuel","Lambda","Logging"]
    assert not appearance.load()["show_workspace_button"]
    app.refresh_layout_menu()
    menu=app.layout_menu
    names=[menu.entrycget(i,"label") for i in range(menu.index("end")+1) if menu.type(i)=="radiobutton"]
    assert names==["Tuning","Ignition","Fuel Log","Ignition Log","Dyno","Wide map","Full table"],names
    with patch.object(app,"_menu") as factory:
        app.workspace_dropdown()
        items=[item.kwargs["label"] for item in factory.return_value.add_command.call_args_list]
        assert set(items)==set(names)
    for name in ("Fuel Log","Ignition Log","Dyno"):
        press("bracketright");assert app.prefs["active_page"]==name
    for name in ("Ignition Log","Fuel Log","Ignition"):
        press("bracketleft");assert app.prefs["active_page"]==name
    app.open_log_viewer();pump()
    assert app.prefs["active_page"]=="Logging"
    app.back_to_tune();pump()
    assert app.prefs["active_page"]=="Ignition"
    d=dialog()
    d.all_btn.invoke();d.toolbar_switch.toggle()
    d.switches["Ignition"].toggle()
    d.save.invoke();pump()
    assert app.workspace_button.winfo_ismapped() and app.prefs["active_page"]=="Lambda"
    d=dialog()
    for name,v in d.shown.items():
        if v.get():d.switches[name].toggle()
    assert d.save.cget("state")=="disabled"
    d.switches["Logging"].toggle();d.save.invoke();pump()
    assert app.prefs["active_page"]=="Logging"
    app.cycle_workspace(1)
    assert app.prefs["active_page"]=="Logging"
    d=dialog();d.all_btn.invoke();d.save.invoke();pump()
    assert layout.page_names(appearance.load())==list(layout.PRESETS)
    app.back_to_tune()
    assert app.prefs["active_page"]=="Lambda"
    app.prefs["workspace_profiles"]={f"Track {i}":layout.PRESETS["Wide map"] for i in range(20)}
    d=dialog()
    d.win.geometry("550x410");pump()
    d.switches["Track 19"].focus_force();pump()
    assert d.listing.yview()[0]>0,d.listing.yview()
    d.switches["Track 19"].toggle();d.save.invoke();pump()
    loaded=appearance.load()
    assert "Track 19" not in layout.page_names(loaded) and "Track 19" in loaded["workspace_profiles"]
    print("PASS workspace menu, keyboard, toolbar, cancel, profiles, save, hidden log and one-page mode")
finally:
    root.destroy();temp.cleanup()
