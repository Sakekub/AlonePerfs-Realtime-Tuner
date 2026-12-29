"""Exercise the modal and the draft/apply boundary on a real Tk display. No ECU."""
import json, os, sys, tempfile, traceback, tkinter as tk
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import appearance
from axis_ui import open_axes, AxisWindow
from desktop import Desktop
from test_axis_binding import AxisTests


def test_editor(root, tmp):
    errors=[]
    root.report_callback_exception=lambda *args:errors.append("".join(traceback.format_exception(*args)))
    def pump():
        root.update()
        assert not errors,errors
    def clipboard(text):
        root.clipboard_clear()
        root.clipboard_append(text)
        pump()

    app=Desktop(root,preferences=appearance.track_studio(),auto_updates=False)
    root.geometry("1440x900+0+0")
    pump()
    app.reset_demo("RNA-Y330 SD PW")
    app.switch_workspace("Fuel")
    app.set_view("Stack")
    pump()
    m=app.ws.active
    x,y,cells=m.x[:],m.y[:],m.cells[:]
    win=open_axes(app)
    pump()
    rpm,mp=win.sections["rpm"],win.sections["map"]
    assert len(rpm.cells)==len(mp.cells)==len(rpm.points)==20
    assert win.winfo_width()<=root.winfo_screenwidth() and win.winfo_height()<=root.winfo_screenheight()
    for panel,i in [(rpm,0),(rpm,11),(mp,19),(mp,1)]:
        gx,gy=panel.points[i]
        panel.graph.event_generate("<ButtonPress-1>",x=round(gx),y=round(gy))
        panel.graph.event_generate("<ButtonRelease-1>",x=round(gx),y=round(gy))
        pump()
        assert win.active==(panel,i) and root.focus_get()==panel.cells[i][2]
        assert panel.cells[i][2].selection_present()
    rpm.copy()
    assert list(map(float,root.clipboard_get().split("\t")))==x
    clipboard("675\t790")
    rpm.select(1)
    pump()
    rpm.cells[1][2].event_generate("<<Paste>>")
    pump()
    assert rpm.data.checked()[1:3]==[675,790]
    clipboard("\r\n".join(map(str,[y[0],19.5,*y[2:]])))
    mp.paste()
    assert mp.data.changed=={1}
    rpm.reset()
    assert rpm.data.checked()==x and mp.data.changed=={1}
    for invalid in ("","NaN","-1",str(x[2])):
        rpm.cells[1][3].set(invalid)
        pump()
        assert set(rpm.data.errors)=={1}
        assert win.apply_button.cget("state")=="disabled"
        win.apply()
        assert win.winfo_exists() and m.x==x and m.y==y and m.cells==cells
    rpm.cells[1][3].set("675")
    assert win.apply_button.cget("state")=="normal"
    win.close()
    pump()
    assert m.x==x and m.y==y and not app.ws.changes()
    win=open_axes(app)
    pump()
    win.sections["rpm"].cells[1][3].set("675")
    win.sections["map"].cells[1][3].set("19.5")
    win.sections["map"].select(1)
    pump()
    win.sections["map"].cells[1][2].event_generate("<Control-Return>")
    pump()
    assert not win.winfo_exists() and m.x[1]==675 and m.y[1]==19.5
    assert m.cells==cells and len(app.ws.changes())==2
    app.keyboard_undo()
    pump()
    assert m.x==x and m.y==y and m.cells==cells and not app.ws.changes()
    print("Graph selection, clipboard, validation, cancel, apply and undo OK")

    app.reset_demo("Stock Honda")
    app.switch_workspace("Fuel")
    pump()
    old=app.prefs["theme"]
    app.prefs["theme"]="Light"
    root.tk.call("tk","scaling",120/72)
    win=open_axes(app)
    pump()
    assert len(win.sections["map"].cells)==10
    win.sections["map"].select(9)
    pump()
    win.sections["map"].cells[-1][2].event_generate("<Return>")
    pump()
    assert win.active==(win.sections["rpm"],0)
    win.event_generate("<Escape>")
    pump()
    assert not win.winfo_exists()
    app.prefs["theme"]=old
    app.programming=True
    assert open_axes(app) is None
    app.programming=False
    print("Light theme, high DPI, 10 points, keyboard and modal guards OK")

    raw,definition=AxisTests().fixture()
    src=tmp/"synthetic.bin"
    src.write_bytes(raw)
    defs=tmp/"synthetic.json"
    defs.write_text(json.dumps(definition),encoding="utf-8")
    dest=tmp/"example_AXIS_UNVERIFIED_FLASH.bin"
    with patch("axis_ui.filedialog.askopenfilename",side_effect=[str(src),str(defs)]):
        win=open_axes(app,True)
        pump()
    assert win.apply_button.cget("state")=="disabled"
    win.sections["map"].cells[1][3].set("42.05")
    win.apply()
    assert "representable" in win.status.cget("text")
    win.sections["map"].cells[1][3].set("42")
    with patch("axis_ui.messagebox.askyesno",side_effect=[False,True]), \
         patch("axis_ui.filedialog.asksaveasfilename",return_value=str(dest)):
        win.apply()
        assert not dest.exists()
        win.apply()
        assert dest.exists() and src.read_bytes()==raw
    report=json.loads(dest.with_suffix(".json").read_text())
    assert not report["checksum_corrected"] and not report["flash_authorized"]
    win.close()
    pump()
    print("Synthetic offline BIN guard, confirmation, separate export and audit OK")

    class LongAxis:
        profile="Synthetic"
        sha="0123456789ab"
        def current(self):
            return {"rpm":list(range(128)),"map":list(range(21))}
    win=AxisWindow(app,LongAxis())
    pump()
    rpm,mp=win.sections["rpm"],win.sections["map"]
    rpm.cells[2][3].set("2.5")
    rpm.select(127)
    pump()
    assert len(rpm.cells)==8 and rpm.offset==120
    rpm.select(2)
    pump()
    assert rpm.cells[2][3].get()=="2.5"
    mp.page(1)
    pump()
    assert mp.offset==20 and len(mp.cells)==1
    win.close()
    pump()
    print("Paging and draft preservation through point 128 OK")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as directory:
        os.environ["LOCALAPPDATA"]=directory
        root=tk.Tk()
        try:test_editor(root,Path(directory))
        finally:root.destroy()
