"""Native reprogramming evidence workflow. No actual erase, write or recovery."""
import studio_colors as theme_ui
import passthru
from font_style import font_spec
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
import threading,queue,json,sys
from pathlib import Path
import flash_preflight as f
import flash_integrity as integrity
from ecu_reader import IsoReadPort,identify,ReadTrace,capture_full

def read_job(ref,full,stop,events):
    port=trace=None;raw=None;report={};before=after=None;err=None;closed=False
    try:
        if stop.is_set():raise InterruptedError("Cancelled")
        port=IsoReadPort();trace=ReadTrace(port);before=port.voltage()
        if full:raw,report=capture_full(trace,ref,stop,lambda stage,n,total:events.put(("progress",(stage,n,total))))
        else:report=identify(trace,ref)
        if stop.is_set():raise InterruptedError("Cancelled")
        after=port.voltage()
    except Exception as e:err=str(e)
    finally:
        if port:
            try:port.close();closed=True
            except Exception as e:err=str(e)
        evidence={"read_report":report,"trace":trace.snapshot() if trace else None,"voltage_before":before,"voltage_after":after,"channel_closed":closed,"error":err,"reference_sha256":f.sha(ref),"flash_authorized":False}
        events.put(("done",(None if err else raw,evidence)))

class ProgrammingWindow:
    def __init__(self,app):
        d=sys.modules[type(app).__module__];self.app=app;self.d=d
        self.running=False;self.ref=None;self.target=None;self.profile=None;self.report={};self.q=queue.Queue();self.stop=threading.Event()
        self.backup=None;self.backup_provenance=None;self.saved=False;self.last=None;self.evidence=None;self.external=None;self.rehearsal=None;self.hardware_fault=getattr(app,"programming_hardware_fault",False)
        self.win=tk.Toplevel(app.root);self.win.title("DidisTuningSuite · ECU Reprogramming");self.win.geometry("1120x790");self.win.minsize(1000,720)
        self.win.configure(bg=d.BG);self.win.transient(app.root);self.win.grab_set();self.win.protocol("WM_DELETE_WINDOW",self.close)
        mast=tk.Frame(self.win,bg=theme_ui.PANEL);mast.pack(fill="x")
        d.label(mast,"ECU REPROGRAMMING",17,theme_ui.WHITE,theme_ui.PANEL).pack(side="left",padx=18,pady=13)
        d.label(mast,passthru.driver_label().upper()+"  /  FLASH WRITE LOCKED",10,theme_ui.PALE,theme_ui.PANEL).pack(side="right",padx=16)
        self.state_label=d.label(self.win,"Select exact original RNA Y330 / RB7 Z530",10,d.MUTED,d.BG);self.state_label.pack(anchor="w",padx=18,pady=8)
        grid=d.frame(self.win,d.BG);grid.pack(fill="x",padx=14,pady=(0,7));self.buttons={}
        actions=[("ref","Open stock BIN",self.reference),("target","Open candidate BIN",self.candidate),("sum","Verify SUM8",self.verify),("fix","Save SUM8 draft",self.fix),
                 ("probe","Identify / CVN",lambda:self.start(False)),("read","Probe + ROM ×2",lambda:self.start(True)),("recovery","Import backup",self.recovery),("save_backup","Save readback",self.save_backup),
                 ("integrity","BIN integrity",self.show_integrity),("external","Compare checksum BIN",self.compare_external),("virtual","Virtual rehearsal",self.simulate),("write","Physical Write · LOCKED",lambda:None)]
        for i,(key,title,fn) in enumerate(actions):
            grid.columnconfigure(i%4,weight=1);b=d.button(grid,title,fn,key in ("ref","probe","virtual"));b.grid(row=i//4,column=i%4,sticky="ew",padx=3,pady=3);self.buttons[key]=b
        split=d.frame(self.win,d.BG);split.pack(fill="both",expand=True,padx=17,pady=(0,6));split.columnconfigure(0,weight=5);split.columnconfigure(1,weight=4);split.rowconfigure(0,weight=1)
        left=d.frame(split,highlightthickness=1,highlightbackground=d.LINE);left.grid(row=0,column=0,sticky="nsew",padx=(0,4))
        d.label(left,"BIN integrity · file partitions",13,d.FG).pack(anchor="w",padx=10,pady=8)
        self.tree=ttk.Treeview(left,columns=("offset","size","diff","status"),show="headings",height=16)
        for k,t,w in (("offset","File offset",145),("size","KiB",50),("diff","Changed",75),("status","Status",145)):
            self.tree.heading(k,text=t);self.tree.column(k,width=w,anchor="center")
        self.tree.tag_configure("blocked",foreground=d.RED);self.tree.pack(fill="both",expand=True,padx=9,pady=(0,8))
        right=d.frame(split,highlightthickness=1,highlightbackground=d.LINE);right.grid(row=0,column=1,sticky="nsew",padx=(4,0))
        d.label(right,"Readiness & evidence",13,d.FG).pack(anchor="w",padx=10,pady=8)
        self.out=tk.Text(right,bg=d.CARD,fg=d.FG,font=font_spec(9),relief="flat",wrap="word",padx=10,pady=8,width=40,height=13)
        sb=ttk.Scrollbar(right,orient="vertical",command=self.out.yview);self.out.config(yscrollcommand=sb.set);sb.pack(side="right",fill="y",pady=7);self.out.pack(fill="both",expand=True,padx=9,pady=(0,8));self.out.config(state="disabled")
        bottom=d.frame(self.win,d.BG);bottom.pack(fill="x",padx=18,pady=(0,10),before=split,side="bottom")
        self.progress=ttk.Progressbar(bottom,maximum=100);self.progress.pack(fill="x",pady=4)
        row=d.frame(bottom,d.BG);row.pack(fill="x")
        self.cancel=d.button(row,"Cancel operation",self.stop.set);self.cancel.pack(side="left")
        self.buttons["report"]=d.button(row,"Save report JSON",self.save_report);self.buttons["report"].pack(side="left",padx=6)
        d.button(row,"Close",self.close).pack(side="right")
        d.label(row,"File offsets only · no physical programming/recovery",9,d.RED,d.BG).pack(side="right",padx=8)
        if app.ws.raw and not app.ws.protected:
            try:self.set_reference(app.ws.raw)
            except ValueError:pass
        self.refresh()
    def set_reference(self,raw):
        self.profile=f.get_profile(raw);self.ref=raw;self.target=raw;self.backup=None;self.saved=False;self.backup_provenance=None;self.evidence=self.external=self.rehearsal=None;self.last=None;self.report=integrity.inspect(raw,raw)
    def set_candidate(self,raw):
        r=integrity.inspect(self.ref,raw);self.target=raw;self.report=r;self.external=self.rehearsal=None;self.last=None;self.refresh()
    def refresh(self):
        r=self.report
        for i in self.tree.get_children():self.tree.delete(i)
        for row in r.get("rows",[]):
            self.tree.insert("","end",values=(f"{row['start']:06X} – {row['end_exclusive']-1:06X}",row["size"]//1024,row["changed"],row["status"]),tags=("blocked",) if "BLOCK" in row["status"] else ())
        if self.profile and not self.running:self.state_label.config(text=f"{self.profile.cal_id} · {r.get('changed_bytes',0):,} changed bytes · prefix {r.get('prefix','—')} · SUM8 {r.get('full_sum8','—')}"+(" · RESTART REQUIRED" if self.hardware_fault else ""))
        self.show({"stock":self.profile.cal_id if self.profile else None,"preflight":{k:v for k,v in r.items() if k!="rows"},"backup":self.backup_provenance,
                   "backup_saved":self.saved,"last":self.last,"external":self.external,"virtual":self.rehearsal,"hardware_evidence":self.evidence,
                   "flash_authorized":False,"recovery_authorized":False})
        self.state()
    def show(self,obj):
        self.out.config(state="normal");self.out.delete("1.0","end");self.out.insert("1.0",obj if isinstance(obj,str) else json.dumps(obj,indent=2));self.out.config(state="disabled")
    def state(self):
        compatible=bool(self.report.get("eligible_for_offline_sum8_correction"))
        enabled={"ref":True,"target":self.ref is not None,"sum":self.target is not None,"fix":compatible,
                 "read":self.ref is not None and not self.hardware_fault,"probe":self.ref is not None and not self.hardware_fault,
                 "recovery":self.ref is not None,"save_backup":self.backup is not None,"integrity":self.target is not None,
                 "external":compatible,"virtual":compatible and self.report.get("checks",{}).get("sum8_zero"),"report":bool(self.report or self.evidence),"write":False}
        for k,b in self.buttons.items():b.config(state="normal" if not self.running and enabled.get(k,False) else "disabled")
        self.cancel.config(state="normal" if self.running else "disabled")
    def run_offline(self,fn):
        try:fn();self.refresh()
        except (OSError,ValueError,RuntimeError) as e:self.last={"status":"STOP","error":str(e)};self.refresh();messagebox.showwarning("ECU programming",str(e),parent=self.win)
    def reference(self):
        path=filedialog.askopenfilename(parent=self.win,filetypes=[("BIN","*.bin")])
        if path:self.run_offline(lambda:self.set_reference(f.read_bin(path)))
    def candidate(self):
        path=filedialog.askopenfilename(parent=self.win,filetypes=[("BIN","*.bin")])
        if path:self.run_offline(lambda:self.set_candidate(f.read_bin(path)))
    def verify(self):self.run_offline(lambda:self.set_candidate(self.target))
    def show_integrity(self):
        self.refresh()
        if self.report.get("possible_application_export"):messagebox.showwarning("Protected prefix","First 32 KiB are FF-filled. Possible application-only export. No boot reconstruction or correction.",parent=self.win)
    def fix(self):
        if not self.report.get("eligible_for_offline_sum8_correction"):return
        if not messagebox.askyesno("Offline SUM8","Create a new SUM8-only corrected copy? Not flash-ready.",parent=self.win):return
        path=filedialog.asksaveasfilename(parent=self.win,defaultextension=".bin",initialfile=self.profile.cal_id+"_SUM8_OFFLINE_NOT_FLASH.bin")
        if not path:return
        def work():
            if not Path(path).name.upper().endswith("_SUM8_OFFLINE_NOT_FLASH.BIN"):raise ValueError("Use suffix _SUM8_OFFLINE_NOT_FLASH.bin")
            raw,report=f.correct(self.ref,self.target);integrity.pair(path,raw,report);self.set_candidate(raw);self.last={"status":"SUM8_DRAFT_SAVED","flash_authorized":False}
        self.run_offline(work)
    def compare_external(self):
        path=filedialog.askopenfilename(parent=self.win,filetypes=[("Checksum tool result","*.bin")])
        if path:self.run_offline(lambda:setattr(self,"external",integrity.external(self.ref,self.target,f.read_bin(path))))
    def recovery(self):
        path=filedialog.askopenfilename(parent=self.win,filetypes=[("Backup BIN","*.bin")])
        if not path:return
        def work():
            raw=f.read_bin(path);rep=integrity.inspect(self.ref,raw)
            if not rep["eligible_for_offline_sum8_correction"]:raise ValueError("Backup identity or protected region mismatch")
            self.backup=raw;self.backup_provenance="IMPORTED / NOT CONNECTED READBACK";self.saved=False;self.rehearsal=None
        self.run_offline(work)
    def save_backup(self):
        if self.backup is None:return
        p=filedialog.asksaveasfilename(parent=self.win,defaultextension=".bin",initialfile=self.profile.cal_id+"_BACKUP.bin")
        if p:
            def work():
                integrity.pair(p,self.backup,{"status":"BACKUP_FILE_ONLY","source":self.backup_provenance,"sha256":f.sha(self.backup),"evidence":self.evidence,"recovery_verified":False});self.saved=True
            self.run_offline(work)
    def save_report(self):
        p=filedialog.asksaveasfilename(parent=self.win,defaultextension=".json",initialfile="DidisTuningSuite_ECU_Evidence.json")
        if p:self.run_offline(lambda:f.write_new(p,json.dumps({"preflight":self.report,"backup_source":self.backup_provenance,"saved":self.saved,"evidence":self.evidence,"external":self.external,"virtual":self.rehearsal,"flash_authorized":False,"recovery_authorized":False},indent=2).encode()))
    def simulate(self):
        choice=messagebox.askyesnocancel("Virtual rehearsal","YES: changed 4 KiB host chunks only.\nNO: copy entire image.\nCancel: stop.\nNo hardware or sector erase commands.",parent=self.win)
        if choice is None:return
        def work():self.rehearsal=integrity.virtual(self.ref,self.target,self.backup,"changed" if choice else "full");self.last={"status":"VIRTUAL_PASS_ONLY"};self.progress.config(value=100)
        self.run_offline(work)
    def start(self,full):
        if self.running or self.ref is None or self.hardware_fault:return
        if self.backup_provenance=="TWO_CONNECTED_READS" and not self.saved:
            self.save_backup()
            if not self.saved:return
        if not messagebox.askyesno("Isolated bench only","Confirm isolated ECU, stable supply, no engine or actuators, RPM/speed=0, correct ECU and other J2534 tools closed. No writes. Continue?",parent=self.win):return
        self.running=True;self.stop.clear();self.pending=None;self.evidence=None
        if self.backup_provenance=="TWO_CONNECTED_READS":self.backup_provenance="PRIOR READ / NOT CURRENT SESSION"
        self.progress.config(value=0);self.state();self.show("Opening "+passthru.driver_label()+" / read only…")
        ref=self.ref
        threading.Thread(target=read_job,args=(ref,full,self.stop,self.q),daemon=True).start();self.win.after(75,self.poll)
    def poll(self):
        if not self.running:return
        while True:
            try:k,v=self.q.get_nowait()
            except queue.Empty:break
            if k=="progress":
                stage,n,total=v;self.progress.config(value=(0 if stage.endswith("1") else 50)+50*n/total);self.state_label.config(text=f"{stage}: {n:,}/{total:,}")
            elif k=="done":
                self.running=False;raw,self.evidence=v
                error=self.evidence["error"]
                if error and "J2534 CLOSE FAILED" in error:self.hardware_fault=True;self.app.programming_hardware_fault=True
                if raw is not None and self.evidence["channel_closed"] and not error:
                    self.backup=raw;self.backup_provenance="TWO_CONNECTED_READS";self.saved=False;self.rehearsal=None
                self.last={"status":"STOP" if error else "READ_ONLY_COMPLETE","error":error};self.progress.config(value=0 if error else 100);self.refresh()
                if raw is not None and not error:self.save_backup()
                return
        self.win.after(75,self.poll)
    def close(self):
        if self.running:messagebox.showinfo("Read active","Cancel or wait for J2534 driver to close",parent=self.win);return
        if self.backup_provenance=="TWO_CONNECTED_READS" and not self.saved and not messagebox.askyesno("Unsaved readback","Discard unsaved readback?",parent=self.win):return
        self.win.grab_release();self.win.destroy();self.app.programming=None;self.app.refresh_controls()
