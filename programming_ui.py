"""Native programming/preflight panel. Hardware operations are read only."""
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
import threading,queue,json,sys
from pathlib import Path
from flash_preflight import read_bin,get_profile,inspect,save_corrected,recovery_review,write_new
from ecu_reader import IsoReadPort,probe,capture_full

class ProgrammingWindow:
    def __init__(self,app):
        # reuse application theming without circular imports during startup
        d=sys.modules[type(app).__module__]
        self.app=app; self.d=d;self.running=False;self.ref=None;self.target=None;self.profile=None;self.report={};self.q=queue.Queue();self.stop=threading.Event()
        self.win=tk.Toplevel(app.root);self.win.title("ECU Programming / Read-only Bench");self.win.geometry("840x640");self.win.minsize(740,550);self.win.configure(bg=d.BG);self.win.transient(app.root);self.win.update_idletasks();self.win.grab_set();self.win.protocol("WM_DELETE_WINDOW",self.close)
        head=d.frame(self.win,d.BG);head.pack(fill="x",padx=20,pady=(15,8))
        d.label(head,"ECU PROGRAMMING",19,d.ACCENT,d.BG).pack(anchor="w")
        d.label(head,"RNA Y330  /  RB7 Z530  ·  Openport 2.0  ·  READ ONLY",10,d.MUTED,d.BG).pack(anchor="w")
        self.state_label=d.label(head,"Choose exact original BIN to identify the profile",10,d.FG,d.BG);self.state_label.pack(anchor="w",pady=6)
        g=d.frame(self.win);g.pack(fill="x",padx=20,pady=(0,10))
        for i in range(3):g.columnconfigure(i,weight=1)
        self.buttons={}
        for i,(k,title,fn) in enumerate((("ref","Open stock reference",self.reference),("target","Open candidate BIN",self.candidate),("sum","Verify SUM8",self.verify),("fix","Save SUM8-corrected draft",self.fix),("probe","Identify / probe ECU",lambda:self.start(False)),("read","Read ECU · 2 passes",lambda:self.start(True)),("recovery","Inspect recovery backup",self.recovery),("report","Save report JSON",self.save_report),("write","Write ECU · Locked",lambda:None))):
            b=d.button(g,title,fn,k=="probe");self.buttons[k]=b;b.grid(row=i//3,column=i%3,sticky="ew",padx=3,pady=3)
        self.progress=ttk.Progressbar(self.win,maximum=100);self.progress.pack(fill="x",padx=20,pady=6)
        self.out=tk.Text(self.win,bg=d.PANEL,fg=d.FG,font=(d.MONO,10),relief="flat",wrap="word",padx=12,pady=8);self.out.pack(fill="both",expand=True,padx=20,pady=5);self.out.config(state="disabled")
        row=d.frame(self.win,d.BG);row.pack(fill="x",padx=20,pady=10)
        self.cancel=d.button(row,"Cancel read",self.stop.set);self.cancel.pack(side="left")
        d.button(row,"Close",self.close).pack(side="right")
        d.label(row,"Flash / recovery execution unavailable until hardware validation",9,d.RED,d.BG).pack(side="right",padx=8)
        if app.ws.raw:
            try:self.profile=get_profile(app.ws.raw);self.ref=app.ws.raw;self.target=self.ref
            except ValueError:pass
        self.show({"scope":"Offline SUM8 and experimental read-only ISO15765. No unlock, erase, download, write, reset, recovery commands."});self.state()
    def show(self,obj):
        self.out.config(state="normal");self.out.delete("1.0","end");self.out.insert("1.0",obj if isinstance(obj,str) else json.dumps(obj,indent=2));self.out.config(state="disabled")
    def state(self):
        for k,b in self.buttons.items():
            enable=not self.running and (k=="ref" or k in ("target","probe","read","recovery") and self.ref is not None or k in ("sum","fix") and self.target is not None or k=="report" and bool(self.report))
            b.config(state="normal" if enable and k!="write" else "disabled")
        self.cancel.config(state="normal" if self.running else "disabled")
        if not self.running and self.profile:self.state_label.config(text=f"Reference: {self.profile.cal_id}  ·  full 1 MiB  ·  SHA-256 matched")
    def reference(self):
        path=filedialog.askopenfilename(parent=self.win,filetypes=[("BIN","*.bin")])
        if not path:return
        try:self.ref=read_bin(path);self.profile=get_profile(self.ref);self.target=self.ref;self.report=inspect(self.ref,self.target);self.show(self.report)
        except (OSError,ValueError) as e:
            self.ref=self.target=self.profile=None;self.report={};self.show(str(e))
        self.state()
    def candidate(self):
        path=filedialog.askopenfilename(parent=self.win,filetypes=[("BIN","*.bin")])
        if not path:return
        try:self.target=read_bin(path);self.verify()
        except (OSError,ValueError) as e:self.target=None;self.show(str(e));self.state()
    def verify(self):
        try:self.report=inspect(self.ref,self.target);self.show(self.report)
        except (OSError,ValueError) as e:self.show(str(e))
        self.state()
    def fix(self):
        if not messagebox.askyesno("Offline correction","Correct only the SUM8 byte in a NEW draft BIN? Other checksum/CVN/signature and flash suitability remain unverified.",parent=self.win):return
        path=filedialog.asksaveasfilename(parent=self.win,defaultextension=".bin",initialfile=f"{self.profile.cal_id}_SUM8_UNVERIFIED_FLASH.bin",filetypes=[("BIN","*.bin")])
        if not path:return
        try:self.report=save_corrected(path,self.ref,self.target);self.show(self.report)
        except (OSError,ValueError) as e:self.show(str(e))
        self.state()
    def recovery(self):
        path=filedialog.askopenfilename(parent=self.win,filetypes=[("Backup BIN","*.bin")])
        if not path:return
        try:self.report=recovery_review(self.ref,read_bin(path));self.show(self.report)
        except (OSError,ValueError) as e:self.show(str(e))
        self.state()
    def save_report(self):
        path=filedialog.asksaveasfilename(parent=self.win,defaultextension=".json",initialfile="AlonePerfs_ECU_Preflight.json",filetypes=[("JSON","*.json")])
        if path:
            try:write_new(path,json.dumps(self.report,indent=2).encode())
            except OSError as e:messagebox.showerror("Report",str(e),parent=self.win)
    def start(self,full):
        if self.running or self.ref is None:return
        if not messagebox.askyesno("Isolated Bench / read-only","Confirm isolated, stable powered bench, no engine or actuators, correct ECU, RPM=0, speed=0, all other J2534 tools closed. Standard default-session reads may be rejected. No writes will be attempted. Continue?",parent=self.win):return
        self.running=True;self.stop.clear();self.report={};self.progress.config(value=0);self.state();self.show("Opening official Openport ISO15765 channel…")
        ref=self.ref
        def work():
            port=None
            try:
                port=IsoReadPort()
                if full:
                    raw,report=capture_full(port,ref,self.stop,lambda stage,n,total:self.q.put(("progress",(stage,n,total))))
                    self.q.put(("done",(raw,report)))
                else:self.q.put(("done",(None,probe(port,ref))))
            except Exception as e:self.q.put(("error",{"status":"STOP_READ","error":str(e),"flash_write_verified":False}))
            finally:
                if port:port.close()
        def run():
            # ensure port is closed before dialog allows new operation
            try:work()
            except Exception as e:self.q.put(("error",{"status":"STOP_CLOSE_ERROR","error":str(e),"flash_write_verified":False}))
            finally:self.q.put(("closed",None))
        threading.Thread(target=run,daemon=True).start();self.win.after(75,self.poll)
    def poll(self):
        if not self.running:return
        while True:
            try:k,v=self.q.get_nowait()
            except queue.Empty:break
            if k=="progress":
                stage,n,total=v;self.progress.config(value=100*n/total);self.state_label.config(text=f"{stage}: {n:,} / {total:,} bytes")
            elif k=="done":self.pending=v
            elif k=="error":self.pending=(None,v)
            elif k=="closed":
                self.running=False;self.state()
                raw,self.report=getattr(self,"pending",(None,{"status":"STOP_UNKNOWN"}));self.show(self.report);self.state()
                if raw is not None:
                    p=filedialog.asksaveasfilename(parent=self.win,defaultextension=".bin",initialfile=self.profile.cal_id+"_READBACK.bin",filetypes=[("BIN","*.bin")])
                    if p:
                        try:write_new(p,raw);write_new(Path(p).with_suffix(".json"),json.dumps(self.report,indent=2).encode())
                        except OSError as e:messagebox.showerror("Readback save",str(e),parent=self.win)
                return
        self.win.after(75,self.poll)
    def close(self):
        if self.running:
            messagebox.showinfo("Read active","Cancel read or wait for the channel to close.",parent=self.win);return
        self.win.grab_release();self.win.destroy();self.app.programming=None;self.app.refresh_controls()
