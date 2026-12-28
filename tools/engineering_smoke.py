"""Native GUI smoke test; no driver access, no file writes to stable preferences."""
import sys,time,tempfile,tkinter as tk
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop import Desktop
import appearance

with tempfile.TemporaryDirectory() as work:
    root=tk.Tk()
    app=Desktop(root,preferences=appearance.DEFAULT,auto_updates=False)
    def pump(t=.25):
        end=time.monotonic()+t
        while time.monotonic()<end:
            root.update()
            time.sleep(.005)
    try:
        pump()
        app.open_studio()
        s=app.studio
        pump()
        assert s and s.root.winfo_ismapped()
        s.vault_root=Path(work)/'vault'
        s.demo_log()
        pump()
        s.run_analysis()
        pump()
        assert s.result.accepted>100
        for page in s.PAGES:
            s.show(page);pump()
        s.show('Projects');pump()
        pid=s.vault.create('Smoke test','Civic FD','RNA-Y330')
        s.refresh_projects(pid)
        assert s.pt.selection()==(pid,)
        s.close();pump()
        app.open_programming();p=app.programming;pump()
        assert p.buttons["write"].cget("state")=="disabled"
        p.close();pump()
        assert not app.auto_updates
    finally:
        root.destroy()
print("PASS: five Studio pages, project archive, physical write lock, private updater.")
