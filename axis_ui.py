"""File-local axis workbench. No implied address discoveries or ECU connections."""
from font_style import font_spec
import tkinter as tk
from tkinter import filedialog,messagebox
from pathlib import Path
import json
from axis_model import Binding

def parse(text):return [float(s) for s in text.replace(","," ").split()]

def open_axes(app,offline=False):
    import sys
    d=sys.modules[type(app).__module__]
    if app.bench or app.programming or app.studio or app.phase!="idle":return
    binding=None
    if offline:
        p=filedialog.askopenfilename(parent=app.root,title="Select complete source BIN (will not be modified)",filetypes=[("BIN","*.bin")])
        if not p:return
        q=filedialog.askopenfilename(parent=app.root,title="Select independently reviewed exact-source axis definition",filetypes=[("Axis definition JSON","*.json")])
        if not q:return
        try:
            if Path(p).stat().st_size!=0x100000 or Path(q).stat().st_size>64*1024:raise ValueError("Invalid file size")
            binding=Binding(Path(p).read_bytes(),json.loads(Path(q).read_text(encoding="utf-8-sig")))
        except (ValueError,OSError) as e:messagebox.showerror("Bind axis",str(e),parent=app.root);return
        vals=binding.current()
    else:
        if not app.can_edit():return
        vals={"rpm":app.ws.active.x,"map":app.ws.active.y}
    w=tk.Toplevel(app.root);w.title("Offline axis binding" if binding else "Edit demo axes");w.transient(app.root);w.configure(bg=d.BG);w.grab_set()
    d.label(w,"AXIS EDITOR",16,d.ACCENT,d.BG).pack(anchor="w",padx=16,pady=(14,4))
    info=(f"{binding.profile}  ·  exact source {binding.sha[:12]}…\nOperator definition only; semantics and checksum unvalidated." if binding else f"{app.ws.active.name}  ·  Simulation only\nChanges apply to this map; cell values are unchanged.")
    d.label(w,info,10,d.MUTED,d.BG,justify="left",wraplength=550).pack(anchor="w",padx=16,pady=(0,12))
    inputs={}
    for k,title in (("rpm","RPM axis"),("map","MAP absolute axis (kPa)")):
        d.label(w,f"{title} — {len(vals[k])} points",11,d.FG,d.BG).pack(anchor="w",padx=16)
        t=tk.Text(w,width=66,height=4,bg=d.CARD,fg=d.FG,insertbackground=d.FG,relief="flat",font=font_spec(11),wrap="word");t.pack(fill="x",padx=16,pady=(4,10));t.insert("1.0",", ".join(f"{v:.12g}" for v in vals[k]));inputs[k]=t
    status=d.label(w,"Strictly ascending. Exact point count. No automatic resampling.",10,d.MUTED,d.BG,wraplength=530,justify="left");status.pack(anchor="w",padx=16,pady=4)
    def values():return {k:parse(t.get("1.0","end")) for k,t in inputs.items()}
    def apply():
        try:
            v=values()
            if binding:
                _,r=binding.patch(v)
                if not messagebox.askyesno("Offline file only",f"{r['changed_bytes']} bytes change. Checksum is NOT corrected, addresses not endorsed by software. Export unverified BIN and audit?",parent=w):return
                path=filedialog.asksaveasfilename(parent=w,initialfile=binding.profile+"_AXIS_UNVERIFIED_FLASH.bin",defaultextension=".bin")
                if not path:return
                binding.save(path,v);status.config(text="Unverified BIN + JSON audit created. Do not flash.",fg=d.ACCENT)
                return
            app.ws.edit_axes(v["rpm"],v["map"],app.mode,app.phase);app.trace_cells.clear();app.trace_key=None;app.refresh_workspace();w.destroy()
        except (ValueError,OSError) as e:status.config(text=str(e),fg=d.RED)
    row=d.frame(w,d.BG);row.pack(fill="x",padx=16,pady=14)
    d.button(row,"Cancel",w.destroy).pack(side="left")
    d.button(row,"Export BIN + audit" if binding else "Apply (demo only)",apply,True).pack(side="right")
    return w
