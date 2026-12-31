"""Exact-ORI Phase 5 source-entry audit and links to main calibration editor."""
import tkinter as tk
from tkinter import ttk
import rna_phase5
from font_style import font_spec

class AuditWindow:
    def __init__(self,app,ui):
        self.app=app
        self.ws=app.ws
        self.profile=self.ws.phase5_profile
        self.ui=ui
        win=self.win=tk.Toplevel(app.root)
        win.withdraw();win.transient(app.root);win.title("DidisTuningSuite · RNA Phase 6 MapPack")
        win.configure(bg=ui.BG)
        w=min(1120,win.winfo_screenwidth()-44);h=min(780,win.winfo_screenheight()-90)
        win.geometry(f"{w}x{h}+{max(0,(win.winfo_screenwidth()-w)//2)}+{max(0,(win.winfo_screenheight()-h)//2)}")
        win.minsize(min(w,720),min(h,460))
        header=ui.frame(win,ui.PANEL);header.pack(fill="x")
        ui.label(header,"RNA MAPPACK",15,ui.TEAL,ui.PANEL).pack(side="left",padx=12,pady=10)
        ui.label(header,f"{self.ws.name}   /   {self.ws.phase5_status}",11,ui.FG,ui.PANEL).pack(side="left")
        ui.button(header,"Close",win.destroy).pack(side="right",padx=10)
        search=ui.frame(win,ui.BG);search.pack(fill="x",padx=12,pady=8)
        ui.label(search,"Find entry",11,ui.MUTED,ui.BG).pack(side="left",padx=(0,8))
        self.query=tk.StringVar(win)
        field=tk.Entry(search,textvariable=self.query,bg=ui.CARD,fg=ui.FG,insertbackground=ui.FG,relief="flat",font=font_spec(11))
        field.pack(side="left",fill="x",expand=True,ipady=5)
        self.count=ui.label(search,"",11,ui.TEAL,ui.BG);self.count.pack(side="right",padx=10)
        body=ui.frame(win,ui.PANEL);body.pack(fill="both",expand=True,padx=12)
        self.tree=ttk.Treeview(body,columns=("name","status","targets"),show="headings",selectmode="browse")
        for key,title,width in (("name","Original KP entry",360),("status","Descriptor result",250),("targets","Linked views",95)):
            self.tree.heading(key,text=title)
            self.tree.column(key,width=width,stretch=key!="targets")
        scroll=ttk.Scrollbar(body,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.tree.pack(side="left",fill="both",expand=True)
        self.tree.bind("<<TreeviewSelect>>",self.show)
        self.tree.bind("<Double-Button-1>",lambda e:self.open())
        detail=ui.frame(win,ui.PANEL);detail.pack(fill="x",padx=12,pady=8)
        self.detail=tk.Text(detail,height=5,wrap="word",relief="flat",bg=ui.CARD,fg=ui.FG,font=font_spec(10),state="disabled")
        self.detail.pack(fill="x",padx=6,pady=6)
        row=ui.frame(detail,ui.PANEL);row.pack(fill="x",padx=6,pady=(0,6))
        self.choice=tk.StringVar(win)
        self.combo=ttk.Combobox(row,state="readonly",textvariable=self.choice)
        self.combo.pack(side="left",fill="x",expand=True)
        self.go=ui.button(row,"Open table",self.open,True);self.go.pack(side="right",padx=(8,0))
        ui.label(win,"Exact ORI snapshot · New candidates and raw views are read only · Existing native tables retain their permissions",10,ui.MUTED,ui.BG).pack(pady=(0,8))
        win.bind("<Escape>",lambda e:win.destroy())
        self.query.trace_add("write",lambda *a:self.filter())
        self.links=()
        self.filter()
        win.deiconify();ui.titlebar_theme(win,app.prefs);win.grab_set();field.focus_set()
    def filter(self):
        self.tree.delete(*self.tree.get_children())
        q=self.query.get().casefold().strip()
        entries=self.profile["entries"]
        for key,e in entries.items():
            text=f"{key} {e['original_name']} {e['profile_kind']} {e['phase5_status']}".casefold()
            if q and not all(w in text for w in q.split()):continue
            num=len(e["descriptor_ids"])+bool(e["raw_view_id"])
            self.tree.insert("","end",iid=key,values=(f"{int(key):03} · {e['original_name']}",e["profile_kind"].replace("_"," ").title(),num))
        self.count.config(text=f"{len(self.tree.get_children())} / {len(entries)}")
        items=self.tree.get_children()
        if items:self.tree.selection_set(items[0])
        self.show()
    def show(self,event=None):
        selected=self.tree.selection()
        self.links=()
        text="No matching entry."
        if selected:
            e=self.profile["entries"][selected[0]]
            self.links=rna_phase5.linked_maps(self.ws,int(selected[0]))
            text=e["phase5_status"]+"\n"+(e["proof"] or "See matched record and original alias in the MapPack review.")
            if self.links:
                note=getattr(self.ws.maps[self.links[0]],"phase6_note","")
                if note:text+="\n"+note
            if not self.links:text+="\nNo verified table link. Not installed as an editable table."
        self.detail.configure(state="normal")
        self.detail.delete("1.0","end");self.detail.insert("1.0",text);self.detail.configure(state="disabled")
        items=[self.ws.maps[i].name+"  ·  "+getattr(self.ws.maps[i],"phase5_id","native") for i in self.links]
        self.combo.configure(values=items)
        if items:self.combo.current(0)
        else:self.choice.set("")
        self.go.config(state="normal" if items else "disabled")
    def open(self):
        i=self.combo.current()
        if self.app.ws is not self.ws or not 0<=i<len(self.links):return
        target=self.links[i]
        self.win.destroy()
        self.app.choose_map_index(target)
