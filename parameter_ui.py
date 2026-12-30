"""Native CAN catalog / live inventory. Reference profiles require explicit opt-in."""
import studio_colors as theme_ui
from font_style import font_spec, table_spec
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
import json
from pathlib import Path
from display_config import METRIC_BY_KEY
from honda_channels import validate_profile
from tuning_channels import GROUPS, TUNING_KEYS, SOURCES, SEARCH_NAMES, EXTRA, source_hint, display_sample
import time,csv
from can_parameters import STANDARD,HONDA,ALL_FIELDS,PROFILES,profile_list
from display_editor import Designer
from modern_ui import ChannelSwitch
from honda_scan import HONDA_PATHS,PATH_LABELS,description
from scan_ui import PathPicker,ask_dark,bind_f3,PHASE_TITLE
import passthru

class CanParameterWindow(Designer):
    def __init__(self,app):
        super().__init__(app,"Honda Auto Scan","1080x700")
        self.win.minsize(880,560);self.win.protocol("WM_DELETE_WINDOW",self.close)
        top=self.frame(self.win);top.pack(fill="x",padx=12,pady=12)
        self.label(top,"HONDA   /   AUTO SCAN",19).pack(side="left",padx=(4,12))
        try:
            family=passthru.resolve().family
            driver="SM2 USB driver" if family=="sm2" else "Openport driver"
        except OSError:driver="No J2534 driver"
        self.label(top,driver,10,self.muted).pack(side="left")
        self.action=self.btn(top,"Auto Scan",self.scan,True);self.action.pack(side="right",padx=6)
        self.picker=PathPicker(top,app.transport)
        self.picker.pack(side="right",padx=6)
        self.label(top,"CAN address",10,self.muted).pack(side="right")
        self.scan_status=self.label(self.win,"",11,self.teal)
        self.scan_status.pack(fill="x",padx=16,pady=(0,8))
        routes=self.frame(self.win);routes.pack(fill="x",padx=12,pady=(0,6))
        self.probe_labels={}
        for col,(key,(tx,rx,gear,_)) in enumerate(HONDA_PATHS.items()):
            box=tk.Frame(routes,bg=self.card)
            box.grid(row=0,column=col,sticky="ew",padx=4,pady=4)
            routes.columnconfigure(col,weight=1,uniform="path")
            self.label(box,gear,15,self.teal).pack(side="left",padx=(11,9),pady=10)
            self.label(box,f"TX    {tx:08X}\nRX    {rx:08X}",10,self.fg).pack(side="left",pady=6)
            self.probe_labels[key]=self.label(box,"Ready",10,self.muted)
            self.probe_labels[key].pack(side="right",padx=10)
        controls=self.frame(self.win);controls.pack(fill="x",padx=12,pady=(0,7))
        palette=(self.bg,self.panel,self.card,self.line,self.fg,self.muted,self.accent,self.teal,self.red)
        self.controls=controls
        self.aux={p:tk.BooleanVar(value=p in app.prefs["honda_profiles"]) for p in ("at_da1d","fuel_da60")}
        self.auto_ref=tk.BooleanVar(value=app.prefs.get("engine_ref_auto",False))
        self.j040_auto=tk.BooleanVar(value=app.prefs.get("j040_auto",True))
        entries=[("J040 Auto","RNA-J040 on DA10",self.j040_auto),
                 ("Engine REF","Match detected address",self.auto_ref),
                 (PROFILES["at_da1d"],"Manual AT route only",self.aux["at_da1d"]),
                 (PROFILES["fuel_da60"],"29-bit only",self.aux["fuel_da60"])]
        for col,(title,hint,v) in enumerate(entries):
            card=ChannelSwitch(controls,v,title,hint,self.teal,palette,self.face)
            card.grid(row=0,column=col,sticky="ew",padx=4,pady=4)
            controls.columnconfigure(col,weight=1,uniform="ref")
        self.save_btn=self.btn(controls,"Save REF",self.save)
        self.save_btn.grid(row=0,column=len(entries),padx=6)
        bar=self.frame(self.win);bar.pack(fill="x",padx=12,pady=(0,6))
        self.search=tk.StringVar();self.mode=tk.StringVar(value="Received" if app.phase=="live" else "Tuning")
        self.label(bar,"Search",10,self.muted).pack(side="left",padx=(0,6));self.entry(bar,self.search).pack(side="left",fill="x",expand=True,ipady=6,padx=(0,6))
        ttk.Combobox(bar,values=(*GROUPS,"Received","All signals","OBD2 PIDs","Honda REF","Diagnostics"),textvariable=self.mode,state="readonly",width=19).pack(side="left",padx=4)
        self.summary=self.label(bar,"",10,self.teal);self.summary.pack(side="right",padx=8)
        bottom=self.frame(self.win);bottom.pack(side="bottom",fill="x",padx=12,pady=10)
        self.btn(bottom,"Close",self.close,True).pack(side="right");self.btn(bottom,"Export inventory CSV",self.export).pack(side="right",padx=8)
        self.btn(bottom,"Scan CSV",self.export_scan).pack(side="right",padx=4)
        self.advanced=self.btn(bottom,"Diagnostics",self.toggle_details)
        self.advanced.pack(side="left",padx=(0,7))
        self.profile_btn=self.btn(bottom,"Channel profile…",self.load_profile)
        self.note=self.label(bottom,"",10,self.muted)
        self.note.pack(side="left")
        self.bar=bar
        self.detail_open=None

        table=self.frame(self.win);table.pack(fill="both",expand=True,padx=12)
        style=ttk.Style(self.win);style.configure("CanCatalog.Treeview",background=self.card,fieldbackground=self.card,foreground=self.fg,rowheight=25,font=table_spec(9),borderwidth=0,relief="flat",lightcolor=self.panel,darkcolor=self.panel,bordercolor=self.panel);style.configure("CanCatalog.Treeview.Heading",background=self.panel,foreground=self.fg,font=font_spec(9),relief="flat",borderwidth=0,lightcolor=self.panel,darkcolor=self.panel,bordercolor=self.panel);style.map("CanCatalog.Treeview",background=[("selected",self.accent)],foreground=[("selected","#ffffff")])
        columns=("request","parameter","unit","value","hz","status","raw")
        self.tree=ttk.Treeview(table,columns=columns,show="headings",style="CanCatalog.Treeview",selectmode="browse")
        for col,title,width in zip(columns,("CAN request","Parameter","Unit","Value","Hz","Status","Response data (hex)"),(135,250,67,84,59,155,340)):
            self.tree.heading(col,text=title);self.tree.column(col,width=width,minwidth=45,stretch=col in ("parameter","raw"))
        self.tree.tag_configure("ref",foreground=theme_ui.PALE);self.tree.tag_configure("received",foreground=self.teal);self.tree.tag_configure("unknown",foreground=self.muted)
        ys=ttk.Scrollbar(table,orient="vertical",command=self.tree.yview,style="Vertical.Modern.TScrollbar");xs=ttk.Scrollbar(table,orient="horizontal",command=self.tree.xview,style="Horizontal.Modern.TScrollbar")
        self.tree.configure(yscrollcommand=ys.set,xscrollcommand=xs.set)
        xs.pack(side="bottom",fill="x");ys.pack(side="right",fill="y");self.tree.pack(fill="both",expand=True)
        self.rows=[];self.after_id=None;self.search.trace_add("write",lambda *a:self.refresh());self.mode.trace_add("write",lambda *a:self.refresh())
        bind_f3(self.win,self.scan)
        self.tick()
    def toggle_details(self):
        self.search.set("")
        self.mode.set("Tuning" if self.detail_open else "Diagnostics")

    def load_profile(self):
        session=self.app.session
        if session.snapshot()["phase"] in ("live","connecting","stopping"):return
        if session.channel_profile:
            if ask_dark(self.win,"Channel profile","Remove this session's local definition?","Remove","No ECU changes."):
                session.channel_profile=None
                self.refresh()
            return
        file=filedialog.askopenfilename(parent=self.win,title="Reviewed Honda channel definition",filetypes=[("Channel profile","*.json")])
        if not file:return
        try:
            path=Path(file)
            if path.stat().st_size>65536:raise ValueError("Definition is too large.")
            definition=json.loads(path.read_text(encoding="utf-8-sig"))
            validate_profile(definition)
        except (OSError,ValueError,TypeError,OverflowError,RecursionError) as exc:
            return self.warning(str(exc))
        prompt=f'{definition["software_id"]}  /  {definition["tx"]}  /  {len(definition["signals"])} signals'
        if ask_dark(self.win,"Use reviewed channel profile?",prompt,"Load for session","Uses enabled REF responses only. Verify units with HDS."):
            session.channel_profile=definition
            self.refresh()

    def scan(self):
        app=self.app
        if app.phase=="stopping":return
        if app.phase in ("live","connecting"):
            app.disconnect()
        else:
            app.connect()
            if app.phase=="connecting":
                self.mode.set("Received")
        self.refresh()
    def save(self):
        if self.app.phase in ("live","connecting","stopping"):return self.warning("Disconnect before changing reference profiles.")
        selected=[p for p,v in self.aux.items() if v.get()]
        if (selected or self.auto_ref.get() or self.j040_auto.get()) and not ask_dark(self.win,"Save reference channels?",
                "Only use these read-only channels for stationary bench comparison. Verify values against HDS. J040 Auto reads 2610 / 2611 / 2612 on RNA-J040 at DA10.",
                "Save REF","DA1D requires manual selection of the AT address."):return
        self.app.prefs["j040_auto"]=self.j040_auto.get()
        self.app.prefs["engine_ref_auto"]=self.auto_ref.get()
        self.app.prefs["honda_profiles"]=profile_list(selected)
        self.app.save_display_preferences()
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
        phase=s["phase"]
        busy=phase in ("connecting","live","stopping")
        self.action.config(text="Disconnect" if live else "Cancel scan" if phase=="connecting" else "Closing…" if phase=="stopping" else "Auto scan" if app.transport.get()=="auto" else "Connect")
        self.picker.config(state="disabled" if busy else "normal")
        for key,badge in self.probe_labels.items():
            replies=s.get("probes",{}).get(key)
            if replies is None:txt="Ready" if not busy else "—"
            else:txt=("Last  " if not busy else "")+("2 / 2" if len(replies)==2 else "1 / 2" if replies else "No reply")
            badge.config(text=txt,fg=self.teal if replies and len(replies)==2 else self.muted)
        if phase=="error":
            status="Error   /   "+s["message"]
        elif phase=="idle":
            status="Disconnect   /   Last session   ·   "+description(scan) if scan else "F3   /   Match by CAN response   ·   Check software separately   ·   Workshop address map"
        elif scan and live:
            cal="  ·  ID "+scan["software_id"] if scan.get("software_id") and scan.get("software") else ""
            status="ECU Connect   /   "+description(scan)+cal
        else:status=PHASE_TITLE[phase]+"   /   "+s["message"]
        self.scan_status.config(text=status,fg=self.red if s["phase"]=="error" or scan.get("mismatch") or scan.get("identity_error") else self.teal)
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
        # Preserve raw inventory exports and show one value per signal by default.
        for qid,info in inventory.items():
            for key in info["fields"]:
                if key not in EXTRA:continue
                _,title,unit,dp=METRIC_BY_KEY[key]
                value=values.get(key)
                entries.append((key,qid,title,unit,"—" if value is None else f"{value:.{dp}f}",
                                f"{rates[key]:.1f}" if key in rates else "—",
                                "Profile / received" if value is not None else "Profile / no value",info.get("raw",""),True))
        self.rows=entries
        term=self.search.get().lower().strip();mode=self.mode.get()
        raw=mode in ("OBD2 PIDs","Honda REF","Diagnostics","Honda core","Honda reference")
        if self.detail_open!=raw:
            self.detail_open=raw
            if raw:
                self.controls.pack(fill="x",padx=12,pady=(0,7),before=self.bar)
                self.profile_btn.pack(side="left",padx=(0,7),before=self.note)
            else:
                self.controls.pack_forget()
                self.profile_btn.pack_forget()
            self.advanced.config(text="Back to tuning" if raw else "Diagnostics")
            self.tree.configure(displaycolumns=("request","parameter","unit","value","hz","status","raw") if raw else ("parameter","value","unit","hz","status"))
            self.tree.column("parameter",width=250 if raw else 320,stretch=True)
            self.tree.column("status",width=155 if raw else 230,stretch=not raw)
        self.profile_btn.config(state="disabled" if busy else "normal",text="Remove profile" if app.session.channel_profile else "Channel profile…")
        profile=app.session.channel_profile
        note=s.get("channel_status","") if live else (profile["software_id"] if profile else "")
        self.note.configure(text=note or ("REF requires HDS comparison" if raw else "REF = verify with HDS   /   est. = calculated"))
        visible=[]
        if raw:
            for row in entries:
                if mode in ("Honda core","OBD2 PIDs") and row[-1] or mode in ("Honda reference","Honda REF") and not row[-1]:continue
                visible.append(row)
        else:
            signals=display_sample(values)
            by_key={row[0]:row for row in entries}
            keys=GROUPS[mode] if mode in GROUPS and not term else TUNING_KEYS
            for k in keys:
                value=signals.get(k)
                if mode=="Received" and value is None:continue
                _,name,unit,dp=METRIC_BY_KEY[k]
                candidates=[by_key[src] for src in (k,*SOURCES.get(k,())) if src in by_key]
                row=next((r for r in candidates if r[0] in values),None)
                if not row:row=next((r for r in candidates if r[1] in inventory),None)
                if not row and k not in SOURCES and candidates:row=candidates[0]
                display="—" if value is None else value if isinstance(value,str) else f"{value:.{dp}f}"
                source=source_hint(k)
                state=source
                if row and live:state=("REF" if row[-1] else "OBD2")+"  /  "+("Received" if value is not None else row[6])
                if live and not row and k in SOURCES and source=="Honda REF":state="Enable Engine REF"
                if live and s.get("channel_status","").startswith("J040 auto") and k in ("injector_pw","map_voltage","maf_voltage") and value is not None:
                    state="J040 REF  /  "+("nominal" if k=="injector_pw" else "estimated V")
                if k=="injector_duty_est":state="Calculated  /  1 pulse per 720°"
                visible.append((k,row[1] if row else "",name,unit,display,row[5] if row else "—",state,"",bool(row and row[-1])))
        if term:visible=[row for row in visible if all(t in " ".join((*row[:6],SEARCH_NAMES.get(row[0],""))).lower() for t in term.split())]
        desired=[r[0] for r in visible]
        if list(self.tree.get_children())!=desired:
            existing=self.tree.get_children();self.tree.delete(*existing)
            for k,*_ in visible:self.tree.insert("","end",iid=k)
        for k,req,name,unit,value,hz,status,raw,ref in visible:
            v=(req,name,unit,value,hz,status,raw)
            tag="ref" if ref else "received" if value!="—" else "unknown"
            if tuple(self.tree.item(k,"values"))!=tuple(map(str,v)):self.tree.item(k,values=v,tags=(tag,))
        self.summary.config(text=f"{sum(v!='—' for _,_,_,_,v,*_ in visible)} live / {len(visible)} shown")
        self.save_btn.config(state="disabled" if app.phase in ("live","connecting","stopping") else "normal")
    def export_scan(self):
        s=self.app.session.snapshot()
        if not s.get("probes"):return self.warning("No scan results to export.")
        result=s.get("scan",{})
        rows=[["path","rpm_reply_1_hex","rpm_reply_2_hex","active_rx","gear_by_address","calid","software_hint","mismatch",
               "application_id_f181","id_source","id_error"]]
        for key,samples in s["probes"].items():
            active=key==result.get("route")
            row=[PATH_LABELS[key],*(list(samples)+["",""])[:2]]
            details=[result["rx"],result["gear"]," | ".join(result["calids"]),result["hint"],result["mismatch"]] if active else [""]*5
            details.extend(result.get(k,"") if active else "" for k in ("application_id","identity_source","identity_error"))
            rows.append(row+details)
        self.app.export_csv("DidisTuningSuite_Honda_scan.csv",rows)
    def export(self):
        rows=[["key","request","name","unit","value","measured_hz","status","payload_hex","honda_reference"]]+[list(r) for r in self.rows]
        self.app.export_csv("DidisTuningSuite_CAN_inventory.csv",rows)
