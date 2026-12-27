"""AlonePerfs Windows desktop tuner. Native Tk window; no browser/HTTP service."""
import argparse, csv, json, math, queue, threading, time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from logger_session import Session
from j2534 import TRANSPORTS
from desktop_model import Workspace, RPM, LOAD
from bench_probe import validate_bin, PROFILE_NAMES, BenchPort, capture, classify

BG="#10151a"; PANEL="#192129"; CARD="#202a33"; LINE="#35434d"
FG="#e3e9ed"; MUTED="#9bacb7"; ACCENT="#f5ab57"; TEAL="#5bd1bf"; RED="#ff967f"
FONT="Segoe UI"; MONO="Consolas"
METRICS=[("rpm","ENGINE SPEED","rpm",0),("map","MANIFOLD PRESS.","kPa",1),
         ("tps","THROTTLE","%",1),("ign","IGNITION","°",1),
         ("stft","SHORT TRIM","%",1),("ect","COOLANT","°C",0),
         ("ltft","LONG TRIM","%",1),("maf","AIR FLOW","g/s",1),
         ("iat","INTAKE TEMP","°C",0),("load","ENGINE LOAD","%",1),
         ("speed","SPEED","km/h",0),("loop","FUEL LOOP","",0)]
SERIES=[("rpm","RPM",7500,ACCENT),("map","MAP",255,TEAL),("tps","TPS",100,"#b5a1fa")]

def label(parent,text="",size=10,color=FG,bg=PANEL,**kwargs):
    return tk.Label(parent,text=text,font=(FONT,size),fg=color,bg=bg,**kwargs)
def button(parent,text,command,primary=False):
    return tk.Button(parent,text=text,command=command,bg=ACCENT if primary else CARD,
        fg="#152028" if primary else FG,activebackground="#b9854e" if primary else LINE,
        activeforeground=FG,disabledforeground="#71818c",relief="flat",bd=0,
        font=(FONT,10,"bold"),padx=12,pady=7,cursor="hand2")
def frame(parent,bg=PANEL,**kw):return tk.Frame(parent,bg=bg,**kw)
def hex_color(t):
    stops=((52,137,159),(107,177,167),(218,200,137),(243,158,82),(222,106,82))
    p=max(0,min(1,t))*4;i=min(3,int(p));f=p-i
    return "#"+"".join(f"{round(a+(b-a)*f):02x}" for a,b in zip(stops[i],stops[i+1]))
def fmt(v,dp=0):return "—" if v is None else v if isinstance(v,str) else f"{v:.{dp}f}"

class Desktop:
    def __init__(self,root,simulation=True):
        self.root=root;self.root.title("AlonePerfs · Realtime Tuner | Desktop")
        self.root.configure(bg=BG);self.root.geometry("1440x840");self.root.minsize(1050,650)
        self.ws=Workspace();self.session=Session();self.mode="demo" if simulation else "offline"
        self.phase="idle";self.data={};self.history=deque(maxlen=180);self.log=[];self.recording=False
        self.logsource="";self.lastseq=-1;self.starttime=time.monotonic();self.lastsample=0
        self.view="2D";self.map_geom=None;self.drag=None;self.bench=None;self.closing=False
        self._widgets()
        self.refresh_workspace();self.refresh_controls();self.root.protocol("WM_DELETE_WINDOW",self.close)
        self.root.after(100,self.tick)

    def _widgets(self):
        top=frame(self.root,BG);top.pack(fill="x",padx=16,pady=(13,8))
        brand=frame(top,BG);brand.pack(side="left")
        label(brand,"ALONEPERFS",20,ACCENT,BG).pack(anchor="w")
        label(brand,"REALTIME TUNER  /  DESKTOP",9,MUTED,BG).pack(anchor="w")
        tools=frame(top,BG);tools.pack(side="right")
        for name,fn in (("Demo",self.reset_demo),("Open BIN",self.open_bin),("RAM Bench",self.open_bench)):
            b=button(tools,name,fn);b.pack(side="left",padx=3)
            if name=="Demo":self.demo_btn=b
            elif name=="Open BIN":self.open_btn=b
            else:self.bench_btn=b
        self.transport=tk.StringVar(value="can11")
        style=ttk.Style(self.root);style.theme_use("clam")
        style.configure("TCombobox",fieldbackground=CARD,background=CARD,foreground=FG,
            selectbackground=CARD,selectforeground=FG,arrowcolor=FG,bordercolor=LINE)
        self.combo=ttk.Combobox(tools,values=list(TRANSPORTS),textvariable=self.transport,
                                 width=9,state="readonly",font=(FONT,10));self.combo.pack(side="left",padx=6)
        self.connect_btn=button(tools,"Connect ECU",self.connect,True);self.connect_btn.pack(side="left",padx=3)
        self.disconnect_btn=button(tools,"Disconnect",self.disconnect);self.disconnect_btn.pack(side="left",padx=3)
        bar=frame(self.root,CARD);bar.pack(fill="x",padx=16,pady=(0,10))
        self.status=label(bar,"SIMULATION",10,ACCENT,CARD);self.status.pack(side="left",padx=12,pady=7)
        self.message=label(bar,"Demo signals — no ECU writes",10,MUTED,CARD);self.message.pack(side="left",padx=12)
        label(bar,"RAM WRITE LOCKED",10,RED,CARD).pack(side="right",padx=12)
        body=frame(self.root,BG);body.pack(fill="both",expand=True,padx=16,pady=(0,6))
        body.columnconfigure(0,weight=0,minsize=176);body.columnconfigure(1,weight=1)
        body.columnconfigure(2,weight=0,minsize=260);body.rowconfigure(0,weight=3);body.rowconfigure(1,weight=1)
        side=frame(body);side.grid(row=0,column=0,rowspan=2,sticky="nsew",padx=(0,8))
        label(side,"WORKSPACE",10,MUTED).pack(anchor="w",padx=12,pady=(12,5))
        self.project=label(side,"",11,ACCENT,wraplength=165,justify="left");self.project.pack(anchor="w",padx=12,pady=(0,10))
        self.nav=tk.Listbox(side,bg=PANEL,fg=FG,selectbackground="#3a4b54",selectforeground=FG,
            borderwidth=0,highlightthickness=0,activestyle="none",font=(FONT,10),exportselection=False,width=19)
        self.nav.pack(fill="both",expand=True,padx=8);self.nav.bind("<<ListboxSelect>>",self.select_map)
        self.info=label(side,"",9,MUTED,wraplength=164,justify="left");self.info.pack(anchor="w",padx=12,pady=12)
        central=frame(body);central.grid(row=0,column=1,sticky="nsew",padx=(0,8))
        heading=frame(central);heading.pack(fill="x",padx=12,pady=10)
        self.map_title=label(heading,"",16,FG);self.map_title.pack(side="left")
        for view in ("3D","2D"):
            button(heading,view,lambda v=view:self.set_view(v)).pack(side="right",padx=2)
        self.map_sub=label(central,"",10,MUTED);self.map_sub.pack(anchor="w",padx=12)
        self.canvas=tk.Canvas(central,bg=PANEL,highlightthickness=0,bd=0,takefocus=True)
        self.canvas.pack(fill="both",expand=True,padx=8,pady=5)
        self.canvas.bind("<Configure>",lambda e:self.draw_map())
        self.canvas.bind("<Button-1>",self.select_cell);self.canvas.bind("<B1-Motion>",self.drag_cell)
        self.canvas.bind("<ButtonRelease-1>",lambda e:setattr(self,"drag",None))
        for key,dr,dc in (("Up",-1,0),("Down",1,0),("Left",0,-1),("Right",0,1)):
            self.canvas.bind("<"+key+">",lambda e,dr=dr,dc=dc:self.key_cell(dr,dc,bool(e.state&1)))
        editbar=frame(central);editbar.pack(fill="x",padx=10,pady=(2,10))
        self.step=tk.StringVar(value="1")
        self.step_entry=tk.Entry(editbar,textvariable=self.step,width=7,bg=CARD,fg=FG,insertbackground=FG,relief="flat",font=(MONO,11))
        self.step_entry.pack(side="left",ipady=6,padx=(0,5))
        self.edit_buttons=[]
        for name,op in (("Set","set"),("+","plus"),("−","minus"),("%","percent"),("Undo","undo"),("Reset","reset")):
            b=button(editbar,name,lambda op=op:self.edit(op));b.pack(side="left",padx=2);self.edit_buttons.append(b)
        button(editbar,"CSV",self.export_map).pack(side="right",padx=2)
        self.selection=label(central,"",9,MUTED);self.selection.pack(anchor="w",padx=12,pady=(0,8))
        right=frame(body);right.grid(row=0,column=2,rowspan=2,sticky="nsew")
        label(right,"TELEMETRY",11,FG).pack(anchor="w",padx=12,pady=(12,8))
        grid=frame(right);grid.pack(fill="both",expand=True,padx=8,pady=(0,8))
        grid.columnconfigure(0,weight=1);grid.columnconfigure(1,weight=1)
        self.metric={}
        for i,(k,name,unit,dp) in enumerate(METRICS):
            tile=frame(grid,CARD);tile.grid(row=i//2,column=i%2,sticky="nsew",padx=3,pady=3)
            grid.rowconfigure(i//2,weight=1)
            label(tile,name,8,MUTED,CARD).pack(anchor="w",padx=8,pady=(7,0))
            self.metric[k]=label(tile,"—",18,FG,CARD);self.metric[k].pack(anchor="w",padx=8)
            label(tile,unit,8,MUTED,CARD).pack(anchor="w",padx=8,pady=(0,6))
        bottom=frame(body);bottom.grid(row=1,column=1,sticky="nsew",padx=(0,8),pady=(8,0))
        phead=frame(bottom);phead.pack(fill="x",padx=10,pady=(7,1))
        label(phead,"LIVE TRACES",10,FG).pack(side="left")
        for k,name,scale,col in SERIES:label(phead,name,9,col).pack(side="right",padx=6)
        self.plot=tk.Canvas(bottom,bg=PANEL,highlightthickness=0,bd=0,height=100)
        self.plot.pack(fill="both",expand=True,padx=8);self.plot.bind("<Configure>",lambda e:self.draw_plot())
        logbar=frame(bottom);logbar.pack(fill="x",padx=8,pady=(2,7))
        self.rec_btn=button(logbar,"Record",self.record);self.rec_btn.pack(side="left")
        self.log_count=label(logbar,"0 samples",9,MUTED);self.log_count.pack(side="left",padx=10)
        button(logbar,"Log CSV",self.export_log).pack(side="right",padx=2)
        button(logbar,"Edit audit",self.export_audit).pack(side="right",padx=2)
        foot=frame(self.root,BG);foot.pack(fill="x",padx=16,pady=(0,8))
        label(foot,"J2534  •  Mode 01 read-only  •  Simulation edits only",9,MUTED,BG).pack(side="left")
        self.rate=label(foot,"Native desktop",9,MUTED,BG);self.rate.pack(side="right")

    def refresh_workspace(self):
        self.project.config(text=self.ws.name)
        self.nav.delete(0,"end")
        for m in self.ws.maps:self.nav.insert("end",m.name)
        if self.ws.maps:self.nav.selection_set(self.ws.index)
        self.draw_map()
    def select_map(self,event=None):
        selected=self.nav.curselection()
        if selected and selected[0]!=self.ws.index:self.ws.choose(selected[0]);self.draw_map()
    def set_view(self,v):self.view=v;self.draw_map()
    def draw_map(self):
        if not hasattr(self,"canvas"):return
        c=self.canvas;c.delete("all");m=self.ws.active
        w=max(1,c.winfo_width());h=max(1,c.winfo_height())
        self.map_geom=None
        if m is None:
            self.map_title.config(text="RB7 Z530")
            self.map_sub.config(text="Exact stock file recognized · maps not independently validated")
            c.create_text(w/2,h/2,text="RAM Bench profile available\nNo guessed calibration map displayed",fill=MUTED,font=(FONT,13),justify="center",width=max(100,w-20))
            self.info.config(text="Stock BIN · read-only\nRAM mapping unverified")
            self.selection.config(text="No map selected");self.refresh_controls();return
        self.map_title.config(text=m.name)
        self.map_sub.config(text=f"20 × 10  |  {m.bits}  |  {'Sample axes / simulation' if self.ws.sha is None else 'Raw candidate / axes unverified'}")
        self.info.config(text=("SIMULATION" if self.ws.sha is None else f"READ ONLY\nOffset 0x{m.offset:X}")+"\n"+m.unit+"\nNo calibration transferred")
        values=[v for v in m.cells if v is not None];lo=min(values,default=0);hi=max(values,default=1)
        def tint(v):return hex_color(.5 if v is None or lo==hi else (v-lo)/(hi-lo))
        if self.view=="3D":
            # One canvas polygon per surface cell, never a browser/HTML.
            left=w*.09;top=h*.73;dx=w*.035;dy=h*.023
            def pt(r,k):
                v=m.cells[r*20+k];z=0 if v is None or hi==lo else (v-lo)/(hi-lo)
                return (left+k*dx+r*dx*.7,top-r*dy-k*dy*.16-z*h*.34)
            for r in range(8,-1,-1):
                for k in range(19):
                    points=[pt(r,k),pt(r,k+1),pt(r+1,k+1),pt(r+1,k)]
                    c.create_polygon(*[q for p in points for q in p],fill=tint(m.cells[r*20+k]),outline=BG)
            c.create_text(10,10,text=f"Min {fmt(lo,m.dp)} / Max {fmt(hi,m.dp)}",anchor="nw",fill=MUTED,font=(MONO,10))
        else:
            left=48;top=26;cw=max(1,(w-left-7)/20);ch=max(1,(h-top-5)/10)
            self.map_geom=(left,top,cw,ch)
            for k in range(20):
                c.create_text(left+(k+.5)*cw,top/2,text=str(RPM[k] if self.ws.sha is None else k+1),fill=MUTED,font=(MONO,8))
            selected=set(self.ws.selected())
            for r in range(10):
                c.create_text(left*.5,top+(r+.5)*ch,text=str(LOAD[r] if self.ws.sha is None else r+1),fill=MUTED,font=(MONO,9))
                for k in range(20):
                    i=r*20+k;v=m.cells[i];x=left+k*cw;y=top+r*ch
                    c.create_rectangle(x,y,x+cw,y+ch,fill=tint(v),outline=PANEL,width=1,tags=("map",))
                    if i in selected:c.create_rectangle(x+1,y+1,x+cw-1,y+ch-1,outline="#f9f8ec",width=2)
                    if m.cells[i]!=m.original[i]:c.create_oval(x+3,y+3,x+8,y+8,fill="#151d24",outline="")
                    c.create_text(x+cw/2,y+ch/2,text=fmt(v,m.dp),fill="#152028",font=(MONO,8 if cw<38 else 9))
        self.selection.config(text=f"{len(self.ws.selected())} selected  ·  {len(self.ws.changes())} modified cells  ·  {'Demo edits only' if self.ws.sha is None else 'Read-only source'}")
        self.refresh_controls()
    def cell_at(self,x,y):
        if not self.map_geom:return None
        a,b,cw,ch=self.map_geom;r=int((y-b)//ch);k=int((x-a)//cw)
        return (r,k) if 0<=r<10 and 0<=k<20 else None
    def select_cell(self,e):
        cell=self.cell_at(e.x,e.y)
        if cell is None:return
        self.canvas.focus_set();self.drag=cell
        if e.state&1:self.drag=self.ws.sel[:2]
        self.ws.select(*self.drag,*cell);self.draw_map()
    def drag_cell(self,e):
        cell=self.cell_at(e.x,e.y)
        if self.drag and cell:self.ws.select(*self.drag,*cell);self.draw_map()
    def key_cell(self,dr,dc,shift):
        if not self.ws.active or self.view!="2D":return
        a,b,r,k=self.ws.sel;r=max(0,min(9,r+dr));k=max(0,min(19,k+dc))
        self.ws.select(a if shift else r,b if shift else k,r,k);self.draw_map()
    def edit(self,op):
        try:
            if op=="undo":self.ws.revert(self.mode,self.phase);self.refresh_workspace()
            else:self.ws.edit(op,0 if op=="reset" else float(self.step.get()),self.mode,self.phase);self.draw_map()
        except ValueError as e:messagebox.showwarning("Edit",str(e),parent=self.root)
    def refresh_controls(self):
        if not hasattr(self,"edit_buttons"):return
        busy=self.phase in ("connecting","live","stopping") or bool(self.bench)
        for b in (self.demo_btn,self.open_btn,self.bench_btn,self.connect_btn):b.config(state="disabled" if busy else "normal")
        self.combo.config(state="disabled" if busy else "readonly")
        self.disconnect_btn.config(state="normal" if self.phase in ("connecting","live","stopping") else "disabled")
        edit=self.ws.editable(self.mode,self.phase) and not self.bench
        self.step_entry.config(state="normal" if edit else "disabled")
        for b in self.edit_buttons:b.config(state="normal" if edit else "disabled")
        if not self.ws.undo:self.edit_buttons[4].config(state="disabled")
        self.rec_btn.config(state="normal" if self.mode=="demo" or self.phase=="live" else "disabled")
    def _clear_data(self):
        self.recording=False;self.rec_btn.config(text="Record");self.history.clear();self.data={}
        self.update_metrics({});self.draw_plot();self.lastseq=-1
    def reset_demo(self):
        if self.ws.changes() and not messagebox.askyesno("Reset demo","Discard current demo edits?",parent=self.root):return
        self.mode="demo";self.phase="idle";self.ws.demo();self._clear_data();self.starttime=time.monotonic()
        self.refresh_workspace();self.refresh_controls()
    def open_bin(self):
        if self.ws.changes() and not messagebox.askyesno("Open BIN","Discard current demo edits?",parent=self.root):return
        path=filedialog.askopenfilename(parent=self.root,filetypes=[("Firmware BIN","*.bin"),("All files","*.*")])
        if not path:return
        try:
            p=Path(path)
            if p.stat().st_size!=1048576:raise ValueError("Expected an exact 1 MiB reference file.")
            self.ws.load(p.read_bytes());self.mode="offline";self.phase="idle";self._clear_data();self.refresh_workspace();self.refresh_controls()
        except (ValueError,OSError) as e:messagebox.showerror("BIN",str(e),parent=self.root)
    def connect(self):
        if not messagebox.askyesno("Read-only ECU","Close HDS / WinOLS / PCMflash first. Use stationary ignition ON.\nConnect in OBD read-only mode?",parent=self.root):return
        try:
            self.mode="hardware";self.phase="connecting";self._clear_data();self.session.start(self.transport.get());self.refresh_controls()
        except Exception as e:self.phase="error";self.message.config(text=str(e));self.refresh_controls()
    def disconnect(self):
        self.session.disconnect();self.phase="stopping";self._clear_data();self.refresh_controls()
    def update_metrics(self,data):
        for k,_,_,dp in METRICS:
            v=data.get(k);self.metric[k].config(text=fmt(v,dp),fg=TEAL if k=="loop" and v=="CLOSED" else FG)
    def add_sample(self,data,stamp,source,raw=None):
        now=time.monotonic();dt=now-self.lastsample if self.lastsample else None;self.lastsample=now
        self.data=data;self.update_metrics(data);self.history.append(dict(data));self.draw_plot()
        if dt and dt>0:self.rate.config(text=f"Display sample: {1/dt:.1f} Hz  |  {'SIM' if source=='simulation' else 'OBD'}")
        if self.recording and self.logsource==source:
            if len(self.log)>=20000:self.recording=False;self.rec_btn.config(text="Record")
            else:self.log.append({"stamp":stamp,"source":source,**data,"map_raw":(raw or {}).get("map","")})
            self.log_count.config(text=f"{len(self.log):,} samples")
    def draw_plot(self):
        c=self.plot;c.delete("all");w=c.winfo_width();h=c.winfo_height()
        if w<20 or h<20:return
        left=33;right=w-8;top=9;bottom=h-18
        for i in range(5):
            y=top+(bottom-top)*i/4;c.create_line(left,y,right,y,fill=LINE);c.create_text(left-4,y,text=str(100-i*25),anchor="e",fill=MUTED,font=(MONO,8))
            x=left+(right-left)*i/4;c.create_line(x,top,x,bottom,fill=LINE)
        n=len(self.history)
        for key,_,scale,color in SERIES:
            points=[]
            for i,d in enumerate(self.history):
                v=d.get(key)
                if not isinstance(v,(int,float)):
                    if len(points)>=4:c.create_line(*points,fill=color,width=2)
                    points=[];continue
                x=left+(180-n+i)*(right-left)/179;y=bottom-max(0,min(1,v/scale))*(bottom-top)
                points.extend((x,y))
            if len(points)>=4:c.create_line(*points,fill=color,width=2)
        c.create_text(right,bottom+10,text="Now",anchor="e",fill=MUTED,font=(MONO,8))
    def tick(self):
        if self.closing:return
        if self.mode=="demo":
            t=time.monotonic()-self.starttime
            if time.monotonic()-self.lastsample>=.18:
                a=(1+math.sin(t*.34-1.2))/2;b=(1+math.sin(t*.34-1.5))/2
                self.add_sample({"rpm":round(800+a*5800),"map":30+b*75,"tps":4+a*75,"ign":10+20*a,
                  "stft":1.4+2.8*math.sin(t),"ltft":1.2,"ect":86,"iat":31,"maf":3.5+a*84,
                  "load":18+b*80,"speed":0,"loop":"OPEN" if a>.75 else "CLOSED"},
                  datetime.now(timezone.utc).isoformat(),"simulation")
            self.status.config(text="SIMULATION",fg=ACCENT);self.message.config(text="Demo signals — no ECU attached")
        elif self.mode=="hardware":
            s=self.session.snapshot()
            if s["phase"]!=self.phase:
                self.phase=s["phase"];self.refresh_controls()
            self.status.config(text=s["phase"].upper()+" / READ ONLY",fg=TEAL if s["phase"]=="live" else MUTED)
            self.message.config(text=s["message"])
            if s["phase"]=="live" and s["seq"]!=self.lastseq and s["time"]:
                self.lastseq=s["seq"];self.add_sample(s["data"],s["time"],"ecu_obd",s["raw"])
            elif s["phase"]!="live" or time.monotonic()-self.lastsample>3.5:self.update_metrics({})
            if s["phase"]!="live":self.recording=False;self.rec_btn.config(text="Record")
        else:self.status.config(text="OFFLINE",fg=MUTED);self.message.config(text="Reference BIN / no connection")
        self.root.after(100,self.tick)
    def record(self):
        if self.recording:self.recording=False;self.rec_btn.config(text="Record");return
        if self.mode!="demo" and self.phase!="live":return
        if self.log and not messagebox.askyesno("Recording","Replace current log?",parent=self.root):return
        self.log=[];self.recording=True;self.logsource="simulation" if self.mode=="demo" else "ecu_obd"
        self.rec_btn.config(text="Stop recording");self.log_count.config(text="0 samples")
    def export_csv(self,initial,rows):
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension=".csv",initialfile=initial,filetypes=[("CSV","*.csv")])
        if path:
            try:
                with open(path,"w",encoding="utf-8-sig",newline="") as f:csv.writer(f).writerows(rows)
            except OSError as e:messagebox.showerror("Export",str(e),parent=self.root)
    def export_map(self):
        m=self.ws.active
        if not m:return
        hdr=["sample_kPa_abs",*RPM] if self.ws.sha is None else ["row",*range(1,21)]
        rows=[hdr]+[[LOAD[r] if self.ws.sha is None else r+1,*m.cells[r*20:(r+1)*20]] for r in range(10)]
        self.export_csv("AlonePerfs_"+m.id+".csv",rows)
    def export_log(self):
        if not self.log:messagebox.showinfo("Log","No recorded samples.",parent=self.root);return
        keys=["stamp","source","rpm","map","map_raw","tps","ign","stft","ltft","ect","iat","maf","speed","load","loop"]
        self.export_csv("AlonePerfs_"+self.logsource+"_log.csv",[keys]+[[r.get(k,"") for k in keys] for r in self.log])
    def export_audit(self):
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension=".json",initialfile="AlonePerfs_edit_audit.json",filetypes=[("JSON","*.json")])
        if path:
            try:Path(path).write_text(json.dumps({"sourceHash":self.ws.sha,"note":"Offline simulation edits only; not ECU write data","changes":self.ws.changes()},indent=2),encoding="utf-8")
            except OSError as e:messagebox.showerror("Audit",str(e),parent=self.root)
    def open_bench(self):
        if self.bench or self.phase in ("live","connecting","stopping"):return
        self.bench=BenchWindow(self);self.refresh_controls()
    def close(self):
        if self.bench:
            if self.bench.running:messagebox.showinfo("Busy","Wait for the read-only probe to close.",parent=self.root);return
            self.bench.close()
        self.closing=True;self.session.disconnect();deadline=time.monotonic()+5
        def wait():
            if self.session.worker and self.session.worker.is_alive() and time.monotonic()<deadline:self.root.after(50,wait)
            else:self.root.destroy()
        wait()

class BenchWindow:
    def __init__(self,app):
        self.app=app;self.running=False;self.profile=None;self.sha=None;self.samples=[];self.q=queue.Queue()
        self.win=tk.Toplevel(app.root);self.win.title("RNA / RB7 — RAM Bench Probe (READ ONLY)");self.win.geometry("680x490")
        self.win.configure(bg=BG);self.win.transient(app.root);self.win.update_idletasks();self.win.grab_set();self.win.protocol("WM_DELETE_WINDOW",self.close)
        label(self.win,"RAM BENCH PROBE",17,ACCENT,BG).pack(anchor="w",padx=18,pady=(16,4))
        label(self.win,"Isolated bench only. No engine or actuators connected. No RAM writes.",10,MUTED,BG,wraplength=620,justify="left").pack(anchor="w",padx=18)
        row=frame(self.win,BG);row.pack(fill="x",padx=18,pady=12)
        self.choose_btn=button(row,"Select original BIN",self.choose);self.choose_btn.pack(side="left")
        self.probe_btn=button(row,"Read sample",self.sample,True);self.probe_btn.pack(side="left",padx=5)
        self.save_btn=button(row,"Save JSON",self.save);self.save_btn.pack(side="left",padx=5)
        self.desc=label(self.win,"No profile selected",10,FG,BG);self.desc.pack(anchor="w",padx=18)
        self.out=tk.Text(self.win,bg=PANEL,fg=FG,font=(MONO,10),relief="flat",wrap="word",height=14)
        self.out.pack(fill="both",expand=True,padx=18,pady=8);self.out.config(state="disabled")
        self.state()
    def state(self):
        self.choose_btn.config(state="disabled" if self.running else "normal")
        self.probe_btn.config(state="normal" if self.profile and not self.running and (not self.samples or len(self.samples)==1 and self.samples[0]["status"]=="SCALAR_BASELINE_MATCH_ONLY") else "disabled")
        self.save_btn.config(state="normal" if self.samples and not self.running else "disabled")
    def choose(self):
        p=filedialog.askopenfilename(parent=self.win,filetypes=[("Original BIN","*.bin")])
        if not p:return
        try:self.sha=validate_bin(p);self.profile=PROFILE_NAMES[self.sha];self.samples=[]
        except (ValueError,OSError) as e:
            self.profile=None;self.sha=None;self.samples=[];self.desc.config(text="No valid profile selected");self.state();messagebox.showerror("BIN rejected",str(e),parent=self.win);return
        self.desc.config(text=f"Exact reference: {self.profile} — verify installed calibration independently")
        self.show("Ready for isolated bench. Verify the ECU identity via authorized identification tool.");self.state()
    def show(self,text):
        self.out.config(state="normal");self.out.delete("1.0","end");self.out.insert("1.0",text);self.out.config(state="disabled")
    def sample(self):
        if not self.profile or self.running:return
        msg=("Confirm isolated current-limited bench, no engine/actuators, RPM=0, HDS/WinOLS/other J2534 tools closed.\n"
             f"Verify installed calibration is {self.profile} independently.\nPerform a read-only probe?")
        if self.samples:msg+="\nSecond sample: change only MAP sensor input pressure and wait until stable."
        if not messagebox.askyesno("Bench confirmation",msg,parent=self.win):return
        self.running=True;self.state();self.show("Reading fixed scalar RAM candidates...")
        profile=self.profile
        def work():
            port=None
            try:port=BenchPort(profile);result=capture(port,profile);result["driver"]=port.path
            except Exception as e:result={"profile":profile,"status":"STOP_ERROR","error":str(e),"signals":[]}
            finally:
                if port:
                    try:port.close()
                    except Exception as e:result["close_error"]=str(e);result["status"]="STOP_ERROR"
            self.q.put(result)
        threading.Thread(target=work,daemon=True).start();self.win.after(100,self.poll)
    def poll(self):
        try:r=self.q.get_nowait()
        except queue.Empty:self.win.after(100,self.poll);return
        self.samples.append(r);self.running=False;self.desc.config(text=f"{self.profile} · {classify(self.samples)}")
        self.show(json.dumps(self.samples,indent=2));self.state()
    def save(self):
        p=filedialog.asksaveasfilename(parent=self.win,defaultextension=".json",
            initialfile=f"AlonePerfs_{self.profile}_RAM_{datetime.now():%Y%m%d_%H%M%S}.json",filetypes=[("JSON","*.json")])
        if not p:return
        report={"profile":self.profile,"reference_sha256":self.sha,"reference_file_only":True,
            "ecu_identity_verified":False,"ram_map_verified":False,"scope":"Read-only; no session change, unlock, write or flash",
            "time_utc":datetime.now(timezone.utc).isoformat(),"samples":self.samples,"result":classify(self.samples)}
        try:Path(p).write_text(json.dumps(report,indent=2),encoding="utf-8")
        except OSError as e:messagebox.showerror("Report",str(e),parent=self.win)
    def close(self):
        if self.running:return
        self.win.grab_release();self.win.destroy();self.app.bench=None;self.app.refresh_controls()

def main():
    p=argparse.ArgumentParser();p.add_argument("--bench-probe",action="store_true")
    p.add_argument("--self-test",type=Path,help="GUI simulation smoke test report path; never contacts ECU")
    args=p.parse_args();root=tk.Tk();app=Desktop(root,simulation=not args.bench_probe)
    if args.self_test:
        result={"native_window":False,"hardware_contacted":False}
        try:
            root.update_idletasks();root.update();result["native_window"]=bool(root.winfo_exists() and root.winfo_viewable())
            assert result["native_window"] and app.canvas.winfo_width()>100
            app.ws.select(1,2,2,3);app.edit("plus");assert len(app.ws.changes())==4
            app.edit("undo");assert not app.ws.changes()
            app.set_view("3D");root.update();assert len(app.canvas.find_all())>100
            app.set_view("2D");app.add_sample({"rpm":1000,"map":40,"tps":10},"test","simulation")
            assert app.metric["rpm"].cget("text")=="1000"
            app.open_bench();root.update();assert app.bench and not app.bench.running;app.bench.close()
            result.update(pass_=True, map_count=len(app.ws.maps), canvas_items=len(app.canvas.find_all()))
        except Exception as e:result.update(pass_=False,error=str(e))
        finally:
            args.self_test.write_text(json.dumps(result),encoding="utf-8");root.destroy()
        return 0 if result.get("pass_") else 1
    if args.bench_probe:root.after(100,app.open_bench)
    root.mainloop();return 0

if __name__=="__main__":raise SystemExit(main())
