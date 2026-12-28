"""Native CAN catalog / live inventory. Reference profiles require explicit opt-in."""
from font_style import font_spec, table_spec
import tkinter as tk
from tkinter import ttk,messagebox
import time,csv
from can_parameters import STANDARD,HONDA,ALL_FIELDS,PROFILES,profile_list
from display_editor import Designer
from modern_ui import ChannelSwitch
from honda_scan import GEARS,description,identify
from j2534 import driver_path

class CanParameterWindow(Designer):
    def __init__(self,app):
        super().__init__(app,"Honda Auto Scan","1080x700")
        self.win.minsize(880,560);self.win.protocol("WM_DELETE_WINDOW",self.close)
        top=self.frame(self.win);top.pack(fill="x",padx=12,pady=12)
        self.label(top,"HONDA   /   AUTO SCAN",19).pack(side="left",padx=(4,12))
        try:driver_path();driver="Openport driver found"
        except OSError:driver="Openport driver unavailable"
        self.label(top,driver,10,self.muted).pack(side="left")
        self.action=self.btn(top,"Auto Scan",self.scan,True);self.action.pack(side="right",padx=6)
        current_scan=app.session.snapshot().get("scan") or {}
        current=current_scan.get("selected","Auto") if app.phase=="live" else app.gear_override
        self.gear=tk.StringVar(value=current)
        self.gearbox=ttk.Combobox(top,values=GEARS,textvariable=self.gear,state="readonly",width=8)
        self.gearbox.pack(side="right",padx=6)
        self.gearbox.bind("<<ComboboxSelected>>",self.set_gear)
        self.label(top,"Gearbox",10,self.muted).pack(side="right")
        self.scan_status=self.label(self.win,"",11,self.teal)
        self.scan_status.pack(fill="x",padx=16,pady=(0,8))
        controls=self.frame(self.win);controls.pack(fill="x",padx=12,pady=(0,7))
        self.label(controls,"Honda engine reference",10).grid(row=0,column=0,sticky="w",padx=6,pady=4)
        engines={"Off — Honda core only":None,**{PROFILES[p]:p for p in ("fd_da11","da10","da0e")}}
        self.engines=engines
        current=next((n for n,p in engines.items() if p in app.prefs["honda_profiles"]),next(iter(engines)))
        self.engine=tk.StringVar(value=current)
        self.engine_box=ttk.Combobox(controls,values=list(engines),textvariable=self.engine,state="readonly",width=34);self.engine_box.grid(row=1,column=0,sticky="ew",padx=6,pady=4)
        palette=(self.bg,self.panel,self.card,self.line,self.fg,self.muted,self.accent,self.teal,self.red)
        self.aux={p:tk.BooleanVar(value=p in app.prefs["honda_profiles"]) for p in ("at_da1d","fuel_da60")}
        for col,(p,v) in enumerate(self.aux.items(),1):
            card=ChannelSwitch(controls,v,PROFILES[p],"Reference / opt-in",self.teal,palette,self.face)
            card.grid(row=0,column=col,rowspan=2,sticky="ew",padx=5,pady=4)
            controls.columnconfigure(col,weight=1)
        self.save_btn=self.btn(controls,"Save profiles",self.save,True);self.save_btn.grid(row=1,column=3,padx=6)
        self.label(controls,"29-bit references need HDS validation. Engine selection pins the Auto route. DA1D requires manual AT on each connection.",9,self.muted).grid(row=2,column=0,columnspan=4,sticky="w",padx=6,pady=(4,8))
        bar=self.frame(self.win);bar.pack(fill="x",padx=12,pady=(0,6))
        self.search=tk.StringVar();self.mode=tk.StringVar(value="Received" if app.phase=="live" else "Honda core")
        self.label(bar,"Search",9,self.muted).pack(side="left",padx=(0,6));self.entry(bar,self.search).pack(side="left",fill="x",expand=True,ipady=6,padx=(0,6))
        ttk.Combobox(bar,values=("All","Received","Honda core","Honda reference"),textvariable=self.mode,state="readonly",width=19).pack(side="left",padx=4)
        self.summary=self.label(bar,"",10,self.teal);self.summary.pack(side="right",padx=8)
        bottom=self.frame(self.win);bottom.pack(side="bottom",fill="x",padx=12,pady=10)
        self.btn(bottom,"Close",self.close,True).pack(side="right");self.btn(bottom,"Export inventory CSV",self.export).pack(side="right",padx=8)
        self.label(bottom,"— = no current data. Honda REF requires independent HDS comparison.",9,self.muted).pack(side="left")
        table=self.frame(self.win);table.pack(fill="both",expand=True,padx=12)
        style=ttk.Style(self.win);style.configure("CanCatalog.Treeview",background=self.card,fieldbackground=self.card,foreground=self.fg,rowheight=25,font=table_spec(9),borderwidth=0,relief="flat",lightcolor=self.panel,darkcolor=self.panel,bordercolor=self.panel);style.configure("CanCatalog.Treeview.Heading",background=self.panel,foreground=self.fg,font=font_spec(9),relief="flat",borderwidth=0,lightcolor=self.panel,darkcolor=self.panel,bordercolor=self.panel);style.map("CanCatalog.Treeview",background=[("selected",self.accent)],foreground=[("selected","#ffffff")])
        columns=("request","parameter","unit","value","hz","status","raw")
        self.tree=ttk.Treeview(table,columns=columns,show="headings",style="CanCatalog.Treeview",selectmode="browse")
        for col,title,width in zip(columns,("CAN request","Parameter","Unit","Value","Hz","Status","Response data (hex)"),(135,250,67,84,59,155,340)):
            self.tree.heading(col,text=title);self.tree.column(col,width=width,minwidth=45,stretch=col in ("parameter","raw"))
        self.tree.tag_configure("ref",foreground="#d8be95");self.tree.tag_configure("received",foreground=self.teal);self.tree.tag_configure("unknown",foreground=self.muted)
        ys=ttk.Scrollbar(table,orient="vertical",command=self.tree.yview,style="Vertical.Modern.TScrollbar");xs=ttk.Scrollbar(table,orient="horizontal",command=self.tree.xview,style="Horizontal.Modern.TScrollbar")
        self.tree.configure(yscrollcommand=ys.set,xscrollcommand=xs.set)
        xs.pack(side="bottom",fill="x");ys.pack(side="right",fill="y");self.tree.pack(fill="both",expand=True)
        self.rows=[];self.after_id=None;self.search.trace_add("write",lambda *a:self.refresh());self.mode.trace_add("write",lambda *a:self.refresh())
        self.win.bind("<F3>", lambda e:self.scan())
        self.tick()
    def set_gear(self,event=None):
        app=self.app
        if app.phase=="live":
            scan=app.session.snapshot().get("scan")
            if not scan:return
            if "at_da1d" in app.session.snapshot()["profiles"] and self.gear.get()!="AT":
                self.gear.set("AT")
                return self.warning("Disconnect before changing the active AT reference.")
            updated=identify(scan["route"],scan["calids"],self.gear.get())
            app.session.update(scan=updated,message=description(updated))
        elif app.phase not in ("connecting","stopping"):
            app.gear_override=self.gear.get()
        self.refresh()
    def scan(self):
        app=self.app
        if app.phase=="stopping":return
        if app.phase in ("live","connecting"):
            app.disconnect()
        else:
            app.transport.set("auto")
            app.connect()
            if app.phase=="connecting":
                self.gear.set("Auto")
                self.mode.set("Received")
        self.refresh()
    def save(self):
        if self.app.phase in ("live","connecting","stopping"):return self.warning("Disconnect before changing reference profiles.")
        selected=[p for p,v in self.aux.items() if v.get()]
        engine=self.engines.get(self.engine.get())
        if engine:selected.insert(0,engine)
        if "at_da1d" in selected and self.gear.get()!="AT":
            return self.warning("Select AT manually to enable the DA1D reference.")
        if selected and not messagebox.askyesno("Honda reference","These DID layouts are not verified for the selected ECU. Enable read-only candidate requests for stationary bench comparison?\nRequires a 29-bit CAN connection.",parent=self.win):return
        self.app.prefs["honda_profiles"]=profile_list(selected)
        self.app.save_display_preferences()
        if selected:self.app.transport.set("auto")
        self.refresh()
    def tick(self):
        if not self.win.winfo_exists():return
        self.refresh();self.after_id=self.win.after(500,self.tick)
    def close(self):
        if self.after_id is not None:
            try:self.win.after_cancel(self.after_id)
            except tk.TclError:pass
        self.win.destroy()
    def refresh(self):
        app=self.app;s=app.session.snapshot();live=app.mode=="hardware" and s["phase"]=="live"
        scan=s.get("scan",{})
        self.action.config(text="Disconnect" if live else "Cancel scan" if s["phase"]=="connecting" else "Closing…" if s["phase"]=="stopping" else "Auto Scan")
        self.gearbox.config(state="disabled" if s["phase"] in ("connecting","stopping") else "readonly")
        if live and scan:self.gear.set(scan["selected"])
        elif s["phase"] in ("idle","error"):self.gear.set(app.gear_override)
        if scan:
            cal="  ·  ID "+", ".join(scan["calids"][:2]) if scan["software"] else ""
            status=("" if live else "Last session  ·  ")+description(scan)+cal
        elif s["phase"]=="idle":
            status="F3   /   Detect ECM   ·   Read CALID   ·   Match supported channels   ·   Gearbox unconfirmed"
        else:status=s["message"]
        self.scan_status.config(text=status,fg=self.red if s["phase"]=="error" or scan.get("mismatch") else self.teal)
        inventory=s.get("inventory",{}) if app.mode=="hardware" else {}
        values=s.get("data",{}) if live else {};rates=s.get("rates",{}) if live else {}
        rawq={q.id:q for q in STANDARD.values()}
        rawq.update({q.id:q for group in HONDA.values() for q in group})
        entries=[]
        for qid,q in rawq.items():
            info=inventory.get(qid,{})
            for f in q.fields:
                val=values.get(f.key);status=info.get("status","Reference / not enabled" if q.service==0x22 else "Not discovered")
                if not live and info:status="Last session / "+status
                if status in ("Received","Reference / received") and live and val is None:status="No current value"
                disp="—" if val is None else val if isinstance(val,str) else f"{val:.{f.dp}f}"
                entries.append((f.key,qid,f.label,f.unit,disp,f"{rates.get(f.key,0):.1f}" if f.key in rates else "—",status,info.get("raw",""),q.service==0x22))
        self.rows=entries
        term=self.search.get().lower().strip();mode=self.mode.get()
        visible=[]
        for row in entries:
            key,req,name,unit,value,hz,status,raw,ref=row
            if mode=="Received" and value=="—" and not raw:continue
            if mode=="Honda core" and ref or mode=="Honda reference" and not ref:continue
            if term and not all(x in " ".join(map(str,row)).lower() for x in term.split()):continue
            visible.append(row)
        desired=[r[0] for r in visible]
        if list(self.tree.get_children())!=desired:
            existing=self.tree.get_children();self.tree.delete(*existing)
            for k,*_ in visible:self.tree.insert("","end",iid=k)
        for k,req,name,unit,value,hz,status,raw,ref in visible:
            v=(req,name,unit,value,hz,status,raw)
            tag="ref" if ref else "received" if value!="—" else "unknown"
            if tuple(self.tree.item(k,"values"))!=tuple(map(str,v)):self.tree.item(k,values=v,tags=(tag,))
        self.summary.config(text=f"{sum(v!='—' for _,_,_,_,v,*_ in entries)} live / {len(entries)} catalog")
        self.save_btn.config(state="disabled" if app.phase in ("live","connecting","stopping") else "normal")
    def export(self):
        rows=[["key","request","name","unit","value","measured_hz","status","payload_hex","honda_reference"]]+[list(r) for r in self.rows]
        self.app.export_csv("DidisTuningSuite_CAN_inventory.csv",rows)
