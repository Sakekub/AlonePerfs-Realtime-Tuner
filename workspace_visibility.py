"""Workspace navigation settings. Keep all layouts editable even when hidden."""
import tkinter as tk
from tkinter import ttk
import appearance
import workspace_layout as layout
from font_style import font_spec,table_spec
from modern_ui import FlatButton
from settings_ui import Switch

HINTS={"Fuel Log":"RPM, MAP, Lambda and AFR","Ignition Log":"RPM, MAP and ignition timing",
       "Tuning":"Calibration and live values","Datalog":"Graph above the map",
       "Fuel":"Low and high cam","Ignition":"Low and high cam","Lambda":"Target tables",
       "Logging":"Recording and CSV review","Dyno":"Graph beside the map",
       "Wide map":"Wide table with live values","Full table":"Map only","Custom":"Edited layout"}

class WorkspaceVisibility:
    def __init__(self,app):
        self.app=app
        self.win=win=tk.Toplevel(app.root)
        win.withdraw();win.transient(app.root);win.title("DidisTuningSuite  /  Workspaces")
        prefs=app.prefs
        bg,panel,card,line,fg,muted,_,teal,red=appearance.PALETTES[prefs["theme"]]
        accent=prefs["accent"]
        colors=(bg,panel,card,line,fg,muted,accent,teal,red)
        self.muted,self.teal,self.red=muted,teal,red
        win.configure(bg=bg)
        win.protocol("WM_DELETE_WINDOW",self.cancel)
        win.bind("<Escape>",self.cancel)
        win.bind("<Control-Return>",self.apply)
        self.shown={name:tk.BooleanVar(win,name not in prefs["hidden_workspaces"]) for name in layout.all_pages(prefs)}
        self.toolbar=tk.BooleanVar(win,prefs["show_workspace_button"])
        self.switches={}
        def label(parent,text,size=11,color=fg,bold=True,**opts):
            return tk.Label(parent,text=text,bg=parent.cget("bg"),fg=color,bd=0,
                            font=(font_spec if bold else table_spec)(size),anchor="w",**opts)
        def button(parent,text,fn,primary=False):
            return FlatButton(parent,text,fn,accent if primary else card,"#ffffff" if primary else fg,
                              line,muted,size=11,primary=primary)
        head=tk.Frame(win,bg=bg)
        head.pack(fill="x",padx=18,pady=(12,1))
        label(head,"WORKSPACES",19).pack(side="left")
        self.count=label(head,"",12,teal)
        self.count.pack(side="right",padx=4)
        label(win,"Choose which pages appear in the menu and the [ ] shortcut cycle.",11,muted,False).pack(anchor="w",padx=18,pady=(0,10))
        bar=tk.Frame(win,bg=card)
        bar.pack(fill="x",padx=16,pady=(0,9))
        self.toolbar_switch=Switch(bar,self.toolbar,colors)
        self.toolbar_switch.pack(side="right",padx=10,pady=6)
        title=label(bar,"Show workspace button on toolbar",12,cursor="hand2")
        title.pack(side="left",padx=12)
        title.bind("<Button-1>",self.toolbar_switch.toggle)
        footer=tk.Frame(win,bg=bg)
        footer.pack(side="bottom",fill="x",padx=16,pady=(8,14))
        self.all_btn=button(footer,"Show all",self.show_all)
        self.all_btn.pack(side="left")
        self.save=button(footer,"Apply & save",self.apply,True)
        self.save.pack(side="right")
        button(footer,"Cancel",self.cancel).pack(side="right",padx=7)
        self.note=label(win,"",10,muted,False,wraplength=490,justify="left")
        self.note.pack(side="bottom",anchor="w",padx=18,pady=(8,0))

        holder=tk.Frame(win,bg=panel)
        holder.pack(fill="both",expand=True,padx=16)
        self.listing=c=tk.Canvas(holder,bg=panel,bd=0,highlightthickness=0,width=510,height=1)
        scroll=ttk.Scrollbar(holder,orient="vertical",command=c.yview,style="Vertical.Modern.TScrollbar")
        scroll.pack(side="right",fill="y")
        c.pack(side="left",fill="both",expand=True)
        c.config(yscrollcommand=scroll.set,yscrollincrement=1)
        self.inner=inner=tk.Frame(c,bg=panel)
        item=c.create_window(0,0,window=inner,anchor="nw")
        c.bind("<Configure>",lambda e:c.itemconfigure(item,width=e.width))
        inner.bind("<Configure>",lambda e:c.configure(scrollregion=(0,0,e.width,e.height)))
        win.bind("<MouseWheel>",lambda e:c.yview_scroll(-round(e.delta*68/120),"units"))
        for key,amount in (("<Button-4>",-68),("<Button-5>",68),("<Prior>",-250),("<Next>",250)):
            win.bind(key,lambda e,n=amount:c.yview_scroll(n,"units"))
        for name,var in self.shown.items():
            is_current=name==prefs["active_page"]
            row=tk.Frame(inner,bg=panel,cursor="hand2")
            row.pack(fill="x",pady=(0,1))
            sw=self.switches[name]=Switch(row,var,colors)
            sw.pack(side="right",padx=10,pady=5)
            sw.bind("<FocusIn>",lambda e,r=row:self.reveal(r),add="+")
            var.trace_add("write",self.refresh)
            icon=tk.Canvas(row,bg=panel,width=42,height=23,highlightthickness=0,bd=0)
            icon.pack(side="left",padx=(12,10))
            rects=layout.PRESETS.get(name) or prefs["workspace_profiles"].get(name) or prefs["custom_workspace"]
            if name=="Logging":
                for i,color in enumerate((teal,accent,muted)):
                    y=6+i*7
                    icon.create_line(1,y,10,y-3,16,y-1,24,y-4,32,y,41,y-3,fill=color,width=2)
            else:
                for kind,color in (("explorer",muted),("map",accent),("graph",teal),("telemetry",line)):
                    if not rects[kind]:continue
                    x,y,w,h=rects[kind]
                    icon.create_rectangle(x*1.75,y*1.9,(x+w)*1.75-1,(y+h)*1.9-1,fill=color,outline="")
            if is_current:label(row,"ACTIVE",9,teal).pack(side="right",padx=4)
            if name in HINTS:
                label(row,name,12,width=13).pack(side="left")
                label(row,HINTS[name],10,muted,False).pack(side="left",fill="x",expand=True)
            else:
                label(row,name,11,wraplength=295,justify="left").pack(side="left",pady=3)
            for part in (row,*row.winfo_children()):
                if part is not sw:part.bind("<Button-1>",sw.toggle)
            tk.Frame(inner,bg=line,height=1).pack(fill="x",padx=10)
        self.refresh()
        win.update_idletasks()
        width=min(max(550,win.winfo_reqwidth()),win.winfo_screenwidth()-26)
        height=min(win.winfo_reqheight()+inner.winfo_reqheight()-1,win.winfo_screenheight()-95)
        win.minsize(min(510,width),min(345,height))
        x=app.root.winfo_rootx()+(app.root.winfo_width()-width)//2
        y=app.root.winfo_rooty()+(app.root.winfo_height()-height)//2
        win.geometry(f"{width}x{height}+{max(0,min(x,win.winfo_screenwidth()-width))}+{max(0,min(y,win.winfo_screenheight()-height-65))}")
        win.deiconify();win.grab_set();self.toolbar_switch.focus_set()

    def reveal(self,row):
        c=self.listing
        top=c.canvasy(0)
        dy=row.winfo_y()-top
        delta=min(0,dy)+max(0,dy+row.winfo_height()-c.winfo_height())
        if delta:c.yview_scroll(round(delta),"units")

    def hidden(self):
        return [name for name,v in self.shown.items() if not v.get()]

    def refresh(self,*_):
        hidden=self.hidden()
        count=len(self.shown)-len(hidden)
        self.count.config(text=f"{count} / {len(self.shown)}  VISIBLE")
        self.all_btn.config(state="normal" if hidden else "disabled")
        msg="Hidden layouts stay saved. Open Workspace tabs to show them again."
        ready=count>0
        if not ready:msg="Keep at least one workspace visible."
        elif self.app.prefs["active_page"] in hidden:
            target=layout.cycle_page({**self.app.prefs,"hidden_workspaces":hidden},1,self.app.workspace_available)
            ready=bool(target)
            msg=f"After saving, switch to {target}." if ready else "Choose a page available for this profile."
        self.note.config(text=msg,fg=self.muted if ready else self.red)
        self.save.config(state="normal" if ready else "disabled")

    def show_all(self):
        for var in self.shown.values():
            if not var.get():var.set(True)

    def apply(self,event=None):
        if self.save.cget("state")=="disabled":return "break"
        try:self.app.save_workspace_visibility(self.hidden(),self.toolbar.get())
        except (OSError,ValueError) as exc:
            self.note.config(text=str(exc),fg=self.red)
            return "break"
        return self.cancel()

    def cancel(self,event=None):
        self.win.destroy()
        return "break"
