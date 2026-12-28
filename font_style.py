"""Unified motorsport typography. Bundled Barlow Condensed, SIL OFL.
On Windows register only for this process; never install systemwide fonts.
"""
from pathlib import Path
import os
SPORT = "Barlow Condensed"
FACES = (SPORT,)
STYLE = "bold italic"
FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
_registered = False

def register_private_fonts():
    global _registered
    if _registered or os.name != "nt":
        return
    _registered = True
    try:
        import ctypes as C
        from ctypes import wintypes as W
        load = C.WinDLL("gdi32").AddFontResourceExW
        load.argtypes = [W.LPCWSTR, W.DWORD, W.LPVOID]
        load.restype = C.c_int
        for path in sorted(FONT_DIR.glob("*.ttf")):
            load(str(path), 0x10, None)  # FR_PRIVATE
    except (OSError, AttributeError):
        pass  # Tk provides a system font fallback when the family is absent.

def font_spec(size):
    """Bold italic UI headings and controls; all text uses one family."""
    return (SPORT, size, STYLE)

def table_spec(size):
    return (SPORT, size, "italic")

def new_table_font(size, root=None):
    from tkinter import font as tkfont
    return tkfont.Font(root=root, family=SPORT, size=size, weight="normal", slant="italic")

def heading(face, size):
    return font_spec(size)

def slant(face, bold):
    return "italic"

def new_font(size, root=None):
    from tkinter import font as tkfont
    return tkfont.Font(root=root, family=SPORT, size=size, weight="bold", slant="italic")

def configure_ui_fonts(root, size=9):
    """Cover built-in Tk widgets, menus, canvas defaults and ttk controls."""
    from tkinter import font as tkfont, ttk
    for name in tkfont.names(root):
        ft=tkfont.nametofont(name, root=root)
        ft.configure(family=SPORT, weight="bold", slant="italic")
    for name in ("TkDefaultFont", "TkTextFont", "TkFixedFont", "TkMenuFont", "TkCaptionFont"):
        if name in tkfont.names(root):
            tkfont.nametofont(name, root=root).configure(size=size)
    spec=font_spec(size)
    root.option_add("*Font", spec, 80)
    root.option_add("*TCombobox*Listbox.font", spec, 80)
    style=ttk.Style(root)
    style.configure(".", font=spec)
    for name in ("TLabel", "TButton", "TEntry", "TCombobox", "TCheckbutton", "TRadiobutton",
                 "TMenubutton", "TSpinbox", "TLabelframe.Label", "TNotebook.Tab",
                 "Treeview", "Treeview.Heading"):
        style.configure(name, font=table_spec(size) if name=="Treeview" else spec)
