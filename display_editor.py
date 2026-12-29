"""Native modal designers for display configuration only."""
from font_style import font_spec, SPORT
import tkinter as tk
from tkinter import ttk,messagebox
from copy import deepcopy
import display_config as dc
from can_parameters import ALL_FIELDS, REQUEST_BY_FIELD
from modern_ui import FlatButton,ChannelSwitch
from tuning_channels import GROUPS,TUNING_KEYS,EXTRA,SEARCH_NAMES,source_hint

class Designer:
    def __init__(self,app,title,geometry):
        self.app=app
        import appearance
        self.bg,self.panel,self.card,self.line,self.fg,self.muted,self.accent,self.teal,self.red=appearance.PALETTES[app.prefs["theme"]]
        self.face=SPORT
        self.win=tk.Toplevel(app.root);self.win.title(title);self.win.geometry(geometry)
        self.win.configure(bg=self.bg);self.win.transient(app.root);self.win.grab_set()
        ww,hh=map(int,geometry.split("x"));x=max(0,app.root.winfo_rootx()+(app.root.winfo_width()-ww)//2);y=max(0,app.root.winfo_rooty()+(app.root.winfo_height()-hh)//2)
        self.win.geometry(f"{ww}x{hh}+{x}+{y}")
    def frame(self,p,**kw):return tk.Frame(p,bg=self.panel,**kw)
    def label(self,p,text,size=10,color=None):return tk.Label(p,text=text,bg=p.cget("bg"),fg=color or self.fg,font=font_spec(size),anchor="w")
    def btn(self,p,text,fn,primary=False):return FlatButton(p,text,fn,self.accent if primary else self.card,"#ffffff" if primary else self.fg,self.line,self.muted,self.face,9,primary)
    def entry(self,p,var):return tk.Entry(p,textvariable=var,bg=self.card,fg=self.fg,insertbackground=self.fg,relief="flat",font=font_spec(10))
    def listbox(self,p,**kw):return tk.Listbox(p,bg=self.card,fg=self.fg,selectbackground=self.accent,selectforeground="#ffffff",highlightthickness=0,relief="flat",exportselection=False,font=font_spec(10),**kw)
    def footer(self,apply):
        f=self.frame(self.win);f.pack(fill="x",side="bottom",padx=12,pady=10)
        self.btn(f,"Cancel",self.win.destroy).pack(side="right",padx=4)
        self.btn(f,"Apply & save",apply,True).pack(side="right",padx=4)
    def warning(self,txt):messagebox.showwarning(self.win.title(),txt,parent=self.win)
    def select(self,listbox,i):
        listbox.selection_clear(0,"end");listbox.selection_set(i);listbox.see(i)

class ChannelPicker:
    """Searchable native switch grid, scrollable even for large ECU catalogs."""
    def __init__(self,designer,parent,keys,selected=(),changed=None,*,large=False):
        self.designer=designer;self.keys=list(keys);self.changed=changed;self.visible=[];self.traces={}
        self.large=large
        self.responsive=isinstance(designer,RuntimeChannels)
        self.column_threshold=round((760 if large else 620)*designer.win.winfo_fpixels("1p")/(96/72))
        self.vars={k:tk.BooleanVar(master=designer.win,value=k in selected) for k in self.keys}
        self.host=designer.frame(parent);self.host.pack(fill="both",expand=True)
        top=designer.frame(self.host);top.pack(fill="x",pady=(0,5))
        self.search=tk.StringVar(master=designer.win);self.filter=tk.StringVar(master=designer.win,value="Tuning")
        designer.label(top,"Search",14 if large else 9,designer.muted).pack(side="left",padx=(0,10 if large else 6))
        entry=designer.entry(top,self.search);entry.pack(side="left",fill="x",expand=True,ipady=4)
        entry.configure(highlightthickness=1,highlightbackground=designer.line,highlightcolor=designer.accent)
        self.last_group="Tuning"
        self.view=tk.StringVar(master=designer.win,value="By group") if self.responsive else self.filter
        options=("By group",) if self.responsive else tuple(GROUPS)
        self.filterbox=ttk.Combobox(top,textvariable=self.view,values=(*options,"Received now","Selected","Advanced"),state="readonly",width=17)
        if self.responsive:
            self.filterbox.bind("<<ComboboxSelected>>",lambda e:self.select_group(self.last_group if self.view.get()=="By group" else self.view.get()))
        self.filterbox.pack(side="right",padx=(6,0))
        if large:
            entry.configure(font=font_spec(15),width=8)
            self.filterbox.configure(font=font_spec(14))
            self.filterbox.pack_configure(ipady=3,padx=(10,0))
            top.pack_configure(padx=6,pady=(0,9))
        self.tab_buttons={}
        if self.responsive:
            nav=designer.frame(self.host);nav.pack(fill="x",pady=(1,7))
            for i,name in enumerate(GROUPS):
                nav.columnconfigure(i,weight=1,uniform="tab")
                btn=FlatButton(nav,name,lambda n=name:self.select_group(n),designer.card,designer.fg,designer.line,designer.muted,
                               size=12 if large else 10)
                btn.grid(row=0,column=i,sticky="ew",padx=3,ipady=3)
                self.tab_buttons[name]=btn
        mid=designer.frame(self.host);mid.pack(fill="both",expand=True)
        self.canvas=tk.Canvas(mid,bg=designer.panel,bd=0,highlightthickness=0);self.canvas.pack(side="left",fill="both",expand=True)
        sb=ttk.Scrollbar(mid,orient="vertical",command=self.canvas.yview,style="Vertical.Modern.TScrollbar");sb.pack(side="right",fill="y")
        self.canvas.configure(yscrollcommand=sb.set)
        self.cards=designer.frame(self.canvas);self.window=self.canvas.create_window(0,0,anchor="nw",window=self.cards)
        self.cards.bind("<Configure>",lambda e:self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",self.resize)
        self.canvas.bind("<MouseWheel>",self.wheel)
        self.switches={}
        for i in range(2):self.cards.columnconfigure(i,weight=1,uniform="channels")
        if large:
            for row in range(6):self.cards.rowconfigure(row,weight=1)
        for k in self.keys:self.traces[k]=self.vars[k].trace_add("write",lambda *a,k=k:self.on_change(k))
        self.search.trace_add("write",lambda *a:self.refresh());self.filter.trace_add("write",lambda *a:self.refresh())
        self.host.bind("<Destroy>",self.cleanup,add="+")
        self.refresh()
    def select_group(self,name):
        if self.search.get():self.search.set("")
        self.filter.set(name)
    def resize(self,e):
        self.canvas.itemconfigure(self.window,width=e.width)
        if self.responsive:self.arrange()
    def arrange(self):
        # Keep long parameter names readable when the dialog is narrowed.
        columns=1 if self.responsive and self.canvas.winfo_width()<self.column_threshold else 2
        gap=5 if self.large else 3
        if self.columns!=columns:
            self.columns=columns
            for i,switch in enumerate(self.switches.values()):
                switch.grid(row=i//columns,column=i%columns,columnspan=2//columns,
                            sticky="nsew",padx=gap,pady=gap)
        if self.large:
            # Let all six Core rows share extra space, but never shrink text to fit.
            height=0
            if len(self.switches)==6*columns:
                minimum=6*(next(iter(self.switches.values())).winfo_reqheight()+2*gap)
                height=max(minimum,self.canvas.winfo_height())
            self.canvas.itemconfigure(self.window,height=height)
    def cleanup(self,e):
        if e.widget==self.host:
            for k,t in self.traces.items():
                try:self.vars[k].trace_remove("write",t)
                except tk.TclError:pass
    def wheel(self,e):
        self.canvas.yview_scroll(-1 if e.delta>0 else 1,"units");return "break"
    def on_change(self,k):
        if self.changed:self.changed()
    def selected(self):return [k for k in self.keys if self.vars[k].get()]
    def refresh(self):
        d=self.designer;mode=self.filter.get();query=self.search.get().strip().lower()
        if mode in GROUPS:self.last_group=mode
        if self.responsive:self.view.set("By group" if mode in GROUPS else mode)
        for name,btn in self.tab_buttons.items():
            active=name==mode and not query
            btn.config(bg=d.accent if active else d.card,fg="#ffffff" if active else d.muted)
        if mode in GROUPS:
            ordered=TUNING_KEYS if query else GROUPS[mode]
        elif mode=="Received now":ordered=TUNING_KEYS
        elif mode=="Advanced":ordered=tuple(k for k in self.keys if k not in TUNING_KEYS)
        else:ordered=self.keys
        received=set(d.app.data) if d.app.mode=="hardware" and d.app.phase=="live" else set()
        palette=(d.bg,d.panel,d.card,d.line,d.fg,d.muted,d.accent,d.teal,d.red)
        for widget in self.cards.winfo_children():widget.destroy()
        self.switches.clear();self.visible=[];self.columns=None
        for k in ordered:
            if k not in self.vars:continue
            m=dc.METRIC_BY_KEY[k];f=ALL_FIELDS.get(k)
            if (mode=="Received now" and k not in received) or (mode=="Selected" and not self.vars[k].get()):continue
            searchable=" ".join((k,SEARCH_NAMES.get(k,""),m[1],m[2],f.category if f else "",f.source if f else "",REQUEST_BY_FIELD.get(k,""))).lower()
            if query and not all(term in searchable for term in query.split()):continue
            self.visible.append(k)
        for k in self.visible:
            m=dc.METRIC_BY_KEY[k];series=dc.SERIES_BY_KEY.get(k)
            title=m[1] if k not in dc.BASE_SERIES_KEYS else series[1]
            if k.startswith("h_"):
                title=title.rsplit(" · ",1)[0]
                detail=REQUEST_BY_FIELD[k].split("_")[-1]+" · REF · "+dc.scale_label(k)
            elif k in TUNING_KEYS:
                unit=m[2] or "State"
                source="Received" if k in received and k!="injector_duty_est" else source_hint(k)
                detail=source if unit==title else f"{unit}   ·   {source}"
            else:detail=dc.scale_label(k) if series else "State"
            switch=ChannelSwitch(self.cards,self.vars[k],title,detail,dc.channel_color(d.app.prefs.get("channel_colors",{}),k),palette,d.face,large=self.large)
            self.switches[k]=switch
            switch.bind("<MouseWheel>",self.wheel,add="+")
            switch.bind("<Button-4>",lambda e:self.canvas.yview_scroll(-1,"units"));switch.bind("<Button-5>",lambda e:self.canvas.yview_scroll(1,"units"))
        if not self.visible:d.label(self.cards,"No matching channels",14 if self.large else 10,d.muted).grid(row=0,column=0,columnspan=2,pady=20)
        self.arrange()
        self.canvas.yview_moveto(0)

class RuntimeChannels(Designer):
    """Keep the original selector size at compact desktop density."""
    def __init__(self,app):
        root=app.root
        scale=max(1.,min(2.,root.winfo_fpixels("1p")/(96/72)))
        large=app.prefs["density"]=="Comfort"
        w=min(root.winfo_screenwidth()-40,round((1120 if large else 780)*scale))
        h=min(root.winfo_screenheight()-80,round((860 if large else 680)*scale))
        super().__init__(app,"Runtime · Channels",f"{w}x{h}")
        self.win.minsize(min(w,round(490*scale)),min(h,round(450*scale)))
        self.win.bind("<Escape>",lambda e:self.win.destroy())
        head=self.frame(self.win)
        head.pack(fill="x",padx=12,pady=(12,0))
        self.count=self.label(head,"",15 if large else 11,self.teal)
        self.count.pack(side="right",padx=18)
        self.label(head,"Runtime channels",24 if large else 17).pack(side="left",padx=16,pady=(10,6))
        footer=self.frame(self.win)
        footer.pack(side="bottom",fill="x",padx=12,pady=(0,12))
        for text,command,primary in (("Cancel",self.win.destroy,False),("Apply & save",self.apply,True)):
            btn=FlatButton(footer,text,command,self.accent if primary else self.card,
                           "#ffffff" if primary else self.fg,self.line,self.muted,self.face,14 if large else 10,primary)
            btn.pack(side="right",padx=(0,12),pady=12,ipadx=12,ipady=5)
        body=self.frame(self.win)
        body.pack(fill="both",expand=True,padx=12)
        hint=self.label(body,"Search across groups. Log / profile requires a matching source. REF needs HDS verification.",12 if large else 9,self.muted)
        hint.pack(fill="x",padx=16,pady=(0,10))
        hint.bind("<Configure>",lambda e:hint.configure(wraplength=max(1,e.width-4)))
        content=self.frame(body)
        content.pack(fill="both",expand=True,padx=(12,5))
        self.picker=ChannelPicker(self,content,[m[0] for m in dc.METRICS],
                                  app.prefs["telemetry_signals"],self.update_count,large=large)
        self.update_count()
    def update_count(self):
        self.count.configure(text=f"{len(self.picker.selected())} selected")
    def apply(self):
        keys=self.picker.selected()
        if not keys:return self.warning("Choose at least one channel.")
        self.app.configure_runtime(keys,self.app.prefs["runtime_style"])
        self.win.destroy()

class GraphGroupEditor(Designer):
    def __init__(self,app):
        scale=max(1.,min(2.,float(app.root.winfo_fpixels("1p"))/(96/72)))
        w=min(app.root.winfo_screenwidth()-32,round(790*scale))
        h=min(app.root.winfo_screenheight()-58,round(640*scale))
        super().__init__(app,"Datalog · Graph groups",f"{w}x{h}")
        self.win.minsize(min(w,round(710*scale)),min(h,round(630*scale)))
        self.data=deepcopy(app.prefs["graph_groups"]);self.index=0;self.loading=False
        h=self.frame(self.win);h.pack(fill="x",padx=12,pady=10)
        self.label(h,"Graph groups",17,self.fg).pack(anchor="w")
        self.label(h,"Overlay signals on a shared time axis. Mixed units use normalized scales.",9,self.muted).pack(anchor="w",pady=(3,0))
        self.footer(self.apply)
        body=self.frame(self.win);body.pack(fill="both",expand=True,padx=12)
        left=self.frame(body,width=round(235*scale));left.pack(side="left",fill="y",padx=(0,8));left.pack_propagate(False)
        self.label(left,"Groups").pack(anchor="w",pady=5)
        self.lst=self.listbox(left,height=14);self.lst.pack(fill="both",expand=True)
        self.lst.bind("<<ListboxSelect>>",self.selected)
        tools=self.frame(left);tools.pack(fill="x",pady=5)
        for t,fn in (("+ Add",self.add),("Duplicate",self.duplicate),("Delete",self.delete)):
            self.btn(tools,t,fn).pack(side="left",padx=2)
        tools2=self.frame(left);tools2.pack(fill="x",pady=3)
        self.btn(tools2,"↑ Up",lambda:self.move(-1)).pack(side="left",padx=2)
        self.btn(tools2,"↓ Down",lambda:self.move(1)).pack(side="left",padx=2)
        right=self.frame(body);right.pack(side="left",fill="both",expand=True,padx=3)
        self.label(right,"Group name").pack(anchor="w",pady=(5,3))
        self.name=tk.StringVar();entry=self.entry(right,self.name)
        entry.configure(highlightthickness=1,highlightbackground=self.line,highlightcolor=self.accent,bd=0)
        entry.pack(fill="x",ipady=6,pady=(0,12))
        channel_header=self.frame(right);channel_header.pack(fill="x",pady=(0,6))
        self.label(channel_header,"Channels to overlay",10,self.fg).pack(side="left")
        self.selected_count=self.label(channel_header,"",9,self.teal);self.selected_count.pack(side="right")
        tools=self.frame(right);tools.pack(side="bottom",fill="x",pady=(7,0))
        self.select_all_button=self.btn(tools,"Select shown",lambda:self.set_all_channels(True));self.select_all_button.pack(side="left",padx=(0,4))
        self.clear_button=self.btn(tools,"Clear group",lambda:self.set_all_channels(False));self.clear_button.pack(side="left")
        self.picker=ChannelPicker(self,right,[s[0] for s in dc.SERIES],changed=self.update_channel_count)
        self.checks=self.picker.vars;self.switches=self.picker.switches
        self.fill(0)
    def set_all_channels(self,enabled):
        self.loading=True
        if enabled:
            for k in self.picker.visible:
                if sum(v.get() for v in self.checks.values())>=dc.MAX_GRAPH_CHANNELS:break
                self.checks[k].set(True)
        else:
            for v in self.checks.values():v.set(False)
        self.loading=False;self.update_channel_count()
    def update_channel_count(self,*args):
        if self.loading or not hasattr(self,"checks"):return
        count=sum(v.get() for v in self.checks.values())
        self.selected_count.config(text=f"{count} selected · max {dc.MAX_GRAPH_CHANNELS}")
        # Keep the selected group summary in sync without altering other groups.
        if self.lst.size()>self.index:
            title=self.name.get().strip() or "Untitled"
            self.lst.delete(self.index);self.lst.insert(self.index,f"{self.index+1}. {title}   ({count})")
            self.select(self.lst,self.index)
    def commit(self):
        if self.loading:return
        self.data[self.index]={"name":self.name.get().strip(),"channels":[k for k,v in self.checks.items() if v.get()]}
    def fill(self,i):
        self.loading=True;self.index=i;self.lst.delete(0,"end")
        for j,g in enumerate(self.data):self.lst.insert("end",f"{j+1}. {g['name'] or 'Untitled'}   ({len(g['channels'])})")
        self.select(self.lst,i);g=self.data[i];self.name.set(g["name"])
        for k,v in self.checks.items():v.set(k in g["channels"])
        self.loading=False;self.update_channel_count()
    def selected(self,e=None):
        sel=self.lst.curselection()
        if self.loading or not sel or sel[0]==self.index:return
        i=sel[0];self.commit();self.fill(i)
    def add(self):
        if len(self.data)>=dc.MAX_GROUPS:return self.warning(f"Maximum {dc.MAX_GROUPS} groups.")
        self.commit();self.data.append({"name":f"Group {len(self.data)+1}","channels":["rpm"]});self.fill(len(self.data)-1)
    def duplicate(self):
        if len(self.data)>=dc.MAX_GROUPS:return self.warning(f"Maximum {dc.MAX_GROUPS} groups.")
        self.commit();g=deepcopy(self.data[self.index]);g["name"]+=" copy";self.data.insert(self.index+1,g);self.fill(self.index+1)
    def delete(self):
        if len(self.data)==1:return self.warning("Keep at least one group.")
        self.commit();self.data.pop(self.index);self.fill(min(self.index,len(self.data)-1))
    def move(self,d):
        self.commit();i=self.index;j=i+d
        if 0<=j<len(self.data):self.data[i],self.data[j]=self.data[j],self.data[i];self.fill(j)
    def apply(self):
        self.commit()
        if any(not g["name"] or not g["channels"] for g in self.data):return self.warning("Every group needs a name and at least one channel.")
        if any(len(g["channels"])>dc.MAX_GRAPH_CHANNELS for g in self.data):return self.warning(f"Choose at most {dc.MAX_GRAPH_CHANNELS} channels per graph group.")
        self.app.configure_graph_groups(self.data);self.win.destroy()

class RuntimeDesigner(Designer):
    def __init__(self,app,key=None):
        super().__init__(app,"Runtime · Widget designer","860x570")
        self.data=deepcopy(app.prefs["runtime_tabs"]);self.tab=app.prefs["runtime_tab"];self.index=0;self.loading=False
        h=self.frame(self.win);h.pack(fill="x",padx=12,pady=10)
        self.label(h,"RUNTIME DESIGNER",15,self.teal).pack(anchor="w")
        self.label(h,"Create tabs and choose each widget's channel, display type, size and position.",9,self.muted).pack(anchor="w")
        self.footer(self.apply)
        body=self.frame(self.win);body.pack(fill="both",expand=True,padx=12)
        left=self.frame(body,width=210);left.pack(side="left",fill="y",padx=(0,7));left.pack_propagate(False)
        self.label(left,"Runtime tabs").pack(anchor="w",pady=5)
        self.tabs=self.listbox(left);self.tabs.pack(fill="both",expand=True);self.tabs.bind("<<ListboxSelect>>",self.pick_tab)
        row=self.frame(left);row.pack(fill="x",pady=4)
        self.btn(row,"+ Tab",self.add_tab).pack(side="left",padx=2)
        self.btn(row,"Delete tab",self.remove_tab).pack(side="left",padx=2)
        row=self.frame(left);row.pack(fill="x",pady=3)
        self.btn(row,"↑ Up",lambda:self.move_tab(-1)).pack(side="left",padx=2);self.btn(row,"↓ Down",lambda:self.move_tab(1)).pack(side="left",padx=2)
        center=self.frame(body,width=320);center.pack(side="left",fill="both",expand=True,padx=6)
        self.label(center,"Tab name").pack(anchor="w",pady=5)
        self.name=tk.StringVar();self.entry(center,self.name).pack(fill="x",ipady=5)
        self.label(center,"Widgets (display order)").pack(anchor="w",pady=(12,5))
        self.widgets=self.listbox(center);self.widgets.pack(fill="both",expand=True);self.widgets.bind("<<ListboxSelect>>",self.pick_widget)
        row=self.frame(center);row.pack(fill="x",pady=5)
        for t,fn in (("+ Widget",self.add_widget),("Delete",self.remove_widget),("↑",lambda:self.move_widget(-1)),("↓",lambda:self.move_widget(1))):self.btn(row,t,fn).pack(side="left",padx=2)
        right=self.frame(body,width=265);right.pack(side="right",fill="y",padx=(8,0));right.pack_propagate(False)
        self.label(right,"Selected widget",11).pack(anchor="w",pady=5)
        self.ch=tk.StringVar();self.kind=tk.StringVar();self.size=tk.StringVar()
        saved=[w["key"] for tab in self.data for w in tab["widgets"]]
        order=dict.fromkeys([*TUNING_KEYS,*saved,*([key] if key else [])])
        self.channel_options={}
        for k in order:
            if k not in dc.METRIC_BY_KEY:continue
            _,name,unit,_=dc.METRIC_BY_KEY[k]
            suffix="  ·  "+source_hint(k) if k in EXTRA else ""
            self.channel_options[f"{name}  ({unit or 'state'})"+suffix]=k
        self.channel_labels={v:k for k,v in self.channel_options.items()}
        find=tk.StringVar(master=self.win);self.label(right,"Find channel").pack(anchor="w",pady=(5,3));self.entry(right,find).pack(fill="x",ipady=4)
        for title,var,values in (("Channel",self.ch,list(self.channel_options)),("Display",self.kind,dc.KINDS),("Size",self.size,dc.SIZES)):
            self.label(right,title).pack(anchor="w",pady=(12,3))
            combo=ttk.Combobox(right,textvariable=var,values=values,state="readonly",width=24);combo.pack(fill="x")
            if title=="Channel":self.channel_combo=combo
        find.trace_add("write",lambda *a:self.channel_combo.configure(values=[n for n in self.channel_options if find.get().lower() in n.lower()]))
        self.btn(right,"Update widget",self.update_widget,True).pack(fill="x",pady=14)
        self.label(right,"Gauge / bars use display ranges.",9,self.muted).pack(anchor="w")
        self.label(right,"No ECU limits are changed.",9,self.muted).pack(anchor="w")
        if key:
            self.index=next((i for i,w in enumerate(self.data[self.tab]["widgets"]) if w["key"]==key),0)
        self.fill(self.tab,self.index)
    def commit(self):
        if self.loading:return True
        page=self.data[self.tab];page["name"]=self.name.get().strip()
        k=self.channel_options.get(self.ch.get())
        if not k:return True
        if any(w["key"]==k for i,w in enumerate(page["widgets"]) if i!=self.index):
            self.warning("This channel is already on this tab.");return False
        raw=dc.widget(k,self.kind.get(),self.size.get())
        if raw["kind"] not in dc.KINDS or raw["size"] not in dc.SIZES:return False
        if k=="loop" and raw["kind"] not in ("Status","Digital","Parameter"):
            self.warning("Fuel loop is a status signal. Choose Status, Digital or Parameter.");return False
        if k!="loop" and raw["kind"]=="Status":
            self.warning("Choose a numeric widget for this channel.");return False
        page["widgets"][self.index]=raw;return True
    def fill(self,tab,index):
        self.loading=True;self.tab=tab;self.index=index;self.tabs.delete(0,"end");self.widgets.delete(0,"end")
        for t in self.data:self.tabs.insert("end",t["name"] or "Untitled")
        self.select(self.tabs,tab)
        page=self.data[tab];self.name.set(page["name"])
        for w in page["widgets"]:self.widgets.insert("end",f"{dc.METRIC_BY_KEY[w['key']][1]}  ·  {w['kind']}  ·  {w['size']}")
        self.select(self.widgets,index);w=page["widgets"][index];self.ch.set(self.channel_labels[w["key"]]);self.kind.set(w["kind"]);self.size.set(w["size"])
        self.loading=False
    def pick_tab(self,e=None):
        s=self.tabs.curselection()
        if self.loading or not s or s[0]==self.tab:return
        if self.commit():self.fill(s[0],0)
        else:self.select(self.tabs,self.tab)
    def pick_widget(self,e=None):
        s=self.widgets.curselection()
        if self.loading or not s or s[0]==self.index:return
        if self.commit():self.fill(self.tab,s[0])
        else:self.select(self.widgets,self.index)
    def update_widget(self):
        if self.commit():self.fill(self.tab,self.index)
    def add_tab(self):
        if len(self.data)>=dc.MAX_TABS:return self.warning(f"Maximum {dc.MAX_TABS} tabs.")
        if self.commit():self.data.append({"name":f"Tab {len(self.data)+1}","widgets":[dc.widget("rpm","Gauge")]});self.fill(len(self.data)-1,0)
    def remove_tab(self):
        if len(self.data)<=1:return self.warning("Keep at least one tab.")
        if self.commit():self.data.pop(self.tab);self.fill(min(self.tab,len(self.data)-1),0)
    def move_tab(self,d):
        if not self.commit():return
        j=self.tab+d
        if 0<=j<len(self.data):self.data[self.tab],self.data[j]=self.data[j],self.data[self.tab];self.fill(j,self.index)
    def add_widget(self):
        if not self.commit():return
        items=self.data[self.tab]["widgets"];used={w["key"] for w in items}
        key=next((k for k in TUNING_KEYS if k not in used),None)
        if key is None:return self.warning("All available channels are already on this tab.")
        items.append(dc.widget(key,"Status" if key=="loop" else "Digital"));self.fill(self.tab,len(items)-1)
    def remove_widget(self):
        items=self.data[self.tab]["widgets"]
        if len(items)<=1:return self.warning("Keep at least one widget per tab.")
        if self.commit():items.pop(self.index);self.fill(self.tab,min(self.index,len(items)-1))
    def move_widget(self,d):
        if not self.commit():return
        items=self.data[self.tab]["widgets"];i=self.index;j=i+d
        if 0<=j<len(items):items[i],items[j]=items[j],items[i];self.fill(self.tab,j)
    def apply(self):
        if not self.commit():return
        if any(not t["name"] for t in self.data):return self.warning("Every tab needs a name.")
        self.app.configure_runtime_tabs(self.data,self.tab);self.win.destroy()
