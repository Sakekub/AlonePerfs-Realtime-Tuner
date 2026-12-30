"""Native keyboard, command, sizing and branding checks without external hardware."""
import os,sys,tempfile,time,traceback,tkinter as tk
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from startup import Splash
from desktop import Desktop
from app_brand import BRANDING
import appearance

def pump(seconds=.06):
    end=time.monotonic()+seconds
    while True:
        root.update()
        assert not errors,errors
        if time.monotonic()>end:break
        time.sleep(.005)

def snap(widget,name,size=None):
    if not os.environ.get("MENU_PREVIEW"):return
    from PIL import ImageGrab
    x,y=widget.winfo_rootx(),widget.winfo_rooty()
    w,h=size or (widget.winfo_width(),widget.winfo_height())
    ImageGrab.grab(bbox=(x,y,x+w,y+h),xdisplay=os.environ["DISPLAY"]).save(Path(os.environ["MENU_PREVIEW"])/(name+".png"))

def fail(t,v,tb):
    errors.append(v)
    traceback.print_exception(t,v,tb)

def press(key):
    panel.window.focus_force()
    pump()
    panel.window.event_generate("<KeyPress-"+key+">")
    pump()

def open_tab(tab):
    button=app.tabs[tab]
    button.event_generate("<ButtonPress-1>",x=6,y=6)
    button.event_generate("<ButtonRelease-1>",x=6,y=6)
    pump()
    assert panel.name==tab and panel.window.winfo_viewable()
    assert panel.w>=244 and min(r[2] for r in panel.rows)>=36
    assert all(not m.winfo_ismapped() for m in app.menus.values())

def click_row(label):
    row=next(r for r in panel.rows if r[3]==label)
    x,y=40,int(row[1]+row[2]/2)
    print("Click",panel.name,label,x,y,"enabled",row[7],panel.canvas.winfo_geometry())
    for seq in ("<Motion>","<ButtonPress-1>","<ButtonRelease-1>"):
        panel.canvas.event_generate(seq,x=x,y=y,rootx=panel.canvas.winfo_rootx()+x,rooty=panel.canvas.winfo_rooty()+y)
        if seq=="<ButtonPress-1>":
            assert panel.window and panel.active==(panel.rows.index(row) if row[7] else None),(label,panel.name,panel.active)
    pump()

with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"LOCALAPPDATA":d}),patch.object(appearance,"program_directory",return_value=Path(d)):
    errors=[]
    root=tk.Tk()
    root.tk.call("tk","scaling",96/72)
    root.report_callback_exception=fail
    splash=Splash(root)
    splash.stage(20,"Loading desktop tools")
    pump()
    snap(splash.window,"DidisStartup")
    app=Desktop(root,preferences=appearance.track_studio(),auto_updates=False,boot=splash)
    splash.skip();splash.finish(app)
    root.geometry("1300x800+10+15")
    pump(.3)
    panel=app.menu_panel
    try:
        assert root._didis_icon and (BRANDING/"DidisTuningSuite.ico").exists()
        app.canvas.focus_force()
        pump()
        open_tab('ECU')
        panel.highlight(0)
        pump()
        snap(root,"DidisECU",(818,304))
        snap(root,"DidisStudio",(1300,799))
        press("Escape")
        assert panel.window is None and root.grab_current() is None
        # Select an adapter without loading the vendor library or probing hardware.
        import passthru
        with patch.object(passthru,"_choice",None),patch.object(passthru,"load_library") as dll:
            open_tab("ECU")
            click_row("J2534 adapter…")
            selector=app.programming
            assert selector.win.winfo_viewable()
            assert selector.buttons["sm2"].winfo_ismapped()
            selector.buttons["sm2"].invoke()
            selector.save_btn.invoke()
            pump()
            passthru._choice=None
            assert passthru.selection()=="sm2"
            app.open_adapter()
            pump()
            assert app.programming.choice=="sm2"
            app.programming.buttons["auto"].invoke()
            app.programming.save_btn.invoke()
            pump()
            assert passthru.selection()=="auto" and not app.programming
            dll.assert_not_called()
        print("PASS J2534 USB selection and preferences")
        # No installed profile or demo draft is touched by these actions.
        assert app.tips_btn.winfo_viewable() and root.bind("<F1>")
        app.tips_btn.invoke()
        pump()
        guide=app.programming
        assert guide.win.winfo_viewable()
        for index in range(6):
            guide.go(index)
            pump()
        guide.close()
        pump()
        app.open_file_profiles()
        pump()
        assert app.file_profiles.root.winfo_viewable()
        app.file_profiles.root.destroy()
        pump()
        app.open_dtc()
        pump()
        page=app.programming
        from rna_main import GROUPS, IMMO
        assert page.base is None and page.other is None
        assert page.export.cget("state")=="disabled"
        assert tuple(page.buttons)==GROUPS
        for group in GROUPS:
            page.buttons[group].invoke()
            pump()
            assert page.group==group
        assert page.group==IMMO and page.table.find_all()
        initial=(page.group,page.base,page.other)
        page.tips_btn.invoke()
        pump()
        assert page.tips.tip.key=="dtc"
        page.tips.toggle(1)
        assert (page.group,page.base,page.other)==initial
        page.tips.close()
        page.close()
        pump()
        assert not app.programming and not root.grab_current()
        # Exercise the previous, separate sample editor as well.
        from dtc_ui import DtcPage
        from dtc_preview import for_workspace
        page=DtcPage(root,for_workspace(app.ws,None))
        pump()
        initial=page.model.snapshot()
        page.tips_btn.invoke()
        pump()
        assert page.tips.tip.key=="dtc"
        page.tips.toggle(1)
        assert page.model.snapshot()==initial and not page.model.dirty
        page.tips.close()
        page.close()
        pump()
        assert not root.grab_current()
        print("PASS four RNA groups, public Tips, profiles, isolated DTC preview and focus restoration")
        open_tab("Settings")
        click_row("Layout")
        assert panel.layout
        press("Left")
        assert not panel.layout
        press("Left")
        assert panel.name=="Datalog"
        press("Escape")
        open_tab("Edit")
        click_row("Map tools")
        assert panel.window is None and app.map_tools_visible,(panel.name,app.map_tools_visible)
        assert app.editbar.winfo_ismapped(),(app.editbar.winfo_geometry(),app.canvasbox.winfo_geometry())
        app.toggle_map_tools()
        open_tab("File")
        click_row("Save BIN copy…")
        assert panel.name=="File"
        panel.canvas.event_generate("<ButtonPress-1>",x=-20,y=20)
        pump()
        assert panel.window is None
        root.geometry("1150x690+15+30")
        pump(.15)
        for name,b in app.tabs.items():
            assert b.winfo_viewable() and b.winfo_width()==b.winfo_reqwidth(),(name,b.winfo_width(),b.winfo_reqwidth())
            open_tab(name)
            panel.close()
            pump()
        snap(root,"DidisSmall",(1150,106))
        print("PASS masthead, desktop icon, splash, large drop-downs, arrows, Escape, disabled rows, Layout, Map tools and outside click")
    finally:root.destroy()
