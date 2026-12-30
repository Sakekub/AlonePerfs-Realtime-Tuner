"""Native visual workspace editor: drag/resize each panel on a snapping grid."""
import studio_colors as theme_ui
from font_style import font_spec
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import copy
import workspace_layout as model

class WorkspaceEditor:
    def __init__(self,root,prefs,palette,on_apply):
        self.root=root;self.prefs=prefs;self.on_apply=on_apply;self.layout=model.initial(prefs)
        self.profiles=copy.deepcopy(prefs.get("workspace_profiles",{}));self.signals=list(prefs.get("telemetry_signals",[]))
        self.custom=model.normalize(prefs.get("custom_workspace"))
        bg,panel,card,line,fg,muted,accent,_,red=palette
        self.bg,self.panel,self.card,self.line,self.fg,self.muted,self.accent,self.red=bg,panel,card,line,fg,muted,accent,red
        self.win=tk.Toplevel(root);self.win.title("DidisTuningSuite · Workspace Editor");self.win.transient(root);self.win.grab_set()
        self.win.configure(bg=bg);self.win.geometry("930x670");self.win.minsize(830,590)
        tk.Label(self.win,text="WORKSPACE EDITOR",font=font_spec(18),bg=bg,fg=fg).pack(anchor="w",padx=18,pady=(12,2))
        tk.Label(self.win,text="Drag panels to move · drag their bottom-right corner to resize · snap to grid",bg=bg,fg=muted).pack(anchor="w",padx=18,pady=(0,9))
        tools=tk.Frame(self.win,bg=bg);tools.pack(fill="x",padx=18)
        self.profile=tk.StringVar(value=prefs.get("active_page","Tuning"))
        self.combo=ttk.Combobox(tools,textvariable=self.profile,values=self.profile_names(),state="readonly",width=24)
        self.combo.pack(side="left");self.combo.bind("<<ComboboxSelected>>",self.load_profile)
        self.btn(tools,"Save as layout",self.save_profile).pack(side="left",padx=5)
        self.btn(tools,"Remove saved layout",self.remove_profile).pack(side="left")
        body=tk.Frame(self.win,bg=bg);body.pack(fill="both",expand=True,padx=18,pady=10)
        self.canvas=tk.Canvas(body,bg=panel,highlightthickness=1,highlightbackground=line)
        self.canvas.pack(side="left",fill="both",expand=True)
        self.canvas.bind("<Configure>",lambda e:self.draw())
        self.canvas.bind("<Button-1>",self.begin);self.canvas.bind("<B1-Motion>",self.drag);self.canvas.bind("<ButtonRelease-1>",self.end)
        self.dragging=None;self.candidate=None
        side=tk.Frame(body,bg=bg,width=165);side.pack(side="right",fill="y",padx=(10,0));side.pack_propagate(False)
        tk.Label(side,text="PANELS",font=font_spec(10),bg=bg,fg=fg).pack(anchor="w")
        for k in ("explorer","telemetry","graph"):
            self.btn(side,model.NAMES[k],lambda k=k:self.toggle(k)).pack(fill="x",pady=3)
        tk.Label(side,text="TELEMETRY",font=font_spec(10),bg=bg,fg=fg).pack(anchor="w",pady=(12,4))
        self.tv={}
        labels={"rpm":"Engine speed","map":"MAP","tps":"Throttle","ign":"Ignition","stft":"Short trim","ect":"Coolant","ltft":"Long trim","maf":"Air flow","iat":"Intake temp","load":"Engine load","speed":"Speed","loop":"Fuel loop"}
        for k,name in labels.items():
            v=tk.BooleanVar(value=k in self.signals);self.tv[k]=v
            tk.Checkbutton(side,text=name,variable=v,bg=bg,fg=fg,activebackground=bg,activeforeground=fg,selectcolor=card,anchor="w").pack(fill="x")
        foot=tk.Frame(self.win,bg=bg);foot.pack(fill="x",padx=18,pady=(0,12))
        self.status=tk.Label(foot,text="Preview · changes apply only after Apply",bg=bg,fg=muted,wraplength=480,justify="left");self.status.pack(side="left")
        self.btn(foot,"Cancel",self.win.destroy).pack(side="right")
        self.btn(foot,"Apply & save",self.apply,True).pack(side="right",padx=6)
        self.draw()
    def btn(self,parent,text,fn,primary=False):
        return tk.Button(parent,text=text,command=fn,bg=self.accent if primary else self.card,fg="white" if primary else self.fg,activebackground=self.line,activeforeground=self.fg,relief="flat",bd=0,padx=8,pady=6,font=font_spec(10))
    def geometry(self):
        return (max(1,self.canvas.winfo_width()-16)/model.COLS,max(1,self.canvas.winfo_height()-16)/model.ROWS)
    def draw(self):
        c=self.canvas;c.delete("all");sx,sy=self.geometry()
        for x in range(model.COLS+1):c.create_line(8+x*sx,8,8+x*sx,8+model.ROWS*sy,fill=self.line)
        for y in range(model.ROWS+1):c.create_line(8,8+y*sy,8+model.COLS*sx,8+y*sy,fill=self.line)
        for k,r in self.layout.items():
            if r is None:continue
            x,y,w,h=r;x0,y0,x1,y1=8+x*sx,8+y*sy,8+(x+w)*sx,8+(y+h)*sy
            c.create_rectangle(x0+2,y0+2,x1-2,y1-2,fill=self.card,outline=self.accent if k=="map" else self.muted,width=2)
            c.create_text(x0+8,y0+7,text=model.NAMES[k],font=font_spec(9),fill=self.fg,anchor="nw",width=max(10,x1-x0-16))
            # Simple schematic of actual panel contents, not invented ECU measurements.
            a,b,u,v=x0+8,y0+33,x1-8,y1-18
            if u>a+50 and v>b+24:
                if k=="map":
                    for rr in range(6):
                        for cc in range(10):
                            color=("#bce0d0","#cfe1ad","#f2daa0","#f1bb90")[(rr+cc)//4%4]
                            c.create_rectangle(a+(u-a)*cc/10,b+(v-b)*rr/6,a+(u-a)*(cc+1)/10,b+(v-b)*(rr+1)/6,fill=color,outline=self.panel)
                elif k=="telemetry":
                    cols=max(1,min(6,int((u-a)/45)));rows=min(6,max(1,int((v-b)/25)))
                    for rr in range(rows):
                        for cc in range(cols):
                            l=a+(u-a)*cc/cols;t=b+(v-b)*rr/rows;rw=(u-a)/cols;rh=(v-b)/rows
                            c.create_rectangle(l+2,t+2,l+rw-2,t+rh-2,fill=self.panel,outline=self.line)
                            c.create_line(l+7,t+rh*.65,l+rw*.65,t+rh*.65,fill=self.accent,width=2)
                elif k=="graph":
                    import math
                    for i in range(4):c.create_line(a,b+(v-b)*i/3,u,b+(v-b)*i/3,fill=self.line)
                    for i,color in enumerate(theme_ui.PLOT[:3]):
                        p=[]
                        for j in range(31):p.extend((a+(u-a)*j/30,b+(v-b)*(.5+.19*math.sin(j*.13+i))))
                        c.create_line(*p,fill=color,width=2)
                else:
                    for i in range(min(9,int((v-b)/14))):
                        c.create_line(a+4+(i%3)*5,b+i*14+5,u-8,b+i*14+5,fill=self.muted,width=2)

            c.create_rectangle(x1-13,y1-13,x1-3,y1-3,fill=self.accent,outline="")
        if self.candidate:
            k,r,valid=self.candidate;x,y,w,h=r
            c.create_rectangle(8+x*sx,8+y*sy,8+(x+w)*sx,8+(y+h)*sy,outline=self.accent if valid else self.red,width=3,dash=(5,3))
    def begin(self,e):
        sx,sy=self.geometry();x,y=(e.x-8)/sx,(e.y-8)/sy
        for k,r in self.layout.items():
            if r:
                a,b,w,h=r
                if a<=x<a+w and b<=y<b+h:
                    resize=abs(e.x-(8+(a+w)*sx))<=16 and abs(e.y-(8+(b+h)*sy))<=16
                    self.dragging=(k,r[:],e.x,e.y,resize);return
    def drag(self,e):
        if not self.dragging:return
        k,r,x,y,resize=self.dragging;sx,sy=self.geometry();dx=round((e.x-x)/sx);dy=round((e.y-y)/sy)
        a,b,w,h=r
        if resize:w=max(model.MIN[k][0],min(model.COLS-a,w+dx));h=max(model.MIN[k][1],min(model.ROWS-b,h+dy))
        else:a=max(0,min(model.COLS-w,a+dx));b=max(0,min(model.ROWS-h,b+dy))
        rect=[a,b,w,h];self.candidate=(k,rect,model.move(self.layout,k,rect));self.draw()
    def end(self,e):
        if self.candidate:
            k,r,valid=self.candidate
            if valid:self.layout=valid;self.status.config(text="Layout changed — Apply to use",fg=self.muted)
            else:self.status.config(text="Panels cannot overlap. Resize or hide another panel first.",fg=self.red)
        self.candidate=None;self.dragging=None;self.draw()
    def toggle(self,k):
        if self.layout[k] is not None:self.layout[k]=None
        else:
            w,h=model.MIN[k];found=None
            for y in range(model.ROWS-h+1):
                for x in range(model.COLS-w+1):
                    found=model.move(self.layout,k,[x,y,w,h])
                    if found:break
                if found:break
            if not found:self.status.config(text="No free space. Move/resize other panels or choose a preset.",fg=self.red);return
            self.layout=found
        self.draw()
    def profile_names(self):
        return list(model.PRESETS)+(["Custom"] if self.custom else [])+list(self.profiles)
    def load_profile(self,event=None):
        name=self.profile.get();self.layout=copy.deepcopy(self.custom if name=="Custom" else model.PRESETS.get(name) or self.profiles[name]);self.draw()
    def save_profile(self):
        name=simpledialog.askstring("Save layout","Layout name (up to 40 characters):",parent=self.win)
        if not name:return
        name=name.strip()[:40]
        if not name or name in model.PRESETS or name=="Custom":return
        if name in self.profiles and not messagebox.askyesno("Replace layout",f"Replace {name}?",parent=self.win):return
        if len(self.profiles)>=20 and name not in self.profiles:messagebox.showwarning("Layouts","Maximum 20 custom layouts.",parent=self.win);return
        self.profiles[name]=copy.deepcopy(self.layout);self.combo.config(values=self.profile_names());self.profile.set(name)
    def remove_profile(self):
        name=self.profile.get()
        if name in self.profiles:del self.profiles[name];self.combo.config(values=self.profile_names());self.profile.set("Tuning")
    def apply(self):
        selected=[k for k,v in self.tv.items() if v.get()]
        if not selected:messagebox.showwarning("Telemetry","Select at least one signal.",parent=self.win);return
        prefs={**self.prefs,"workspace":self.layout,"active_page":"Custom","workspace_profiles":self.profiles,"telemetry_signals":selected,
               "sidebar":self.layout["explorer"] is not None,"telemetry":self.layout["telemetry"] is not None,"plot":self.layout["graph"] is not None}
        self.win.destroy();self.on_apply(prefs)
