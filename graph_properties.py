"""Transactional graph editor for recorded data. Values are never changed here."""
import tkinter as tk
from tkinter import ttk
from settings_ui import Slider
from tkinter import colorchooser, messagebox
from copy import deepcopy
from modern_ui import FlatButton
from font_style import font_spec,table_spec
from timeplot import group,normalize_groups
from scan_ui import modal

BASE="#202020"; INK="#f6f4f1"; MUTE="#b4afaa"; ORANGE="#ff913d"; PEACH="#ffbd92"; DIM="#32302f"

def line(p):
    f=tk.Frame(p,bg=BASE)
    f.pack(fill="x")
    return f

def label(p,title,size=11,color=INK,thin=False):
    return tk.Label(p,text=title,bg=BASE,fg=color,anchor="w",font=(table_spec if thin else font_spec)(size))

def button(p,title,fn,primary=False):
    return FlatButton(p,title,fn,PEACH if primary else BASE,"#1c1009" if primary else ORANGE,
                      "#ffd5b9" if primary else "#38332e","#82776d",size=11)

class GraphProperties:
    def __init__(self,viewer,focus=0):
        self.viewer=viewer
        self.groups=deepcopy(viewer.groups) or [group()]
        self.colors={}
        self.original=viewer.data
        w=self.win=tk.Toplevel(viewer.win)
        w.withdraw();w.configure(bg=BASE,highlightbackground="#47413e",highlightthickness=1)
        w.title("DidisTuningSuite  /  Graph Properties")
        w.transient(viewer.app.root);w.overrideredirect(True)
        w.protocol("WM_DELETE_WINDOW",self.close)
        w.bind("<Escape>",lambda e:self.close())
        w.bind("<Alt-F4>",lambda e:self.close())
        scale=max(1.,w.winfo_fpixels("1i")/96)
        frame=tk.Frame(w,bg=BASE,width=min(round(684*scale),w.winfo_screenwidth()-40),
                       height=min(round(638*scale),w.winfo_screenheight()-60, max(400,viewer.win.winfo_height()-30)))
        frame.pack(padx=1,pady=1)
        frame.pack_propagate(False)
        head=line(frame)
        label(head,"Graph Properties",19).pack(side="left",padx=22,pady=(15,13))
        button(head,"×",self.close).pack(side="right",padx=14)
        footer=tk.Frame(frame,bg=BASE)
        footer.pack(side="bottom",fill="x",pady=12,padx=16)
        self.add_button=button(footer,"+   Add graph",self.add_group)
        self.add_button.pack(side="left")
        self.ok=button(footer,"        OK        ",self.apply,True)
        self.ok.pack(side="right",ipady=2)
        button(footer,"Cancel",self.close).pack(side="right",padx=12)
        tk.Frame(frame,bg="#393634",height=1).pack(side="bottom",fill="x",padx=18)
        self.c=tk.Canvas(frame,bg=BASE,bd=0,highlightthickness=0,yscrollincrement=16)
        sb=ttk.Scrollbar(frame,orient="vertical",style="Vertical.Modern.TScrollbar",command=self.c.yview)
        self.c.config(yscrollcommand=sb.set)
        sb.pack(side="right",fill="y",padx=(1,5))
        self.c.pack(fill="both",expand=True,padx=(22,7))
        self.inner=tk.Frame(self.c,bg=BASE)
        self.item=self.c.create_window(0,0,window=self.inner,anchor="nw")
        self.c.bind("<Configure>",lambda e:self.c.itemconfigure(self.item,width=e.width))
        self.inner.bind("<Configure>",lambda e:self.c.configure(scrollregion=self.c.bbox("all")))
        for seq in ("<MouseWheel>","<Button-4>","<Button-5>"):
            w.bind(seq,lambda e:self.c.yview_scroll(-3 if e.num==4 or e.delta>0 else 3,"units"))
        self.render()
        modal(w,viewer.win);w.deiconify();w.lift();w.grab_set();w.focus_set()
        if focus:self.scroll_to(focus)

    def close(self):
        self.viewer.properties=None
        self.win.destroy()

    def scroll_to(self,index):
        self.win.update_idletasks()
        if 0<=index<len(self.rows):
            self.c.yview_moveto(self.rows[index].winfo_y()/max(1,self.inner.winfo_height()))

    def move(self,i,offset):
        j=i+offset
        if 0<=j<len(self.groups):
            self.groups[i],self.groups[j]=self.groups[j],self.groups[i]
            self.render();self.scroll_to(j)

    def remove_group(self,i):
        self.groups.pop(i);self.render()

    def add_group(self):
        if len(self.groups)>=256:return
        self.groups.append(group());self.render();self.scroll_to(len(self.groups)-1)

    def add_value(self,g,k):
        if k not in g["keys"]:g["keys"].append(k)
        self.render()

    def remove_value(self,g,k):
        g["keys"].remove(k);g["ranges"].pop(k,None);self.render()

    def choose_color(self,k):
        initial=self.colors.get(k,self.viewer.color(k))
        value=colorchooser.askcolor(color=initial,parent=self.win,title=self.viewer.name(k))[1]
        if value:
            self.colors[k]=value
            self.render()

    def add_menu(self,btn,g):
        menu=tk.Menu(self.win,tearoff=False,bg=DIM,fg=INK,activebackground=PEACH,activeforeground=BASE,font=font_spec(11))
        keys=[k for k in self.viewer.choices if k not in g["keys"]]
        for n in range(0,len(keys),18):
            part=keys[n:n+18]
            target=menu
            if len(keys)>18:
                target=tk.Menu(menu,tearoff=False,bg=DIM,fg=INK,activebackground=PEACH,activeforeground=BASE,font=font_spec(11))
                menu.add_cascade(label=f"{self.viewer.name(part[0])}   –   {self.viewer.name(part[-1])}",menu=target)
            for key in part:
                target.add_command(label=self.viewer.name(key)+"   "+self.viewer.data.channels[key].unit,
                                   command=lambda k=key:self.add_value(g,k))
        if not keys:menu.add_command(label="No other recorded channels",state="disabled")
        menu.tk_popup(btn.winfo_rootx(),btn.winfo_rooty()+btn.winfo_height())

    def scale_menu(self,btn,g,key):
        menu=tk.Menu(self.win,tearoff=False,bg=DIM,fg=INK,activebackground=PEACH,activeforeground=BASE,font=font_spec(11))
        def set_mode(mode):
            if mode=="Auto":g["ranges"].pop(key,None)
            elif mode=="Whole file":g["ranges"][key]="file"
            else:
                stats=self.original.stats(key,0,self.original.duration)
                low,high=stats[:2] if stats else (0,1)
                g["ranges"][key]=[str(low),str(high if high>low else low+1)]
            self.render()
        for title in ("Auto","Whole file","Manual"):
            menu.add_command(label=title,command=lambda t=title:set_mode(t))
        menu.tk_popup(btn.winfo_rootx(),btn.winfo_rooty()+btn.winfo_height())

    def render(self):
        pos=self.c.yview()[0]
        for w in self.inner.winfo_children():w.destroy()
        self.rows=[]
        for i,g in enumerate(self.groups):
            row=line(self.inner);self.rows.append(row)
            label(row,f"Graph {i+1}",12,ORANGE).pack(side="left",padx=(0,18),pady=(8,5))
            label(row,"Size",10,ORANGE,True).pack(side="left",padx=(0,8))
            value=label(row,f"×{g['size']:.2f}",10,ORANGE)
            size=tk.IntVar(row,value=round(g["size"]*100))
            def resize(*args,o=g,l=value,v=size):
                o["size"]=v.get()/100
                l.config(text=f"×{o['size']:.2f}")
            slider=Slider(row,size,50,300,5,(BASE,BASE,DIM,"#51453e",PEACH,MUTE,ORANGE))
            slider.config(width=146)
            trace=size.trace_add("write",resize)
            slider.bind("<Destroy>",lambda e,v=size,t=trace:v.trace_remove("write",t),add="+")
            slider.pack(side="left");value.pack(side="left",padx=10)
            button(row,"Delete",lambda i=i:self.remove_group(i)).pack(side="right")
            for title,delta in (("↓",1),("↑",-1)):
                btn=button(row,title,lambda i=i,d=delta:self.move(i,d))
                if not 0<=i+delta<len(self.groups):btn.config(state="disabled")
                btn.pack(side="right",padx=2)
            for k in g["keys"]:
                channel=line(self.inner)
                color=self.colors.get(k,self.viewer.color(k))
                dot=tk.Canvas(channel,width=14,height=14,bg=color,highlightthickness=0,cursor="hand2")
                dot.pack(side="left",padx=(12,8),pady=8)
                dot.bind("<Button-1>",lambda e,k=k:self.choose_color(k))
                button(channel,"×",lambda g=g,k=k:self.remove_value(g,k)).pack(side="right")
                mode=g["ranges"].get(k)
                btn=button(channel,("Auto" if mode is None else "Whole file" if mode=="file" else "Manual")+"    ▾",None)
                btn.config(command=lambda btn=btn,g=g,k=k:self.scale_menu(btn,g,k),fg=INK,width=106)
                btn.pack(side="right",padx=(8,13))
                if isinstance(mode,list):
                    for j in (1,0):
                        var=tk.StringVar(channel,value=str(mode[j]))
                        var.trace_add("write",lambda *_,v=var,j=j,pair=mode:pair.__setitem__(j,v.get()))
                        entry=tk.Entry(channel,width=7,textvariable=var,font=table_spec(11),bg=DIM,fg=INK,insertbackground=INK,relief="flat")
                        entry.var=var
                        entry.pack(side="right",padx=3,ipady=3)
                label(channel,self.viewer.name(k),11,INK,True).pack(side="left",fill="x",expand=True)
            add=button(line(self.inner),"+   Add value",None)
            add.config(command=lambda b=add,g=g:self.add_menu(b,g))
            add.pack(anchor="w",padx=20,pady=(0,7))
            tk.Frame(self.inner,height=1,bg="#353332").pack(fill="x",pady=1)
        self.inner.update_idletasks()
        self.c.yview_moveto(pos)

    def apply(self):
        if self.viewer.data is not self.original:
            messagebox.showerror("Log changed","Reopen Graph Properties for the new recording.",parent=self.win)
            return
        groups=deepcopy(self.groups)
        try:
            for g in groups:
                for k,limits in g["ranges"].items():
                    if limits=="file":continue
                    lo,hi=map(float,limits)
                    if not -1e15<=lo<hi<=1e15:raise ValueError()
                    g["ranges"][k]=[lo,hi]
        except (ValueError,TypeError,OverflowError):
            messagebox.showerror("Manual scale","Enter a lower limit smaller than the upper limit.",parent=self.win)
            return
        if self.colors:
            app=self.viewer.app
            try:app.configure_channel_colors({**app.prefs["channel_colors"],**self.colors})
            except OSError as e:
                messagebox.showerror("Channel colors",str(e),parent=self.win);return
        self.viewer.apply_groups(normalize_groups(groups,self.original.channels))
        self.close()
