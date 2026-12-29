"""Desktop identity shared by the splash, toolbar and Windows taskbar."""
from pathlib import Path
import os
import tkinter as tk

BRANDING=Path(__file__).resolve().parent/"assets"/"branding"

def mark(widget,side):
    return tk.PhotoImage(master=widget,file=str(BRANDING/f"mark-{side}.png"))

def set_icon(root):
    if getattr(root,"_didis_icon",None):return
    if os.name=="nt":
        icon=str(BRANDING/"DidisTuningSuite.ico")
        try:
            root.iconbitmap(default=icon)
            root.iconbitmap(icon)
            root._didis_icon=icon
            return
        except tk.TclError:pass
    images=(mark(root,96),mark(root,32))
    root.iconphoto(True,*images)
    root._didis_icon=images
