"""Exercise Runtime controls with real Tk events and synthetic signals only."""
from pathlib import Path
import sys, time, tkinter as tk
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
import appearance

root=tk.Tk()
root.tk.call("tk","scaling",96/72)
errors=[]
root.report_callback_exception=lambda *exc:errors.append(str(exc[1]))
app=Desktop(root,preferences=appearance.track_studio(),auto_updates=False)
root.geometry("1366x768+0+0")

def pump():
    until=time.monotonic()+.07
    while time.monotonic()<until:
        root.update()
        assert not errors,errors
        time.sleep(.004)

def menu():
    pump()
    pop=app.runtime_popup
    assert pop and pop.panel==root.grab_current() and app.runtime_options.posted
    x,y=pop.panel.winfo_rootx(),pop.panel.winfo_rooty()
    assert 0<=x<=root.winfo_screenwidth()-pop.panel.winfo_width()
    assert 0<=y<=root.winfo_screenheight()-pop.panel.winfo_height()
    return pop

def click(pop,idx):
    x,y,r,b=pop.targets[idx]
    pop.canvas.event_generate("<ButtonPress-1>",x=round(pop.s*(x+r)/2),y=round(pop.s*(y+b)/2))
    pump()
    assert app.runtime_popup is None and not app.runtime_options.posted

try:
    pump()
    channels=app.prefs["telemetry_signals"][:]
    opt=app.runtime_options
    opt.focus_force()
    pump()
    opt.event_generate("<Down>")
    p=menu()
    assert p.current==1
    p.panel.event_generate("<Left>")
    p.panel.event_generate("<Return>")
    pump()
    assert app.prefs["runtime_style"]=="Parameter List"
    opt.invoke()
    click(menu(),2)
    assert app.prefs["runtime_style"]=="Custom"
    c=app.runtime_board.canvas
    x,y,w,h=next(iter(app.runtime_board.rects.values()))
    c.event_generate("<Button-3>",x=x+5,y=y+5)
    p=menu()
    assert p.actions[0][1]=="Customize this widget"
    click(p,3)
    d=root.grab_current()
    assert d.title()=="Runtime · Widget designer"
    d.destroy()
    opt.invoke()
    click(menu(),1)
    assert app.prefs["runtime_style"]=="Hybrid" and app.prefs["telemetry_signals"]==channels
    opt.invoke()
    click(menu(),3)
    d=root.grab_current()
    assert d.title()=="Runtime · Channels" and d.winfo_width()<=782
    d.event_generate("<Escape>")
    pump()
    opt.invoke()
    p=menu()
    p.panel.event_generate("<Escape>")
    pump()
    assert not root.grab_current() and not app.runtime_popup
    opt.invoke()
    p=menu()
    p.canvas.event_generate("<ButtonPress-1>",x=-25,y=12)
    pump()
    assert not root.grab_current() and not app.runtime_popup
    opt.invoke()
    click(menu(),6)
    assert app.prefs["runtime_collapsed"]
    app.toggle_panel("telemetry")
    pump()
    assert not app.prefs["runtime_collapsed"]
    print("PASS: options, 3 layouts, keyboard, custom right-click, picker, Escape, outside click and collapse")
    root.tk.call("tk","scaling",144/72)
    app.apply_preferences({**app.prefs,"theme":"Light"})
    app.switch_workspace("Tuning")
    pump()
    assert app.runtime_options.winfo_ismapped()
    assert app.runtime_options.icon_only
    app.runtime_options.invoke()
    p=menu()
    assert p.button.gold=="#855919"
    click(p,4)
    assert root.grab_current().title()=="Runtime · Widget designer"
    print("PASS: narrow panel, 150% DPI, light theme and designer")
finally:
    root.destroy()
