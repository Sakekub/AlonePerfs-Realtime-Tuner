"""Check the live Preview 23 download from the actual v1 dialog. Do not execute it."""
import sys, time, shutil
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import desktop, updater, appearance
import tkinter as tk

assert updater.preview_supported()
desktop.DRAFT = False
root = tk.Tk()
app = desktop.Desktop(root, simulation=True, preferences=appearance.DEFAULT, auto_updates=False)
root.update()
def click():
    app.open_update_settings()
    root.update()
    window=root.grab_current()
    btn=next(w for w in window.winfo_children() if getattr(w,'_text','')=='Install Preview 23 (x64)')
    assert btn.winfo_viewable()
    btn.invoke()

with patch.object(desktop.messagebox,'askyesno',return_value=False),patch.object(updater,'download_preview') as download:
    click()
    download.assert_not_called()
with patch.object(desktop.messagebox,'askyesno',return_value=True),patch.object(desktop.messagebox,'showerror') as error,patch.object(desktop.messagebox,'showinfo') as info,patch.object(updater,'launch_preview') as launch:
    click()
    until=time.monotonic()+100
    while app.update_busy and time.monotonic()<until:
        root.update()
        time.sleep(.03)
    assert not error.called and not info.called,(error.call_args,info.call_args)
    launch.assert_called_once()
    p=launch.call_args.args[0]
    assert updater.sha256_file(p)==updater.PREVIEW_SHA
    print('PASS Preview 23 via Settings > Updates, cancellation and actual verified download',updater.PREVIEW_SHA)
    shutil.rmtree(p.parent)
root.destroy()
