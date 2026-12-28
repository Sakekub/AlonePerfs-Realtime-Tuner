"""Capture an actual non-modal log viewer using recorded simulation only."""
import sys,time
from pathlib import Path
from studio_preview import capture
import tkinter as tk
import appearance
from desktop import Desktop

if __name__=="__main__":
    root=tk.Tk()
    app=Desktop(root,preferences=appearance.DEFAULT,auto_updates=False)
    try:
        app.record()
        end=time.monotonic()+6
        while time.monotonic()<end:root.update();time.sleep(.008)
        app.record()
        app.open_log_viewer();viewer=app.log_viewer
        viewer.win.geometry("1540x900+0+0")
        viewer.fit();viewer.seek(viewer.data.duration*.62)
        root.update_idletasks();root.update()
        app.closing=True
        capture(viewer.win,Path(sys.argv[1]))
    finally:
        if app.log_viewer:app.log_viewer.close()
        root.destroy()
