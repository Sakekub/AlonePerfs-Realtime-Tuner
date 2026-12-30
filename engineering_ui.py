"""Native embedded engineering workbench for DidisTuningSuite, entirely offline."""
import studio_colors as theme_ui
from font_style import font_spec, table_spec
from build_info import PRODUCT_NAME
import csv, math, sys, tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from pathlib import Path
from engineering_model import analyze,export_grid,map_compare,smooth,merge_logs,export_log,CanField,decode_can_csv,num,afr_to_lambda,suggested_demo_cells
from project_vault import Vault,KINDS
from log_model import LogData,CHANNELS
import appearance

class EngineeringStudio:
    PAGES=("Mixture / Knock","Map compare","Devices / Dyno","Projects","ECU readiness")
    def __init__(self,app,vault_root=None):
        self.app=app;self.d=sys.modules[type(app).__module__];d=self.d
        self.base=None;self.external=None;self.result=None;self.demo=False;self.suggestions=False
        self.vault_root=Path(vault_root) if vault_root else appearance.user_data_dir()/"workshop"
        self.root=d.frame(app.body,d.BG);self.root.place(relx=0,rely=0,relwidth=1,relheight=1);self.root.lift()
        mast=tk.Frame(self.root,bg=theme_ui.PANEL);mast.pack(fill="x")
        left=tk.Frame(mast,bg=theme_ui.PANEL);left.pack(side="left",padx=18,pady=10)
        d.label(left,"ENGINEERING STUDIO",17,theme_ui.WHITE,theme_ui.PANEL).pack(anchor="w")
        d.label(left,PRODUCT_NAME+"   /   TRACK WORKBENCH",9,theme_ui.MUTED,theme_ui.PANEL).pack(anchor="w",pady=(3,0))
        d.button(mast,"‹  Back to tune",self.close).pack(side="right",padx=14)
        d.label(mast,"OFFLINE ANALYSIS  ·  ECU WRITE LOCKED",9,theme_ui.PALE,theme_ui.PANEL).pack(side="right",padx=10)
        tabs=d.frame(self.root,d.BG);tabs.pack(fill="x",padx=12,pady=(8,6));self.tab_buttons={}
        for k in self.PAGES:
            b=d.button(tabs,k,lambda k=k:self.show(k));b.pack(side="left",padx=3);self.tab_buttons[k]=b
        self.body=d.frame(self.root,d.BG);self.body.pack(fill="both",expand=True,padx=14,pady=(0,8))
        self.status=d.label(self.root,"Import recorded data or load the explicit simulation demo.",10,d.MUTED,d.BG,anchor="w")
        self.status.pack(fill="x",padx=16,pady=(0,8))
        self.page=None;self.show(self.PAGES[0]);self.root.grab_set()
    def msg(self,s):self.status.config(text=str(s))
    def guard(self,fn):
        try:return fn()
        except (ValueError,OSError,ArithmeticError,RuntimeError) as e:
            self.msg("STOP · "+str(e));messagebox.showwarning("Engineering Studio",str(e),parent=self.app.root)
    def btn(self,p,text,fn,primary=False):
        return self.d.button(p,text,lambda:self.guard(fn),primary)
    def label(self,p,text,size=10,color=None,**kw):
        return self.d.label(p,text,size,color or self.d.FG,**kw)
    def panel(self,p,title):
        d=self.d;c=d.frame(p,highlightthickness=1,highlightbackground=d.LINE)
        self.label(c,title,13).pack(anchor="w",padx=12,pady=(9,6));return c
    def entry(self,parent,label,value,width=8):
        d=self.d;f=d.frame(parent);f.pack(side="left",padx=4)
        self.label(f,label,9,d.MUTED).pack(anchor="w")
        v=tk.StringVar(value=str(value));tk.Entry(f,textvariable=v,width=width,bg=d.CARD,fg=d.FG,insertbackground=d.FG,relief="flat").pack(ipady=5)
        return v
    def show(self,page):
        self.page=page
        for w in self.body.winfo_children():w.destroy()
        for key,b in self.tab_buttons.items():b.config(bg=self.d.ACCENT if key==page else self.d.CARD,fg="#ffffff" if key==page else self.d.FG)
        {"Mixture / Knock":self.mixture,"Map compare":self.compare,"Devices / Dyno":self.devices,"Projects":self.projects,"ECU readiness":self.ecu}[page]()
    def import_csv(self,external=False):
        p=filedialog.askopenfilename(parent=self.app.root,filetypes=[("Recorded CSV","*.csv")])
        if not p:return
        data=LogData.from_csv(p)
        if external:self.external=data
        else:self.base=data;self.result=None;self.demo=False
        self.msg(f"Imported {data.count:,} samples · {data.source}");self.show(self.page)
    def from_recording(self):
        if not self.app.log:raise ValueError("No recording; record first or import CSV")
        self.base=LogData.from_records(list(self.app.log));self.result=None;self.demo=False;self.show(self.page)
    def demo_log(self):
        # Intentionally synthetic; never save as measured or hardware-confirmed.
        self.base=LogData("Synthetic dyno run")
        for i in range(2400):
            t=i*.025;rpm=1100+6200*(i%600)/599;load=30+110*((i//600)/3)+5*math.sin(t)
            target=1.0-.12*(load-30)/110
            actual=target*(1+.035*math.sin(rpm/1000)+.02*math.cos(load/28))
            torque=155+48*math.sin((rpm-1000)/6500*math.pi)
            self.base.append({"source":"simulation","rpm":rpm,"map":load,"tps":35+load*.35,
                              "lambda":actual,"lambda_target":target,"knock":max(0,1.5*math.sin(t*.25)),
                              "fuel_pressure":400+5*math.cos(t),"oil_pressure":230+rpm*.04,"oil_temp":94,"egt":540+rpm*.035,
                              "ethanol":20,"torque_nm":torque,"power_kw":torque*rpm/9549.3},t)
        self.external=None;self.result=None;self.demo=True;self.show(self.page);self.msg("SIMULATION ONLY · synthetic sample data loaded")
    def sourcebar(self,p):
        row=self.d.frame(p,self.d.BG);row.pack(fill="x",pady=(0,8))
        for label,fn in (("Open log CSV",lambda:self.import_csv()),("Current recording",self.from_recording),("Load simulation",self.demo_log)):
            self.btn(row,label,fn,label=="Open log CSV").pack(side="left",padx=2)
        self.label(row,self.base.name+" · "+self.base.source+f" · {self.base.count:,} samples" if self.base else "No log selected",10,self.d.MUTED).pack(side="right",padx=5)
    def grid_canvas(self,parent):
        d=self.d;box=d.frame(parent);box.pack(fill="both",expand=True,padx=8,pady=(2,8))
        box.rowconfigure(0,weight=1);box.columnconfigure(0,weight=1)
        c=tk.Canvas(box,bg=d.PANEL,highlightthickness=0);c.grid(row=0,column=0,sticky="nsew")
        x=ttk.Scrollbar(box,orient="horizontal",command=c.xview);y=ttk.Scrollbar(box,orient="vertical",command=c.yview)
        x.grid(row=1,column=0,sticky="ew");y.grid(row=0,column=1,sticky="ns");c.config(xscrollcommand=x.set,yscrollcommand=y.set)
        return c
    def draw_grid(self,c,x,y,values,kind,hits=None):
        c.delete("all");w=max(50,min(95,(max(850,c.winfo_width())-75)//len(x)));h=35;left=65;top=45
        c.config(scrollregion=(0,0,left+len(x)*w+14,top+len(y)*h+15))
        c.create_text(left,12,text="RPM →",anchor="w",fill=self.d.MUTED,font=font_spec(9))
        for i,v in enumerate(x):c.create_text(left+(i+.5)*w,30,text=f"{v:g}",fill=self.d.MUTED,font=table_spec(9))
        for j,v in enumerate(y):
            c.create_text(left-8,top+(j+.5)*h,text=f"{v:g}",anchor="e",fill=self.d.MUTED,font=table_spec(9))
            for i in range(len(x)):
                k=j*len(x)+i;v=values[k];a=left+i*w;b=top+j*h
                if v is None:color=self.d.CARD;fg=self.d.MUTED;txt="—"
                elif kind=="hits":color="#c0e3d7" if v else self.d.CARD;fg="#163e3b" if v else self.d.MUTED;txt=f"{v:.0f}"
                elif kind=="knock":color="#ffc8a4" if v>0.2 else "#b9e5d5";fg="#273649";txt=f"{v:.2f}"
                else:color="#f2a790" if v>2 else "#9ac7ec" if v< -2 else "#c3e4d8";fg="#17373b";txt=f"{v:+.2f}"
                c.create_rectangle(a,b,a+w-1,b+h-1,fill=color,outline=self.d.PANEL)
                c.create_text(a+w/2,b+(12 if hits is not None else h/2),text=txt,fill=fg,font=table_spec(10))
                if hits is not None:c.create_text(a+w/2,b+25,text=f"n={hits[k]}",fill=fg,font=table_spec(8))
    def mixture(self):
        d=self.d;self.sourcebar(self.body)
        opts=d.frame(self.body,d.PANEL);opts.pack(fill="x",pady=(0,8),ipady=5)
        self.kind=tk.StringVar(value=self.result.kind if self.result else "mixture")
        ttk.Combobox(opts,textvariable=self.kind,values=("mixture","knock","hits"),width=10,state="readonly").pack(side="left",padx=8)
        self.hits=self.entry(opts,"Min hits",5,6);self.limit=self.entry(opts,"Max review %",5,7);self.tps=self.entry(opts,"Min TPS %",0,6);self.settle=self.entry(opts,"TPS settle s",0.2,7)
        self.axis_choice=tk.StringVar(value="Analysis grid");ttk.Combobox(opts,textvariable=self.axis_choice,values=("Analysis grid","Active map axes"),state="readonly",width=16).pack(side="left",padx=7)
        self.btn(opts,"Analyze",self.run_analysis,True).pack(side="left",padx=4);self.btn(opts,"Export CSV",self.export_analysis).pack(side="right",padx=7)
        review=d.frame(self.body,d.BG);review.pack(fill="x",pady=(0,5))
        self.btn(review,"Error / suggestion",self.toggle_suggestions).pack(side="left",padx=3)
        self.btn(review,"Apply review to demo fuel",self.apply_suggestions).pack(side="left",padx=3)
        field=self.panel(self.body,"Mixture / Knock heatmap");field.pack(fill="both",expand=True)
        self.summary=self.label(field,"No analysis. Import measured channels or use simulation.",10,d.MUTED,anchor="w");self.summary.pack(fill="x",padx=12)
        self.grid=self.grid_canvas(field);self.grid.bind("<Configure>",lambda e:self.paint_analysis())
        self.paint_analysis()
    def run_analysis(self):
        if not self.base:raise ValueError("Select a recorded log")
        if self.axis_choice.get()=="Active map axes":
            m=self.app.ws.active
            if not m:raise ValueError("Select a map first")
            x,y=m.x,m.y
        else:x=tuple(range(1000,8001,500));y=tuple(range(20,181,20))
        self.result=analyze(self.base,x,y,self.kind.get(),int(self.hits.get()),float(self.limit.get()),float(self.tps.get()),float(self.settle.get()))
        self.paint_analysis();self.msg(f"Analysis complete · {self.result.accepted:,} accepted / {self.result.skipped:,} skipped. Suggestions are review only.")
    def toggle_suggestions(self):
        self.suggestions=not self.suggestions;self.paint_analysis()
    def apply_suggestions(self):
        self.edit_guard()
        if not self.result:raise ValueError("Run mixture analysis first")
        m=self.app.ws.active;updates=suggested_demo_cells(self.result,m)
        if not updates:raise ValueError("No qualifying nonblank cells; do not fill unmeasured fuel")
        if not messagebox.askyesno("Demo Auto Tune",f"Apply bounded review suggestions to {len(updates)} existing DEMO fuel cells? No firmware or ECU write.",parent=self.app.root):return
        self.app.ws.apply_many({self.app.ws.index:updates},self.app.mode,self.app.phase);self.app.refresh_workspace();self.app.refresh_controls();self.msg("Demo changes applied — use Map compare / Undo to review.")
    def paint_analysis(self):
        r=self.result
        if not r:return
        v=[c["suggestion"] if r.kind=="mixture" and self.suggestions else c["median"] if r.kind!="hits" else c["hits"] for c in r.cells];hits=[c["hits"] for c in r.cells]
        self.summary.config(text=f"{r.source}  ·  {r.accepted:,} accepted  /  {r.skipped:,} skipped  ·  "+(("Bounded review correction %; unqualified cells blank. " if self.suggestions else "Lambda error %, positive = measured leaner than target. ")+"n = samples; review only." if r.kind=="mixture" else "Knock retard ° / sample coverage; no ignition changes proposed." if r.kind=="knock" else "Cells counted from valid recorded RPM/MAP"))
        self.draw_grid(self.grid,r.x,r.y,v,r.kind,hits if r.kind!="hits" else None)
    def export_analysis(self):
        if not self.result:raise ValueError("Analyze data first")
        p=filedialog.asksaveasfilename(parent=self.app.root,defaultextension=".csv",initialfile="Mixture_Review.csv")
        if p:export_grid(p,self.result);self.msg("Analysis exported; no map or ECU changes")
    def compare(self):
        d=self.d;m=self.app.ws.active
        if not m:self.label(self.body,"No active map").pack();return
        top=d.frame(self.body,d.BG);top.pack(fill="x",pady=(0,8))
        names=[m.name for m in self.app.ws.maps]
        self.map_choice=tk.StringVar(value=m.name);cmb=ttk.Combobox(top,textvariable=self.map_choice,values=names,state="readonly",width=30);cmb.pack(side="left",padx=3)
        cmb.bind("<<ComboboxSelected>>",lambda e:self.select_compare(names.index(self.map_choice.get())))
        self.btn(top,"Smooth selection",self.smooth_map).pack(side="left",padx=4);self.btn(top,"Multi-map edit",self.multi_map).pack(side="left",padx=4)
        self.btn(top,"Undo",self.undo_map).pack(side="left",padx=4);self.btn(top,"Export differences",self.export_diff).pack(side="right",padx=4)
        self.label(self.body,"Current – Original · native map units · changed values only. Map changes allowed in offline simulation only.",10,d.MUTED).pack(anchor="w",pady=(0,5))
        panel=self.panel(self.body,m.name+f"  |  {m.cols} × {m.rows}  |  {m.bits}");panel.pack(fill="both",expand=True)
        self.grid=self.grid_canvas(panel);paint=lambda:self.draw_grid(self.grid,m.x,m.y,map_compare(m),"delta")
        self.grid.bind("<Configure>",lambda e:paint());paint()
    def select_compare(self,index):
        self.app.choose_map_index(index);self.show("Map compare")
    def edit_guard(self):
        if self.app.mode!="demo" or not self.app.ws.editable(self.app.mode,self.app.phase):raise ValueError("Offline simulation edits only; real firmware write locked")
    def smooth_map(self):
        self.edit_guard();m=self.app.ws.active
        if not messagebox.askyesno("Smooth","Smooth existing nonblank cells in the current tune selection? Offline demo only.",parent=self.app.root):return
        changes=smooth(m,self.app.ws.selected(),.5);self.app.ws.apply_many({self.app.ws.index:changes},self.app.mode,self.app.phase)
        self.app.refresh_workspace();self.app.refresh_controls();self.show(self.page)
    def multi_map(self):
        self.edit_guard();m=self.app.ws.active
        compatible=[(i,o) for i,o in enumerate(self.app.ws.maps) if o.x==m.x and o.y==m.y and o.unit==m.unit and o.bits==m.bits]
        value=simpledialog.askfloat("Multi-map offline edit","Percent adjustment to existing selected nonblank cells across compatible maps:",parent=self.app.root,minvalue=-20,maxvalue=20)
        if value is None:return
        if not messagebox.askyesno("Confirm maps","Apply to current selection in:\n"+ "\n".join(o.name for _,o in compatible)+"\n\nOffline demo only; one undo transaction.",parent=self.app.root):return
        updates={}
        for i,o in compatible:
            updates[i]={k:o.cells[k]*(1+value/100) for k in self.app.ws.selected() if num(o.cells[k]) is not None and (not o.id.startswith("pw") or o.cells[k]>0)}
        self.app.ws.apply_many(updates,self.app.mode,self.app.phase)
        self.app.refresh_workspace();self.app.refresh_controls();self.show(self.page)
    def undo_map(self):
        self.edit_guard();self.app.ws.revert(self.app.mode,self.app.phase);self.app.refresh_workspace();self.app.refresh_controls();self.show(self.page)
    def export_diff(self):
        m=self.app.ws.active;p=filedialog.asksaveasfilename(parent=self.app.root,defaultextension=".csv",initialfile="Map_Differences.csv")
        if not p:return
        with Path(p).open("x",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f);w.writerow(["map","rpm","load","original","current","delta"])
            for i,v in enumerate(map_compare(m)):
                w.writerow([m.name,m.x[i%m.cols],m.y[i//m.cols],m.original[i],m.cells[i],v])
        self.msg("Map comparison exported")
    def devices(self):
        d=self.d;self.sourcebar(self.body)
        top=d.frame(self.body,d.BG);top.pack(fill="x",pady=(0,7))
        self.btn(top,"Import device CSV",lambda:self.import_csv(True),True).pack(side="left",padx=3)
        self.btn(top,"Decode CAN capture",self.can_dialog).pack(side="left",padx=3)
        self.btn(top,"AFR → λ",self.convert_afr).pack(side="left",padx=3)
        self.offset=self.entry(top,"Time offset s",0,8);self.tol=self.entry(top,"Tolerance s",.1,8)
        self.btn(top,"Align logs",self.align).pack(side="left",padx=4)
        self.btn(top,"Export combined CSV",self.export_combined).pack(side="right",padx=4)
        self.label(self.body,"External: "+(self.external.name+" · "+", ".join(self.external.columns) if self.external else "No capture selected")+"  |  CSV / passive capture only; no live device drivers.",10,d.MUTED).pack(fill="x",pady=(0,7))
        panel=self.panel(self.body,"Dyno / external channels · recorded values");panel.pack(fill="both",expand=True)
        data=self.external if self.external and any(k in self.external.columns for k in ("torque_nm","power_kw","power_hp")) else self.base
        boxes=d.frame(panel);boxes.pack(fill="x",padx=10,pady=(0,6))
        for k in ("lambda","fuel_pressure","oil_pressure","egt","ethanol","torque_nm","power_kw","power_hp"):
            if data and k in data.columns:
                v=[v for v in data.columns[k] if v is not None]
                if not v:continue
                tile=d.frame(boxes,d.CARD);tile.pack(side="left",fill="x",expand=True,padx=3)
                self.label(tile,CHANNELS[k].label,9,d.MUTED,bg=d.CARD).pack(pady=(7,2))
                self.label(tile,f"{max(v):.2f}  {CHANNELS[k].unit}",14,bg=d.CARD).pack(pady=(0,7))
        c=tk.Canvas(panel,bg=d.PANEL,highlightthickness=0);c.pack(fill="both",expand=True,padx=12,pady=(0,10))
        c.bind("<Configure>",lambda e:self.draw_dyno(c,data))
    def draw_dyno(self,c,data):
        c.delete("all");w,h=c.winfo_width(),c.winfo_height()
        if not data or not data.count or w<100 or h<100:return
        rpm=data.columns.get("dyno_rpm") or data.columns.get("rpm")
        channels=[k for k in ("torque_nm","power_kw","power_hp") if k in data.columns]
        if not rpm or not channels:
            c.create_text(w/2,h/2,text="Import RPM + measured dyno torque or power channels",fill=self.d.MUTED,font=font_spec(13));return
        valid=[v for v in rpm if v is not None]
        if not valid:return
        lo,hi=min(valid),max(valid)
        if hi==lo:hi=lo+1
        left,right=65,w-23;top,bottom=24,h-35;rowh=(bottom-top)/len(channels)
        for j,k in enumerate(channels):
            a=top+j*rowh;b=a+rowh-15;ys=data.columns[k];vs=[v for x,v in zip(rpm,ys) if x is not None and v is not None]
            if not vs:continue
            vlo=min(0,min(vs));vhi=max(vs);vhi=max(vlo+1,vhi)
            color=CHANNELS[k].color
            c.create_text(left,a-3,text=CHANNELS[k].label+" ("+CHANNELS[k].unit+")",fill=self.d.FG,anchor="sw",font=font_spec(10))
            for z in range(4):
                y=b-(b-a)*z/3;c.create_line(left,y,right,y,fill=self.d.LINE)
                c.create_text(left-5,y,text=f"{vlo+(vhi-vlo)*z/3:.0f}",fill=self.d.MUTED,anchor="e",font=font_spec(9))
            # Render no more than two points per horizontal pixel, preserving peaks.
            buckets={}
            for x,v in zip(rpm,ys):
                if x is None or v is None:continue
                pixel=int((x-lo)/(hi-lo)*(right-left))
                pair=buckets.setdefault(pixel,[(x,v),(x,v)])
                if v<pair[0][1]:pair[0]=(x,v)
                if v>pair[1][1]:pair[1]=(x,v)
            for x,v in (p for pair in buckets.values() for p in set(pair)):
                xx=left+(x-lo)/(hi-lo)*(right-left);yy=b-(v-vlo)/(vhi-vlo)*(b-a)
                c.create_oval(xx-1.3,yy-1.3,xx+1.3,yy+1.3,fill=color,outline="")
        for j in range(6):c.create_text(left+(right-left)*j/5,h-14,text=f"{lo+(hi-lo)*j/5:.0f}",fill=self.d.MUTED,font=font_spec(9))
    def convert_afr(self):
        data=self.external if self.external and "afr" in self.external.columns else self.base
        if not data:raise ValueError("Import AFR CSV first")
        v=simpledialog.askfloat("AFR to Lambda","Enter verified stoichiometric AFR for your fuel / wideband output (no assumed default):",parent=self.app.root,minvalue=5,maxvalue=25)
        if v is None:return
        out=afr_to_lambda(data,v)
        if data is self.external:self.external=out
        else:self.base=out;self.result=None
        self.show(self.page);self.msg("AFR converted using supplied basis; verify sensor calibration.")
    def align(self):
        if not self.base or not self.external:raise ValueError("Import both logs")
        channels=[k for k in self.external.columns if k not in self.base.columns]
        self.base,n=merge_logs(self.base,self.external,float(self.offset.get()),float(self.tol.get()),channels)
        self.result=None;self.show(self.page);self.msg(f"Aligned {n:,}/{self.base.count:,} base timestamps; unmatched measurements remain blank.")
    def export_combined(self):
        if not self.base:raise ValueError("Import data first")
        p=filedialog.asksaveasfilename(parent=self.app.root,defaultextension=".csv",initialfile="Aligned_Log.csv")
        if p:export_log(p,self.base);self.msg("Combined CSV exported")
    def can_dialog(self):
        d=self.d;w=tk.Toplevel(self.app.root);w.title("Decode recorded CAN");w.transient(self.app.root);w.configure(bg=d.BG);w.grab_set()
        fields={}
        form=d.frame(w);form.pack(fill="both",expand=True,padx=14,pady=10)
        for name,value in (("CAN ID hex",""),("Start byte 0–7","0"),("Bytes","2"),("Endian big/little","big"),("Signed 0/1","0"),("Scale","1"),("Offset","0"),("Channel key","lambda")):
            row=d.frame(form);row.pack(fill="x",pady=3);self.label(row,name).pack(side="left",padx=6)
            v=tk.StringVar(value=value);tk.Entry(row,textvariable=v,width=25).pack(side="right",padx=6);fields[name]=v
        self.label(form,"Capture format: elapsed_s,can_id,data_hex. Enter only verified sensor definitions.",9,d.MUTED,wraplength=400).pack(pady=5)
        def done():
            try:
                v=[x.get() for x in fields.values()]
                if v[4] not in ("0","1"):raise ValueError("Signed must be 0 or 1")
                field=CanField(int(v[0],16),int(v[1]),int(v[2]),v[3],v[4]=="1",float(v[5]),float(v[6]),v[7])
                p=filedialog.askopenfilename(parent=w,filetypes=[("CAN capture CSV","*.csv")])
                if not p:return
                self.external=decode_can_csv(p,field);close();self.show(self.page);self.msg("Decoded captured CAN frames offline.")
            except (ValueError,OSError) as e:messagebox.showerror("CAN decode",str(e),parent=w)
        def close():w.grab_release();w.destroy();self.root.grab_set()
        w.protocol("WM_DELETE_WINDOW",close)
        d.button(form,"Decode CSV",done,True).pack(side="left",pady=5);d.button(form,"Cancel",close).pack(side="right")
    def projects(self):
        d=self.d
        if not hasattr(self,"vault"):self.vault=Vault(self.vault_root)
        top=d.frame(self.body,d.BG);top.pack(fill="x",pady=(0,8))
        self.btn(top,"New project",self.new_project,True).pack(side="left",padx=3)
        self.btn(top,"Import version / log",self.import_version).pack(side="left",padx=3)
        self.btn(top,"Restore selected copy",self.restore_version).pack(side="left",padx=3)
        self.label(top,"Local archive · SHA-256 verified copies",10,d.MUTED).pack(side="right")
        split=d.frame(self.body,d.BG);split.pack(fill="both",expand=True);split.columnconfigure(0,weight=1);split.columnconfigure(1,weight=3);split.rowconfigure(0,weight=1)
        l=self.panel(split,"Vehicles / customers");l.grid(row=0,column=0,sticky="nsew",padx=(0,5))
        r=self.panel(split,"File versions");r.grid(row=0,column=1,sticky="nsew",padx=(5,0))
        self.pt=ttk.Treeview(l,columns=("ecu",),show="tree headings",selectmode="browse");self.pt.heading("#0",text="Project");self.pt.heading("ecu",text="ECU");self.pt.column("#0",width=155);self.pt.column("ecu",width=110);self.pt.pack(fill="both",expand=True,padx=8,pady=8)
        self.ft=ttk.Treeview(r,columns=("kind","name","hash","note"),show="headings",selectmode="browse")
        for k,title,w in (("kind","Type",100),("name","Filename",210),("hash","SHA-256",100),("note","Version note",160)):
            self.ft.heading(k,text=title);self.ft.column(k,width=w)
        self.ft.pack(fill="both",expand=True,padx=8,pady=8)
        self.pt.bind("<<TreeviewSelect>>",lambda e:self.refresh_versions());self.refresh_projects()
    def refresh_projects(self,select=None):
        for i in self.pt.get_children():self.pt.delete(i)
        for p in self.vault.projects():self.pt.insert("","end",iid=p["id"],text=p["name"]+" • "+p["vehicle"],values=(p["ecu"],))
        rows=self.pt.get_children()
        if rows:self.pt.selection_set(select if select in rows else rows[0])
        self.refresh_versions()
    def refresh_versions(self):
        for i in self.ft.get_children():self.ft.delete(i)
        if not self.pt.selection():return
        for v in self.vault.versions(self.pt.selection()[0]):self.ft.insert("","end",iid=v["id"],values=(v["kind"],v["name"],v["sha"][:12],v["note"]))
    def new_project(self):
        n=simpledialog.askstring("Project","Project / customer name:",parent=self.app.root)
        if not n:return
        v=simpledialog.askstring("Vehicle","Vehicle / registration (optional):",parent=self.app.root) or ""
        e=simpledialog.askstring("ECU","Calibration / ECU:",parent=self.app.root) or ""
        self.refresh_projects(self.vault.create(n,v,e))
    def import_version(self):
        if not self.pt.selection():raise ValueError("Create or select a project")
        path=filedialog.askopenfilename(parent=self.app.root)
        if not path:return
        kind=simpledialog.askstring("Category","Choose exact category: "+", ".join(KINDS),parent=self.app.root,initialvalue="Modified BIN")
        if kind is None:return
        note=simpledialog.askstring("Version note","Describe change / test result:",parent=self.app.root) or ""
        self.vault.import_file(self.pt.selection()[0],kind,path,note);self.refresh_versions();self.msg("Immutable version saved locally")
    def restore_version(self):
        if not self.ft.selection():raise ValueError("Select a version")
        id=self.ft.selection()[0];row,_=self.vault.open_verified(id)
        p=filedialog.asksaveasfilename(parent=self.app.root,initialfile=row["name"])
        if p:self.vault.export(id,p);self.msg("Verified historical copy exported. No ECU change.")
    def ecu(self):
        d=self.d
        panel=self.panel(self.body,"ECU programming qualification");panel.pack(fill="both",expand=True)
        rows=[("Exact stock / CALID","Offline check + experimental read","AVAILABLE"),
              ("Calibration-only and full flash","Physical write protocol and geometry","LOCKED"),
              ("Automatic ROM backup","Two identical read passes on isolated bench","EXPERIMENTAL"),
              ("Readback verification","Compare observed bytes; ECU erase/write unverified","LOCKED"),
              ("Voltage monitoring","Snapshot only; continuous supervision unverified","EXPERIMENTAL"),
              ("Virtual recovery rehearsal","Host memory copy / rollback only","OFFLINE"),
              ("RAM live tuning","Read-only bench probe; no write transport","LOCKED"),
              ("Firmware profiles","RNA Y330 / RB7 Z530 exact hash; Y730 map viewer","LIMITED")]
        for a,b,c in rows:
            line=d.frame(panel,d.CARD);line.pack(fill="x",padx=12,pady=3)
            self.label(line,a,11,bg=d.CARD).pack(side="left",padx=10,pady=9)
            self.label(line,c,10,d.RED if c=="LOCKED" else d.ACCENT,bg=d.CARD,width=17).pack(side="right",padx=8)
            self.label(line,b,10,d.MUTED,bg=d.CARD).pack(side="right",padx=10)
        self.btn(panel,"Open ECU Reprogramming",self.open_ecu,True).pack(anchor="w",padx=12,pady=10)
    def open_ecu(self):
        self.close();self.app.open_programming()
    def close(self):
        self.root.grab_release();self.root.destroy();self.app.studio=None;self.app.refresh_controls()
